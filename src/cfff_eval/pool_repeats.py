"""Pool repeated baseline runs into one table.

``<results-dir>/r1|r2|r3/`` hold the same items answered three times. A
single run's point estimate is not stable enough to publish on its own -- two
identical runs of the same model moved the paired delta by several points -- so
the repeat is the unit that has to be reported, not just the mean.

The pooled number averages each item over the repeats first and then averages
over items, which keeps every item at equal weight even when a repeat is still
running and covers fewer items. The spread column is the run-to-run range of the
same quantity, and the flip count is how many (item, variant) answers changed
between repeats: that is the noise floor below which any later difference should
be treated as noise.
"""

import argparse
import sys
from collections import defaultdict
from pathlib import Path

import report_eval as report

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "data" / "eval_results" / "cfff"
VARIANTS = ("photo", "text_b", "text_a")
CONFLICT_FILES = ("conflicts.jsonl", "conflicts_text_only.jsonl")


def read(path):
    return report.load_jsonl(path)


def repeat_dirs(root):
    """``r1``, ``r2``, ... in numeric order, ignoring scratch directories."""

    found = []

    for path in root.iterdir() if root.exists() else []:
        if path.is_dir() and path.name.startswith("r") and path.name[1:].isdigit():
            found.append((int(path.name[1:]), path))

    return [path for _, path in sorted(found)]


def scored(records):
    return [row for row in records if not row.get("excluded")]


def per_item(records):
    """``{(item, variant): score}`` after collapsing duplicate rows."""

    return {
        (row["item_id"], row["variant"]): row["score"]
        for row in report.dedup(scored(records), lambda row: (row["item_id"], row["variant"]))
    }


def by_variant(table):
    """Regroup a ``(item, variant)`` table as ``{variant: {item: score}}``."""

    grouped = defaultdict(dict)

    for (item, variant), score in table.items():
        grouped[variant][item] = score

    return grouped


def model_block(name, repeats):
    """Build the pooled table and stability figures for one model."""

    per_repeat = []

    for path in repeats:
        file = path / name / "items.jsonl"

        if file.is_file():
            per_repeat.append((path.name, by_variant(per_item(read(file)))))

    if not per_repeat:
        return None

    lines = [f"## {name}", ""]
    lines.append("| 变体 | " + " | ".join(f"{label} ($n$)" for label, _ in per_repeat) + " | 合并均值 | 极差 |")
    lines.append("| --- | " + " | ".join("---:" for _ in per_repeat) + " | ---: | ---: |")

    for variant in VARIANTS:
        cells = []
        means = []
        pooled_items = {}

        for label, table in per_repeat:
            scores = table.get(variant, {})

            if not scores:
                cells.append("n/a")
                continue

            means.append(report.mean(list(scores.values())))
            cells.append(f"${means[-1]:.3f}$ (${len(scores)}$)")

            for item, score in scores.items():
                pooled_items.setdefault(item, []).append(score)

        if not pooled_items:
            continue

        pooled = report.mean([report.mean(values) for values in pooled_items.values()])
        spread = f"${max(means) - min(means):.3f}$" if len(means) > 1 else "n/a"
        lines.append(f"| `{variant}` | " + " | ".join(cells) + f" | ${pooled:.3f}$ | {spread} |")

    lines.append("")

    # Paired delta: computed inside each repeat from items that carry both
    # variants, so a partially finished repeat cannot pair an item with itself.
    deltas = []

    for label, table in per_repeat:
        photo = table.get("photo", {})
        text = table.get("text_b", {})
        pairs = [
            (item, photo[item] - text[item])
            for item in sorted(photo)
            if item in text
        ]
        deltas.append((label, report.mean([difference for _, difference in pairs]), pairs))

    if any(pairs for _, _, pairs in deltas):
        lines.append("| 重复 | $\\Delta\\mathrm{acc}$ | $n$ |")
        lines.append("| --- | ---: | ---: |")

        for label, value, pairs in deltas:
            lines.append(
                f"| {label} | "
                + (f"${report.signed(value)}$" if pairs else "n/a")
                + f" | ${len(pairs)}$ |"
            )

        lines.append("")

        # Pool per item first: one number per item averaged over the repeats, so
        # the interval describes the item sample rather than one run's luck.
        pooled = defaultdict(list)
        for _, _, pairs in deltas:
            for item, difference in pairs:
                pooled[item].append(difference)
        pooled_values = [report.mean(values) for values in pooled.values()]

        values = [value for _, value, pairs in deltas if pairs]
        spread = f"${max(values) - min(values):.3f}$" if len(values) > 1 else "n/a"
        lines.append(
            f"- 合并 $\\Delta\\mathrm{{acc}}$ = **${report.signed(report.mean(values))}$**"
            + (f" (各次 ${report.signed(min(values))}$ 至 ${report.signed(max(values))}$，极差 {spread})" if len(values) > 1 else "")
        )

        ci = report.bootstrap_ci(pooled_values)
        first_pairs = next(pairs for _, _, pairs in deltas if pairs)
        p_value, positive, negative = report.sign_test([difference for _, difference in first_pairs])
        lines.append(
            f"- 逐题先取重复均值的 $95\\%$ CI ${report.interval(ci)}$ ($n = {len(pooled_values)}$); "
            f"{deltas[0][0]} 符号检验 $p$ = ${p_value:.3f}$ ($+{positive}$ / $-{negative}$)"
        )
        lines.append("")

    # Run-to-run instability, the quantity the repeats exist to measure.
    keys = defaultdict(list)
    for _, table in per_repeat:
        for variant, scores in table.items():
            for item, score in scores.items():
                keys[(item, variant)].append(score)

    repeated = {key: values for key, values in keys.items() if len(values) > 1}
    flipped = sorted(key for key, values in repeated.items() if len(set(values)) > 1)

    if repeated:
        flip_rate = len(flipped) / len(repeated)
        lines.append(
            f"- 逐题翻转: ${len(flipped)}$ / ${len(repeated)}$ 个 (题目、变体)在重复之间分数不一致，"
            f"不一致率 ${flip_rate * 100:.1f}\\%$."
        )
        lines.append("")

    if flipped:
        ids = sorted({item for item, _ in flipped})
        listing = ", ".join(ids[:15]) + (" ..." if len(ids) > 15 else "")
        lines.append(f"- 翻转涉及 ${len(ids)}$ 道题: {listing}")
        lines.append("")

    return "\n".join(lines)


def conflicts_block(name, repeats):
    """Conflict accuracy and repeat stability across every repeat that carries the task."""

    by_mode = defaultdict(dict)

    for repeat in repeats:
        for filename in CONFLICT_FILES:
            file = repeat / name / filename
            if not file.is_file():
                continue
            for row in scored(read(file)):
                mode = "text_only" if row.get("input_mode") == "text_only" else "photo"
                by_mode[mode].setdefault(repeat.name, {})[row["conflict_id"]] = bool(
                    row.get("correct")
                )

    if not by_mode:
        return None

    labels = [repeat.name for repeat in repeats]
    lines = [
        f"### {name} 冲突任务",
        "",
        "| 条件 | " + " | ".join(f"{label} ($n$)" for label in labels) + " | 合并均值 | 极差 |",
        "| --- | " + " | ".join("---:" for _ in labels) + " | ---: | ---: |",
    ]

    for mode in ("photo", "text_only"):
        per_repeat = by_mode.get(mode, {})
        if not per_repeat:
            continue

        cells = []
        per_repeat_means = []
        for label in labels:
            scores = per_repeat.get(label, {})
            if not scores:
                cells.append("n/a")
                continue
            accuracy = report.mean([1.0 if value else 0.0 for value in scores.values()])
            per_repeat_means.append(accuracy)
            cells.append(f"${accuracy:.3f}$ (${len(scores)}$)")

        pooled_ids = sorted({key for scores in per_repeat.values() for key in scores})
        pooled = report.mean(
            [
                report.mean(
                    [1.0 if per_repeat[label][key] else 0.0
                     for label in labels if key in per_repeat.get(label, {})]
                )
                for key in pooled_ids
            ]
        )
        spread = (
            f"${max(per_repeat_means) - min(per_repeat_means):.3f}$"
            if len(per_repeat_means) > 1
            else "n/a"
        )
        lines.append(
            f"| `{mode}` | " + " | ".join(cells) + f" | ${pooled:.3f}$ | {spread} |"
        )

    lines.append("")
    for mode in ("photo", "text_only"):
        per_repeat = by_mode.get(mode, {})
        keys = sorted({key for scores in per_repeat.values() for key in scores})
        repeated = {
            key: [bool(scores[key]) for label, scores in per_repeat.items() if key in scores]
            for key in keys
        }
        repeated = {key: values for key, values in repeated.items() if len(values) > 1}
        if not repeated:
            continue
        flipped = [key for key, values in repeated.items() if len(set(values)) > 1]
        lines.append(
            f"- `{mode}` 逐题翻转: ${len(flipped)}$ / ${len(repeated)}$ 个 `conflict_id` 在重复间答案不一致."
        )

    lines.append("")
    return "\n".join(lines)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Pool repeated baseline runs.")
    parser.add_argument("--root", type=Path, default=RESULTS)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    repeats = repeat_dirs(args.root)

    if not repeats:
        raise SystemExit(f"no repeat directories under {args.root}")

    models = sorted(
        path.name
        for path in repeats[0].iterdir()
        if path.is_dir() and not path.name.startswith("_") and (path / "items.jsonl").is_file()
    )

    if not models:
        raise SystemExit(f"no model directories under {repeats[0]}")

    blocks = [
        f"# 重复基线汇总 (${len(repeats)}$ 次重复)",
        "",
        f"重复目录: {', '.join(path.name for path in repeats)}. "
        "每个条件列出各次实际计入的题数; 合并均值先对每个 conflict_id 跨重复取均值，"
        "再对 conflict_id 等权取均值.",
        "",
    ]

    for name in models:
        block = model_block(name, repeats)

        if block:
            blocks.append(block)

        conflict = conflicts_block(name, repeats)

        if conflict:
            blocks.append(conflict)

    text = "\n".join(blocks).rstrip() + "\n"
    out = args.out or (args.root / "summary.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Explicit LF: ``report_eval.py`` writes its summary the same way, so a
    # regeneration on Windows does not show up as a whole-file diff.
    out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    print(f"summary -> {out}")


if __name__ == "__main__":
    main()
