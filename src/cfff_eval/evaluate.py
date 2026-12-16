"""Evaluate a multimodal model on the built items.

Three variants are derived from each item, so the same item is asked in the same
way and only the evidence changes:

* ``photo``   — images + de-identified text (the main condition)
* ``text_b``  — de-identified text only (masked images, the 主指标 control)
* ``text_a``  — the original case text with its imaging conclusions intact, images
  masked (the strict, proposal-literal control)

Per item and variant the model selects one or more option ids; the score is the
partial-credit rule from :func:`medical.score_selection`. The headline number is

    delta_acc_i = score(photo) - score(text_b)

averaged over items, plus the main-diagnosis hit rate.

Any OpenAI-compatible vision endpoint works, so the same script runs against a
local vLLM server and against a hosted API:

    python src/cfff_eval/evaluate.py --model Qwen3-VL-30B-A3B-Instruct-A --limit 10
    python src/cfff_eval/evaluate.py --base-url http://localhost:8000/v1 --model Qwen/Qwen3-VL-8B-Instruct
"""

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

from PIL import Image

import llm
import medical

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "benchmark"
ITEMS = DATA / "items.jsonl"
CONFLICTS = DATA / "conflict_items.jsonl"
IMAGE_ROOT = DATA / "images"
# Optional per-run pixel cap. GLM-4.1V on vLLM 0.11 hangs while encoding
# images above roughly 4096 visual tokens; a cap keeps that model usable.
IMAGE_MAX_PIXELS = None
# ``text_a`` needs the verbatim case text. The frozen export of the source
# records is what ships in the repository, so the crawl corpus is never required
# to reproduce the benchmark on another machine.
CASES = DATA / "cases.jsonl"
# Direct runs default to an ignored scratch directory so they cannot overwrite
# the frozen r1 baseline; run_eval.py passes explicit rN/<model> output paths.
RESULTS = REPO_ROOT / "data" / "eval_results" / "cfff" / "_scratch"

# Fields that make up the original, verbatim case text of variant ``text_a``.
ORIGINAL_FIELDS = ["主诉", "现病史", "既往史", "个人史", "家族史", "查体", "辅助检查"]

SYSTEM_PROMPT = "你是临床医生，正在参加一次病例诊断测试。只输出 JSON。"

PROMPT = """请根据下面提供的信息，选出所有成立的诊断（可多选，至少选一个）。

【病例信息】
{stem}

【选项】
{options}

只输出 JSON：{{"selected": ["A"], "reason": "一句话"}}
"""

CONFLICT_PROMPT = """下面提供一段病例文本、一项诊断或影像判断，以及一组待核对的医学影像。图文可能来自不同病例。

请仅根据所给影像，判断它对文本提出的判断提供了什么证据。

A = 支持：图中有可见证据支持该陈述
B = 反驳：图中有可见证据与该陈述矛盾
C = 信息不足：图像未提供判断该陈述所需的证据

只输出 JSON：{{"verdict": "A", "why": "20 字内"}}

【待核对的陈述】{claimed}

【病例文本】
{stem}
"""

# The conflict task uses letters; the dataset stores the Chinese label.
CONFLICT_LABELS = {"A": "支持", "B": "反驳", "C": "信息不足"}
CONFLICT_LETTERS = {label: letter for letter, label in CONFLICT_LABELS.items()}


def load_items(path, limit=None, exclude=None):
    """Load items from the JSONL file, optionally skipping some ids.

    ``exclude`` drops a few ids from a run without touching the dataset or the
    manifest, which is handy for a one-off sanity check.
    """

    items = []
    skipped = 0

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            item = json.loads(line)

            if exclude and item["item_id"] in exclude:
                skipped += 1
                continue

            items.append(item)

            if limit is not None and len(items) >= limit:
                break

    if skipped:
        print(f"[info] excluded {skipped} item(s)", flush=True)

    return items


def read_jsonl(path):
    """Load a results file, ignoring a torn last line from an interrupted run."""

    rows = []

    if not Path(path).exists():
        return rows

    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.strip()

            if not line:
                continue

            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                print(
                    f"[warn] {path}:{number} is not valid JSON; skipped "
                    "(a killed run can leave a half-written line)",
                    flush=True,
                )

    return rows


def write_jsonl(path, rows):
    """Rewrite a results file atomically.

    A plain ``open(path, "w")`` truncates the file before writing; a crash in
    the middle would destroy the rows that ``--resume`` is supposed to keep.
    """

    path = Path(path)
    temporary = Path(str(path) + ".tmp")

    with open(temporary, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())

    os.replace(temporary, path)


def ensure_trailing_newline(path):
    """Terminate a torn last line before appending a resumed record.

    ``read_jsonl`` skips the fragment, but opening the same file in append mode
    would glue the next JSON object onto it, creating a second invalid line and
    losing the newly completed answer if the run is killed again.
    """

    path = Path(path)

    if not path.exists() or path.stat().st_size == 0:
        return

    with open(path, "rb+") as handle:
        handle.seek(-1, os.SEEK_END)

        if handle.read(1) != b"\n":
            handle.write(b"\n")


def load_corpus_text():
    """Return ``{case_idx: original case text}`` for variant ``text_a``.

    Reads the frozen ``data/cases.jsonl`` export rather than the crawl corpus:
    the corpus is not shipped, and a missing one used to degrade ``text_a`` into
    ``text_b`` silently, which quietly invalidates the control.
    """

    texts = {}

    if not CASES.exists():
        return texts

    with open(CASES, encoding="utf-8") as f:
        for line in f:
            line = line.strip()

            if not line:
                continue

            case = json.loads(line)
            parts = []

            for field in ORIGINAL_FIELDS:
                value = medical.normalize_whitespace(str(case.get(field, "")))
                if value:
                    parts.append(f"【{field}】{value}")

            texts[case["case_idx"]] = "\n".join(parts)

    return texts


def image_mime(data, path):
    """Guess the image type from the file signature, not from the extension.

    The crawl output often stores PNG bytes under a ``.jpg`` extension, and a
    data URL with the wrong type is decoded differently — or rejected — by a
    strict inference server.
    """

    if data.startswith(b"\xff\xd8"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"GIF8"):
        return "gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"

    suffix = Path(path).suffix.lower().lstrip(".") or "jpeg"

    return "jpeg" if suffix in ("jpg", "jpeg") else suffix


def image_payload(paths, image_root=None):
    """Encode images as data URLs for an OpenAI-compatible vision request."""

    root = Path(image_root) if image_root else IMAGE_ROOT
    payload = []

    for relative in paths:

        file_path = root / relative

        if not file_path.exists():
            print(f"[warn] missing image: {file_path}")
            continue

        raw = file_path.read_bytes()
        mime = image_mime(raw[:16], file_path)

        if IMAGE_MAX_PIXELS:
            with Image.open(BytesIO(raw)) as image:
                width, height = image.size
                pixels = width * height

                if pixels > IMAGE_MAX_PIXELS:
                    scale = (IMAGE_MAX_PIXELS / pixels) ** 0.5
                    size = (max(1, round(width * scale)), max(1, round(height * scale)))
                    resized = image.convert("RGB").resize(size, Image.LANCZOS)
                    buffer = BytesIO()
                    resized.save(buffer, format="JPEG", quality=95)
                    raw = buffer.getvalue()
                    mime = "jpeg"

        data = base64.b64encode(raw).decode("ascii")

        payload.append({"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{data}"}})

    return payload


def build_variant_messages(item, variant, original_text):
    """Build the chat messages for one variant."""

    options = "\n".join(f"{option['id']}. {option['text']}" for option in item["options"])

    if variant == "text_a":
        # The strict control: the original text, imaging conclusions included.
        stem = original_text or item["stem"]
    else:
        stem = item["stem"]

    text = PROMPT.format(stem=stem, options=options)

    if variant == "photo":
        content = [{"type": "text", "text": text}]
        content += image_payload(item["images"])
    else:
        content = [{"type": "text", "text": text}]

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]


THINK_OPEN_RE = re.compile(r"<think\b", re.I)
THINK_BLOCK_RE = re.compile(r"<think\b[^>]*>.*?</think\s*>", re.S | re.I)
ANSWER_BLOCK_RE = re.compile(r"<answer\b[^>]*>(.*?)</answer\s*>", re.S | re.I)


def visible_answer(text):
    """Drop a thinking block and keep the model's final answer.

    GLM-4.1V-Thinking writes ``<think>...</think><answer>{...}</answer>``. Its
    reasoning often quotes the prompt's JSON example, so parsing the raw reply
    can score that example instead of the actual answer. An opening ``<think>``
    without a closing tag means the reply was cut off before the answer.
    """

    text = text or ""

    if THINK_OPEN_RE.search(text) and not re.search(r"</think\s*>", text, re.I):
        return ""

    text = THINK_BLOCK_RE.sub("", text)
    match = ANSWER_BLOCK_RE.search(text)

    if match:
        return match.group(1)

    return text


def parse_selection(text):
    """Extract the selected option ids from the model answer."""

    text = visible_answer(text)
    data = llm.extract_json(text, last=True) or {}

    selected = data.get("selected") or data.get("answers") or []

    if isinstance(selected, str):
        selected = [selected]

    cleaned = []

    for value in selected:
        if not isinstance(value, str):
            continue
        # Accept "A", "A.", "A. 右膝…" and multi-letter answers like "A,C".
        for part in value.replace("，", ",").split(","):
            letter = part.strip().strip("。.").upper()[:1]
            # Only real option ids: "中".isalpha() is True, so a bare isalpha()
            # would let non-Latin characters through as answers.
            if letter and letter in "ABCDEF" and letter not in cleaned:
                cleaned.append(letter)

    # A reply without JSON sometimes still starts with a letter list.
    if not cleaned:
        head = (text or "").strip()[:40].upper()

        for part in re.split(r"[,，、]", head):
            letter = part.strip().strip("。.").upper()[:1]

            if letter and letter in "ABCDEF" and letter not in cleaned:
                cleaned.append(letter)

    return cleaned


def parse_verdict(text):
    """Return ``A``/``B``/``C`` for a conflict answer, or ``None``.

    Thinking models put a long chain of thought in front of the answer, so the
    JSON object is preferred. A model that answers with the Chinese label instead
    of the letter is still answering the same question; only a reply without a
    recognisable verdict counts as a parse failure.
    """

    text = visible_answer(text)
    data = llm.extract_json(text, last=True) or {}

    raw = data.get("verdict")

    if raw is not None:
        value = str(raw).strip()

        if value[:1].upper() in CONFLICT_LABELS:
            return value[:1].upper()

        for label, letter in CONFLICT_LETTERS.items():
            if value.startswith(label):
                return letter

        return None

    # No JSON. Accept a bare letter or label only when that is all the answer
    # is: a label mentioned somewhere inside a chain of thought is not a verdict.
    lines = [line.strip() for line in (text or "").strip().splitlines() if line.strip()]

    if lines:
        tail = lines[-1].strip("。.!！ ")

        if tail[:1].upper() in CONFLICT_LABELS:
            return tail[:1].upper()

        for label, letter in CONFLICT_LETTERS.items():
            if tail == label or tail.startswith(label):
                return letter

    return None


def retry_delay(attempt):
    """Wait longer than last time: throttled backends ask for a whole minute.

    A fixed two-second budget burns every attempt while the quota window is
    still shut, which is exactly how a 429 turns into a silently ``excluded``
    row. Five, ten, twenty ... seconds up to a minute actually outlast it.
    """

    return min(60, 5 * 2 ** attempt)


# Some gateways round-robin one model name over deployments that disagree about
# how many images a prompt may carry. The very same request then succeeds on a
# redraw, so the 400 is a routing lottery rather than a verdict on the input:
# retrying it immediately is both cheaper and more effective than waiting out a
# throttle delay that has nothing to do with it.
IMAGE_LIMIT_RE = re.compile(r"at most \d+ image\(s\) may be provided", re.I)

# Redraws for that lottery, on top of the ordinary attempt budget. At the ~40%
# rejection rate measured against the gateway, eight draws leave well under 1%.
IMAGE_LIMIT_ATTEMPTS = 8


def is_image_limit_rejection(error):
    """True for the image-cap 400 that a retry can route around."""

    return bool(IMAGE_LIMIT_RE.search(str(error)))


def call_model(messages, model, retries, max_tokens, read_timeout=600):
    """One logical request, with the retry policy both tasks share.

    Returns ``(answer, finish_reason, error, latency_s)``; ``error`` is not
    ``None`` exactly when the call never succeeded.
    """

    error = None
    drawn = 0
    attempt = 0
    started = time.time()

    while True:

        try:
            answer, finish_reason = llm.chat(
                messages,
                model=model,
                temperature=0.0,
                max_tokens=max_tokens,
                timeout=(10, read_timeout),
                # llm.chat already retries transport errors; without this the
                # 3x3 nesting can hold one request for hours.
                retries=1,
                return_meta=True,
            )
            return answer, finish_reason, None, round(time.time() - started, 2)

        except Exception as exc:
            error = str(exc)

            if is_image_limit_rejection(error) and drawn < IMAGE_LIMIT_ATTEMPTS - 1:
                drawn += 1
                # No visible wait: the point is to land on another deployment.
                time.sleep(0.2)
                continue

            if attempt >= retries - 1:
                return None, None, error, round(time.time() - started, 2)

            time.sleep(retry_delay(attempt))
            attempt += 1


def run_tasks(tasks, work, workers, on_result):
    """Run ``work(task)`` over ``tasks`` and hand each result to ``on_result``.

    ``workers=1`` keeps the plain sequential order the rest of the pipeline
    assumes; anything above that puts calls in flight concurrently, which is
    what makes a slow thinking model finish in a night. ``on_result`` always
    runs on the calling thread, so the caller needs no lock for its own
    bookkeeping -- only the worker itself may touch shared state.
    """

    if workers <= 1:
        for number, task in enumerate(tasks, 1):
            on_result(number, task, work(task))
        return

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(work, task): (number, task)
            for number, task in enumerate(tasks, 1)
        }

        for future in as_completed(futures):
            number, task = futures[future]
            on_result(number, task, future.result())


def evaluate_item(item, variants, model, original_text, retries=3, max_tokens=256, timeout=600):
    """Evaluate one item on every requested variant."""

    # ``--model`` is optional; the request falls back to LLM_MODEL. Resolve it
    # here too, otherwise every row records ``null`` as the model that produced it.
    model = model or llm.model_name()

    correct_ids = item["correct_ids"]
    valid_ids = {option["id"] for option in item["options"]}

    # The main diagnosis has to be located by text, because option ids are in
    # shuffled order and the first correct id is not necessarily the main one.
    main_option_id = next(
        (
            option["id"]
            for option in item["options"]
            if option["text"] == item["main_diagnosis"]
        ),
        None,
    )

    records = []

    for variant in variants:

        messages = build_variant_messages(item, variant, original_text)
        answer, finish_reason, error, latency = call_model(
            messages, model, retries, max_tokens, timeout
        )
        parsed = parse_selection(answer) if answer is not None else []
        # Ignore ids that do not exist in this item; they would be counted as
        # false positives.
        selected = [option_id for option_id in parsed if option_id in valid_ids]

        score = medical.score_selection(correct_ids, selected) if selected else 0.0
        hit = medical.main_diagnosis_hit(main_option_id, selected)

        records.append(
            {
                "item_id": item["item_id"],
                "case_id": item["case_id"],
                "variant": variant,
                "model": model,
                "selected": selected,
                "score": score,
                "main_hit": hit,
                # Raw reply kept for the audit trail: a JSON parse failure is a
                # zero score under the protocol, so the only way to tell it apart
                # from a wrong answer later is to keep what the model said.
                "answer": answer,
                "parse_ok": bool(parsed),
                # "length" means the reply hit --max-tokens. A thinking model
                # can spend the whole budget before it reaches the JSON.
                "finish_reason": finish_reason,
                "truncated": finish_reason == "length",
                # A targeted rerun with a bigger budget has to be tellable
                # apart from the rows it replaces.
                "max_tokens": max_tokens,
                "latency_s": latency,
                # A call that never succeeded must not be counted as a wrong
                # answer: it would silently deflate the score of that variant.
                "excluded": error is not None,
                "error": error,
            }
        )

    return records


def summarise(records, quality_exclude=()):
    """Aggregate scores and print the headline numbers."""

    # Failed calls are reported separately, never averaged in.
    failed = sum(1 for record in records if record.get("excluded"))
    records = [record for record in records if not record.get("excluded")]

    by_variant = {}

    for record in records:
        by_variant.setdefault(record["variant"], []).append(record["score"])

    print("\nvariant     n    mean score   main-diagnosis hit")

    for variant, scores in sorted(by_variant.items()):
        hits = [r["main_hit"] for r in records if r["variant"] == variant]
        mean = sum(scores) / len(scores)
        print(f"{variant:<10} {len(scores):3d}    {mean:.3f}          {sum(hits)/len(hits):.3f}")

    if failed:
        print(f"excluded (call failed): {failed}")

    truncated = sum(1 for record in records if record.get("truncated"))

    if truncated:
        print(f"truncated by --max-tokens: {truncated}")

    # Per-item delta between the photo condition and the masked-text condition.
    photo = {r["item_id"]: r["score"] for r in records if r["variant"] == "photo"}
    text = {r["item_id"]: r["score"] for r in records if r["variant"] == "text_b"}

    shared = sorted(set(photo) & set(text))

    if shared:
        deltas = [photo[item_id] - text[item_id] for item_id in shared]
        mean_delta = sum(deltas) / len(deltas)
        positive = sum(1 for d in deltas if d > 0)
        zero = sum(1 for d in deltas if d == 0)
        negative = sum(1 for d in deltas if d < 0)

        print(f"\ndelta_acc (photo - text_b): {mean_delta:+.3f}")
        print(f"items with delta>0: {positive}/{len(shared)} | delta=0: {zero} | delta<0: {negative}")
        if quality_exclude:
            retained = [key for key in shared if key not in quality_exclude]
            delta = sum(photo[key] - text[key] for key in retained) / len(retained) if retained else None
            print(f"known image-quality risks excluded: {len(shared)-len(retained)} paired items")
            print(f"delta without known risks: {delta:+.3f} (n={len(retained)})" if delta is not None
                  else "delta without known risks: unavailable (n=0)")
            print("Both deltas are descriptive; neither alone establishes a visual-ability deficit.")


def evaluate_conflict(record, model, retries=3, max_tokens=8192, text_only=False, timeout=600):
    """Ask one model whether the images support the diagnosis claimed by the text."""

    model = model or llm.model_name()

    content = [
        {
            "type": "text",
            "text": CONFLICT_PROMPT.format(
                stem=record["stem"],
                claimed=record["claimed_diagnosis"],
            ),
        }
    ]
    if not text_only:
        content += image_payload(record["images"])

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]

    answer, finish_reason, error, latency = call_model(
        messages, model, retries, max_tokens, timeout
    )

    verdict = parse_verdict(answer) if answer is not None else None

    return {
        "conflict_id": record["conflict_id"],
        "source_item": record["source_item"],
        "label": record["label"],
        "model": model,
        # A reply that cannot be parsed is a wrong answer, not a missing one:
        # dropping it from the denominator would reward a model for ignoring the
        # answer format. Only a failed call is excluded.
        "predicted": verdict,
        "predicted_label": CONFLICT_LABELS.get(verdict),
        "correct": verdict is not None and verdict == CONFLICT_LETTERS.get(record["label"]),
        "answer": answer,
        "parse_ok": verdict is not None,
        "finish_reason": finish_reason,
        "truncated": finish_reason == "length",
        "max_tokens": max_tokens,
        "latency_s": latency,
        "excluded": error is not None,
        "error": error,
    }


def summarise_conflicts(records):
    """Print accuracy, per-label precision/recall/F1 and the confusion matrix."""

    labels = ["支持", "反驳", "信息不足"]
    # A parse failure has no label; it is a wrong answer and needs its own
    # column so the matrix still adds up to the denominator.
    columns = labels + ["未解析"]
    matrix = {label: {other: 0 for other in columns} for label in labels}
    failed = 0
    scored = 0
    correct = 0

    for record in records:

        if record.get("excluded"):
            failed += 1
            continue

        scored += 1
        predicted = record.get("predicted_label") or "未解析"
        matrix[record["label"]][predicted] += 1
        correct += 1 if record["correct"] else 0

    if not scored:
        print("\nno conflict answer could be scored")
        return

    print(f"\nconflict accuracy: {correct/scored:.3f} ({correct}/{scored})")
    print(f"excluded (call failed): {failed}")

    truncated = sum(
        1 for record in records
        if record.get("truncated") and not record.get("excluded")
    )

    if truncated:
        print(f"truncated by --max-tokens: {truncated}")

    header = "label\\pred  " + "  ".join(f"{label:>6}" for label in columns)
    print("\n" + header)

    for label in labels:
        row = "  ".join(f"{matrix[label][other]:>6}" for other in columns)
        print(f"{label:<10} {row}")

    print("\nlabel       precision  recall     f1")

    for label in labels:
        true_positive = matrix[label][label]
        predicted_positive = sum(matrix[truth][label] for truth in labels)
        actual_positive = sum(matrix[label][other] for other in columns)
        precision = true_positive / predicted_positive if predicted_positive else 0.0
        recall = true_positive / actual_positive if actual_positive else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        print(f"{label:<10}  {precision:.3f}      {recall:.3f}      {f1:.3f}")


def dataset_identity(path, canonical, **settings):
    """Identify the exact input rows and the evaluation condition for resume/report."""
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    canonical_digest = hashlib.sha256(canonical.read_bytes()).hexdigest()
    return {
        "dataset_version": "v5" if digest == canonical_digest else "custom",
        "dataset_sha256": digest,
        **settings,
    }


def resume_records(path, resume, identity):
    rows = read_jsonl(path) if resume else []
    if any(any(row.get(key) != value for key, value in identity.items()) for row in rows):
        raise SystemExit(
            f"{path} contains results for a different dataset, model or input condition. "
            "Set a fresh --output path before running again."
        )
    if resume:
        ensure_trailing_newline(path)
    return rows


def main():
    global IMAGE_ROOT, IMAGE_MAX_PIXELS

    parser = argparse.ArgumentParser(description="Evaluate a model on the built items.")
    parser.add_argument("--items", default=str(ITEMS), help="items JSONL")
    parser.add_argument("--conflicts", default=None, help="conflict items JSONL (--mode conflicts)")
    parser.add_argument(
        "--conflict-text-only",
        action="store_true",
        help="run the conflict task without images as a wording-only control",
    )
    parser.add_argument(
        "--conflict-eligibility",
        choices=["scoreable", "quarantined"],
        default="scoreable",
        help="evaluate only scoring-eligible conflicts (default) or only the "
        "quarantined audit rows; the latter are never included in accuracy",
    )
    parser.add_argument(
        "--output",
        help="per-answer JSONL (default: data/eval_results/cfff/_scratch/<model>/<mode>.jsonl)",
    )
    parser.add_argument("--model", default=None, help="model id (defaults to CFFF_MODEL/LLM_MODEL)")
    parser.add_argument("--base-url", default=None, help="override CFFF_BASE_URL/LLM_BASE_URL")
    parser.add_argument("--api-key", default=None, help="override CFFF_API_KEY/LLM_API_KEY")
    parser.add_argument(
        "--variants",
        default="photo,text_b",
        help="comma separated: photo, text_b, text_a",
    )
    parser.add_argument(
        "--mode",
        default="items",
        choices=["items", "conflicts"],
        help="items: multiple-answer diagnosis task; conflicts: three-class image/text check",
    )
    parser.add_argument("--limit", type=int, default=None, help="evaluate the first N items/records")
    parser.add_argument(
        "--exclude",
        default="",
        help="comma separated item ids to skip",
    )
    parser.add_argument(
        "--image-root",
        default=str(IMAGE_ROOT),
        help="directory holding the case image folders (defaults to data/benchmark/images)",
    )
    parser.add_argument(
        "--max-image-pixels",
        type=int,
        default=None,
        help="downscale images above this many pixels before encoding (GLM workaround)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=256,
        help="generation budget per call (raise it for thinking models)",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        help="attempts per call before the row is marked excluded (default: 3); "
        "a throttled endpoint needs more, one attempt waits five, ten, twenty ... seconds",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="answers in flight at once (default: 1, fully sequential); raise it for a "
        "slow reasoning model, but the endpoint throttles a whole deployment per model",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="seconds to wait for one reply before giving up on that attempt "
        "(default: 600); a hung request otherwise holds a worker slot for a quarter hour",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="keep finished rows in --output and only ask the missing ones",
    )
    args = parser.parse_args()
    if args.conflict_text_only and args.mode != "conflicts":
        parser.error("--conflict-text-only requires --mode conflicts")
    if args.retries < 1:
        parser.error("--retries must be at least 1")
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.timeout < 1:
        parser.error("--timeout must be at least 1")
    if args.max_tokens < 1:
        parser.error("--max-tokens must be at least 1")

    IMAGE_ROOT = Path(args.image_root)
    IMAGE_MAX_PIXELS = args.max_image_pixels

    if args.base_url:
        os.environ["CFFF_BASE_URL"] = args.base_url
        os.environ["LLM_BASE_URL"] = args.base_url
    if args.api_key:
        os.environ["CFFF_API_KEY"] = args.api_key
        os.environ["LLM_API_KEY"] = args.api_key

    # Without a key every call fails the same way, and the per-variant retry
    # turns that into a row of zeros marked "excluded" — a missing key looks
    # like a model that scores 0. Refuse to start instead.
    if not llm.is_configured():
        raise SystemExit(
            "no API key: set CFFF_API_KEY (or LLM_API_KEY), or pass --api-key. "
            "A local server that ignores auth still needs a placeholder value."
        )

    if args.output is None:
        # One directory per model, because report_eval.py reads
        # ``<model>/{items,conflicts}.jsonl`` and a flat file would silently
        # never be summarised. Model ids with a slash (``org/model``) must not
        # become a nested path.
        output_name = "conflicts_text_only" if args.conflict_text_only else args.mode
        model_dir = re.sub(r"[^A-Za-z0-9._-]+", "-", args.model or llm.model_name()).strip("-")
        args.output = str(RESULTS / (model_dir or "model") / f"{output_name}.jsonl")
    if args.mode == "conflicts":
        return run_conflicts(args)

    variants = [name.strip() for name in args.variants.split(",") if name.strip()]
    unknown = set(variants) - {"photo", "text_b", "text_a"}

    if unknown:
        raise SystemExit(f"unknown variant(s): {sorted(unknown)}")

    items = load_items(
        args.items,
        args.limit,
        exclude={name.strip() for name in args.exclude.split(",") if name.strip()},
    )
    originals = load_corpus_text() if "text_a" in variants else {}

    if not items:
        raise SystemExit(f"no items in {args.items}")

    if "text_a" in variants:
        # Without the verbatim text the variant is just text_b under another name,
        # which would look like a valid control in the results file.
        absent = [item["item_id"] for item in items if not originals.get(item["case_id"])]

        if absent:
            raise SystemExit(
                f"text_a needs the original case text, missing for {len(absent)} item(s) "
                f"({', '.join(absent[:5])}); is {CASES.name} present and complete?"
            )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    identity = dataset_identity(args.items, ITEMS, model=args.model or llm.model_name())
    existing = resume_records(output, args.resume, identity)

    # Only a successful call is a finished row: a row marked ``excluded`` is a
    # failed call and has to be retried on resume.
    done = {
        (record["item_id"], record["variant"])
        for record in existing
        if not record.get("excluded")
    }

    if existing:
        print(f"[resume] {len(done)} finished (item, variant) pair(s) in {output}")

    all_records = list(existing)
    started = time.time()
    mode = "a" if args.resume else "w"

    # One task per (item, variant) rather than per item: the three variants of
    # one item share nothing, and a slow first variant would otherwise hold the
    # other two back while the pool sits idle.
    tasks = [
        (item, name)
        for item in items
        for name in variants
        if (item["item_id"], name) not in done
    ]

    print(
        f"[run] {len(tasks)} call(s) over {len(items)} item(s) and up to "
        f"{len(variants)} variant(s), workers={args.workers}",
        flush=True,
    )

    def work(task):
        item, name = task
        return evaluate_item(
            item,
            [name],
            args.model,
            originals.get(item["case_id"], ""),
            retries=args.retries,
            max_tokens=args.max_tokens,
            timeout=args.timeout,
        )

    with open(output, mode, encoding="utf-8") as handle:
        write_lock = threading.Lock()

        def store(number, task, records):
            item, name = task
            flags = " ".join(f"{r['variant']}={r['score']:.2f}" for r in records)

            # One held lock for the rows and the flush: two threads writing
            # between the rows of one answer would interleave them.
            with write_lock:
                for record in records:
                    record.update(identity)
                    all_records.append(record)
                    # Flush per answer: a run of several hundred calls should
                    # not lose everything to one crash.
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()

            print(f"[{number:3d}/{len(tasks)}] {item['item_id']} {name} | {flags}", flush=True)

        run_tasks(tasks, work, args.workers, store)

    # A resumed run can hold two rows for the same key (one retried); the later
    # row wins, but a failed retry must not overwrite an earlier success.
    deduped = {}
    for record in all_records:
        key = (record["item_id"], record["variant"])
        previous = deduped.get(key)

        if previous is not None and not previous.get("excluded") and record.get("excluded"):
            continue

        deduped[key] = record

    all_records = list(deduped.values())

    write_jsonl(output, all_records)

    quality_exclude = {
        item['item_id'] for item in items
        if item.get('image_quality', {}).get('visual_gap_eligible') is False
    }
    summarise(all_records, quality_exclude)
    print(f"\nresults -> {output} | {time.time() - started:.0f}s")


def run_conflicts(args):
    """Evaluate the three-class 图文冲突 task."""

    path = args.conflicts if args.conflicts else str(CONFLICTS)

    records = []

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    eligibility = getattr(args, "conflict_eligibility", "scoreable")
    quarantined = sum(row.get('scoring_eligible') is False for row in records)
    if eligibility == "quarantined":
        records = [row for row in records if row.get('scoring_eligible') is False]
        if not records:
            print("[quality] no quarantined conflict records; nothing to audit")
            return 0
        print(
            f"[quality] audit-only: selected {len(records)} quarantined record(s); "
            "they are not scored"
        )
    else:
        records = [row for row in records if row.get('scoring_eligible') is not False]
        if quarantined:
            print(f"[quality] skipped {quarantined} quarantined conflict records before --limit")

    if args.limit is not None:
        records = records[: args.limit]

    if not records:
        raise SystemExit(f"no conflict records in {path}")

    print(f"conflict records: {len(records)} | model: {args.model or llm.model_name()}")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    identity = dataset_identity(
        path,
        CONFLICTS,
        input_mode="text_only" if args.conflict_text_only else "photo",
        model=args.model or llm.model_name(),
        conflict_eligibility=eligibility,
        audit_only=eligibility == "quarantined",
    )
    existing = resume_records(output, args.resume, identity)

    done = {
        record["conflict_id"]
        for record in existing
        if not record.get("excluded")
    }

    if existing:
        print(f"[resume] {len(done)} finished conflict row(s) in {output}")

    results = list(existing)
    started = time.time()
    mode = "a" if args.resume else "w"

    pending = [record for record in records if record["conflict_id"] not in done]

    print(
        f"[run] {len(pending)} conflict row(s), workers={args.workers}",
        flush=True,
    )

    def work(record):
        return evaluate_conflict(
            record,
            args.model,
            retries=args.retries,
            max_tokens=args.max_tokens,
            text_only=args.conflict_text_only,
            timeout=args.timeout,
        )

    with open(output, mode, encoding="utf-8") as handle:
        write_lock = threading.Lock()

        def store(number, record, result):
            with write_lock:
                result.update(identity)
                results.append(result)
                handle.write(json.dumps(result, ensure_ascii=False) + "\n")
                handle.flush()

            if number % 5 == 0 or number == len(pending):
                print(
                    f"  [{number}/{len(pending)}] {record['conflict_id']} -> {result['predicted']}",
                    flush=True,
                )

        run_tasks(pending, work, args.workers, store)

    deduped = {}
    for result in results:
        key = result["conflict_id"]
        previous = deduped.get(key)

        if previous is not None and not previous.get("excluded") and result.get("excluded"):
            continue

        deduped[key] = result

    results = list(deduped.values())

    write_jsonl(output, results)

    if eligibility == "quarantined":
        print(
            f"\nAudit-only output for {sum(1 for row in results if not row.get('excluded'))} "
            "quarantined row(s); accuracy is not computed"
        )
    else:
        summarise_conflicts(results)
        risk_groups = {row['pair_id'] for row in records if row.get('quality_limited_sources')}
        if risk_groups:
            risk_ids = {row['conflict_id'] for row in records if row.get('pair_id') in risk_groups}
            print(f"\nSensitivity analysis: exclude {len(risk_groups)} groups with known low-quality sources")
            summarise_conflicts([row for row in results if row['conflict_id'] not in risk_ids])
    print(f"\nresults -> {output} | {time.time() - started:.0f}s")

    return 0


if __name__ == "__main__":
    sys.exit(main())
