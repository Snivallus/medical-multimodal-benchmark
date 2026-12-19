"""Build a review-only handoff ledger without changing the frozen benchmark.

The first-set records contain one row per item and nested blind-review entries;
the second-set evidence uses four different source files and schemas.  This
module emits one common event envelope for both sets while retaining each
legacy event verbatim.

The missing first-set reviewer fields are completed only because the owner
confirmed that those entries belonged to the independent-agent review batch.
That provenance is recorded on every completed event; it is not described as
an original field.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


SCHEMA = "benchmark-review-event-1"
OWNER_ATTESTATION = "owner_attestation_2026-12-19"


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows):
    text = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8", newline="\n")


def source(file: str, index: int, nested: int | None = None):
    result = {"file": file, "record_index": index}
    if nested is not None:
        result["nested_index"] = nested
    return result


def legacy_reviewer_category(value):
    if value is None:
        return "missing"
    if value == "independent_agent":
        return "canonical_independent_agent"
    if value.startswith("Codex ") or value.startswith("blind_d"):
        return "descriptive_agent_label"
    return "opaque_reviewer_token"


def envelope(*, event_id, set_name, review_type, subject_ids, reviewer, reviewer_original,
             reviewer_kind, reviewer_origin, batch, outcome, source_row, legacy_record):
    return {
        "schema": SCHEMA,
        "event_id": event_id,
        "set": set_name,
        "review_type": review_type,
        "subject_ids": subject_ids,
        "batch": batch,
        "reviewer": reviewer,
        "reviewer_kind": reviewer_kind,
        "reviewer_original": reviewer_original,
        "reviewer_origin": reviewer_origin,
        "blind": review_type == "independent_blind_review",
        "independent": review_type == "independent_blind_review",
        "expert_adjudicated": False,
        "human_expert": False,
        "outcome": outcome,
        "source": source_row,
        "legacy_record": legacy_record,
    }


def build(root: Path):
    audits = root / "benchmark" / "audits"
    # This ledger is the original handoff event projection. A successor can
    # delete/replace claims, but must not rewrite those historical events or the
    # original 469-row blind-review packet from today's final rows.
    baseline_items = audits / "second_set_pre_review_items.jsonl"
    second_path = baseline_items if baseline_items.exists() else root / "benchmark/second_set/items.jsonl"
    second_items = {r["claim_id"]: r for r in read_jsonl(second_path)}
    events = []

    first_reviews = read_jsonl(audits / "first_set_reviews.jsonl")
    for record_index, record in enumerate(first_reviews):
        for nested_index, review in enumerate(record["blind_reviews"]):
            had_reviewer = "reviewer" in review
            events.append(envelope(
                event_id=f"first_set/blind/{record['item_id']}/{nested_index + 1:02d}",
                set_name="first_set",
                review_type="independent_blind_review",
                subject_ids=[record["item_id"]],
                reviewer="independent_agent",
                reviewer_original=review.get("reviewer"),
                reviewer_kind="ai_agent",
                reviewer_origin="legacy_field" if had_reviewer else OWNER_ATTESTATION,
                batch=None,
                outcome={
                    "selected": review["selected"],
                    "verdict": review["verdict"],
                },
                source_row=source("benchmark/audits/first_set_reviews.jsonl", record_index, nested_index),
                legacy_record=review,
            ))

    blind = read_jsonl(audits / "second_set_initial_blind_reviews.jsonl")
    for record_index, row in enumerate(blind):
        result = row["audit"].get("result", row["audit"])
        label = result.get("label")
        events.append(envelope(
            event_id=f"second_set/blind/{row['batch']}/{record_index:03d}",
            set_name="second_set",
            review_type="independent_blind_review",
            subject_ids=row["claim_ids"],
            reviewer="independent_agent",
            reviewer_original=row["audit"].get("agent_id"),
            reviewer_kind="ai_agent",
            reviewer_origin="legacy_field",
            batch=row["batch"],
            outcome={
                "label": label,
                "disposition": row["audit"].get("disposition"),
                "version": row["version"],
            },
            source_row=source("benchmark/audits/second_set_initial_blind_reviews.jsonl", record_index),
            legacy_record=row,
        ))

    self_reviews = read_jsonl(audits / "second_set_self_reviews.jsonl")
    for record_index, row in enumerate(self_reviews):
        claim_id = row["claim_id"]
        events.append(envelope(
            event_id=f"second_set/self/{claim_id}",
            set_name="second_set",
            review_type="same_constructor_self_review",
            subject_ids=[claim_id],
            reviewer="same_constructor",
            reviewer_original=row.get("self_review", {}).get("actor"),
            reviewer_kind="not_asserted",
            reviewer_origin="legacy_field",
            batch=row["batch"],
            outcome={"label": row["label"], "review_mode": row["review_mode"]},
            source_row=source("benchmark/audits/second_set_self_reviews.jsonl", record_index),
            legacy_record=row,
        ))

    group_reviews = read_jsonl(audits / "second_set_initial_group_reviews.jsonl")
    for record_index, row in enumerate(group_reviews):
        review = row["review"]
        events.append(envelope(
            event_id=f"second_set/group/{row['batch']}",
            set_name="second_set",
            review_type="constructor_group_review",
            subject_ids=sorted(review.get("groups", {})),
            reviewer="same_constructor",
            reviewer_original=review.get("actor"),
            reviewer_kind="not_asserted",
            reviewer_origin="legacy_field",
            batch=row["batch"],
            outcome={
                "blocking_issues": review.get("blocking_issues", []),
                "record_ids": review.get("record_ids", []),
            },
            source_row=source("benchmark/audits/second_set_initial_group_reviews.jsonl", record_index),
            legacy_record=row,
        ))

    ids = [event["event_id"] for event in events]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate normalized event_id")

    by_type = Counter(event["review_type"] for event in events)
    first_events = [e for e in events if e["set"] == "first_set"]
    first_subjects = {e["subject_ids"][0] for e in first_events}
    owner_attested_subjects = {
        e["subject_ids"][0] for e in first_events if e["reviewer_origin"] == OWNER_ATTESTATION
    }
    all_owner_attested_subjects = {
        subject_id for subject_id in first_subjects
        if all(e["reviewer_origin"] == OWNER_ATTESTATION for e in first_events
               if e["subject_ids"][0] == subject_id)
    }
    legacy_reviewer_subjects = {
        subject_id for subject_id in first_subjects
        if any(e["reviewer_origin"] == "legacy_field" for e in first_events
               if e["subject_ids"][0] == subject_id)
    }
    pending = sorted(claim_id for claim_id in second_items
                     if any(self_review["claim_id"] == claim_id for self_review in self_reviews)
                     and not any(e["review_type"] == "independent_blind_review" and claim_id in e["subject_ids"] and
                                 e["outcome"].get("version") != "initial_superseded" for e in events))
    if len(pending) != len(self_reviews):
        raise ValueError("pending blind-review population differs from self-reviewed population")
    if any(e["reviewer_origin"] == OWNER_ATTESTATION and e["set"] != "first_set" for e in events):
        raise ValueError("owner-attested reviewer repair leaked outside first_set")
    legacy_reviewer_values = Counter()
    for record in first_reviews:
        for review in record["blind_reviews"]:
            legacy_reviewer_values[legacy_reviewer_category(review.get("reviewer"))] += 1
    repeated_reviewer_questions = sum(
        len(values := [review["reviewer"] for review in record["blind_reviews"] if "reviewer" in review])
        != len(set(values)) for record in first_reviews)

    handoff = root / "audit-handoff"
    handoff.mkdir(exist_ok=True)
    write_jsonl(handoff / "review_ledger.jsonl", events)

    packet = []
    for claim_id in pending:
        record = second_items[claim_id]
        packet.append({
            "claim_id": claim_id,
            "clinical_text": record["clinical_text"],
            "claim": record["claim"],
            "images": record["images"],
        })
    write_jsonl(handoff / "second_set_blind_review_packet.jsonl", packet)

    summary = {
        "schema": "benchmark-review-ledger-summary-1",
        "snapshot_kind": "pre-independent-review handoff baseline",
        "current_successor_status": ("benchmark/audits/second_set_review_summary.json"
                                     if baseline_items.exists() else None),
        "ledger": "audit-handoff/review_ledger.jsonl",
        "review_fields": {
            "reviewer": "normalized reviewer role",
            "reviewer_kind": (
                "ai_agent for independent blind reviews; not_asserted for self and group reviews"),
            "reviewer_original": "legacy value, or null when the field was absent",
            "reviewer_origin": "legacy_field or the dated owner attestation",
            "review_type": "independent_blind_review, same_constructor_self_review, or constructor_group_review",
            "human_expert": False,
            "expert_adjudicated": False,
        },
        "total_review_events": len(events),
        "counts_by_review_type": dict(sorted(by_type.items())),
        "counts_by_set": dict(sorted(Counter(e["set"] for e in events).items())),
        "first_set": {
            "reviewed_questions": len(first_subjects),
            "review_events": len(first_events),
            "questions_with_any_legacy_reviewer_field": len(legacy_reviewer_subjects),
            "questions_with_no_legacy_reviewer_field": len(all_owner_attested_subjects),
            "questions_with_any_owner_attested_reviewer": len(owner_attested_subjects),
            "review_events_with_owner_attested_reviewer": sum(
                e["reviewer_origin"] == OWNER_ATTESTATION for e in first_events),
            "legacy_reviewer_value_categories": dict(sorted(legacy_reviewer_values.items())),
            "questions_with_repeated_same_nonempty_reviewer_label": repeated_reviewer_questions,
            "owner_attestation": (
                "负责人确认缺失 reviewer 字段的条目属于同一批独立 Agent 盲审；"
                "规范 reviewer 写 independent_agent，但不把该字段说成原始记录已有。"),
            "second_pass": (
                "108 题有历史第二遍标记，148 题没有。负责人说明：一遍 AI 盲审已足够，"
                "第二遍因成本高于预期停止，不列为待补缺陷。"),
        },
        "second_set": {
            "final_records": len(second_items),
            "independent_blind_review_events": sum(
                e["set"] == "second_set" and e["review_type"] == "independent_blind_review" for e in events),
            "same_constructor_self_review_records": len(self_reviews),
            "constructor_group_review_batches": len(group_reviews),
            "final_records_with_retained_independent_blind_review": len(second_items) - len(pending),
            "pending_independent_blind_review_records": len(pending),
            "pending_independent_blind_review_file": "audit-handoff/second_set_blind_review_packet.jsonl",
            "pending_claim_ids": pending,
        },
        "archive": ".tmp/archive/2026-12-19-pre-audit-normalization",
    }
    (handoff / "review_ledger_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return events, packet, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    events, packet, summary = build(args.root.resolve())
    print(json.dumps({
        "events": len(events),
        "pending_second_set_blind_reviews": len(packet),
        "review_types": summary["counts_by_review_type"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
