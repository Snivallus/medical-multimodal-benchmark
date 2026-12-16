import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

# Make ``common`` importable when the script is run directly from any directory.
_SRC_ROOT = Path(__file__).resolve().parents[1]
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from common.cfff import chat, model_name  # noqa: E402
from utils import Tee, dump_case_incrementally, copy_images  # noqa: E402

MAX_CASE_TEXT_LENGTH = 3000  # limit input text length
DUPLICATE_STRING_MIN_LEN = 10

# ======================
# Redirect stdout/stderr to log file
# ======================
LOG_DIR = Path("./logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

log_file = LOG_DIR / f"run_filter_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

sys.stdout = Tee(log_file)
sys.stderr = sys.stdout

print(f"[LOG] Logging started: {log_file}")

# ======================
# Case -> text
# ======================
def case_to_text(case):

    parts = []
    seen_values = set()  # 用于去重

    def stringify_dict(d):
        """将 dict 转为 - key: value 格式"""
        items = []

        for k, v in d.items():
            if isinstance(v, str):
                if v not in seen_values:
                    items.append(f"- {k}: {v}")
                    seen_values.add(v)
            elif isinstance(v, dict):
                sub = stringify_dict(v)
                if sub:
                    items.append(f"- {k}: {sub}")

        return "; ".join(items)

    for key, value in case.items():

        # 跳过非文本字段
        if key in ("case_idx", "url", "images"):
            continue

        if isinstance(value, str):
            if value not in seen_values:
                parts.append(f"【{key}】{value}")
                seen_values.add(value)

        elif isinstance(value, dict):
            text = stringify_dict(value)
            if text:
                parts.append(f"【{key}】{text}")

    case_text = "\n".join(parts)
    print(f"case text length: {len(case_text)}")
    if len(case_text) > MAX_CASE_TEXT_LENGTH:
        print(f"case text too long, truncated to {MAX_CASE_TEXT_LENGTH} chars")
        case_text = case_text[:MAX_CASE_TEXT_LENGTH]

    return case_text

# ======================
# Parse yes/no from model response
# ======================
def parse_yes_no(text):
    """Extract a yes/no decision from a model answer."""

    text = (text or "").strip()

    if not text:
        return None

    # Prefer a standalone final line, then an explicit answer label, then the
    # final sentence. Reasoning models may put a short explanation before it.
    for line in reversed([part.strip() for part in text.splitlines() if part.strip()]):
        match = re.match(r'^[\[\(（"“”]*(是|否)\s*[。.!！]?\s*$', line)
        if match:
            return match.group(1)

    match = re.search(r"(?:回答|答案|结论|判断)\s*[：:]\s*[\[\(（\"“\"]*(是|否)", text)
    if match:
        return match.group(1)

    match = re.search(r"(是|否)\s*[。.!！]?\s*$", text)
    if match:
        return match.group(1)

    # Some thinking models mention both words in their reasoning. A leading
    # decision token is still the best remaining signal.
    match = re.match(r"^\s*[\[\(（\"“\"]*(是|否)", text)
    if match:
        return match.group(1)

    return None

# ======================
# Chat once and get yes/no
# ======================
def chat_once(model, prompt, temperature, top_p, max_tokens, timeout, retries):

    messages = [{"role": "user", "content": prompt}]
    return chat(
        messages,
        model=model,
        temperature=temperature,
        top_p=top_p,
        max_tokens=max_tokens,
        timeout=(10, timeout),
        retries=retries,
    )

# ======================
# Judge case with multiple votes
# ======================
def judge_case(
    model,
    prompt,
    vote_rounds,
    temperature=0.3,
    top_p=0.9,
    max_tokens=1024,
    timeout=600,
    retries=3,
):

    yes_count = 0
    no_count = 0

    for i in range(vote_rounds):
        resp = None
        try:
            resp = chat_once(model, prompt, temperature, top_p, max_tokens, timeout, retries)
            decision = parse_yes_no(resp)
        except Exception as e:
            print(f"[ERROR] inference failed: {e}")
            decision = None

        if decision == "是":
            yes_count += 1
        elif decision == "否":
            no_count += 1

        print(f"vote {i+1}: {resp}")

        # 提前结束 (投票稳定化)
        if yes_count >= vote_rounds // 2 + 1:
            return True

        if no_count >= vote_rounds // 2 + 1:
            return False

    return yes_count > no_count

# ======================
# 检查对象或其嵌套字典中是否有键名包含“诊断”
# ======================
def has_diagnosis_key(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if "诊断" in k:
                return True
            if isinstance(v, dict):
                if has_diagnosis_key(v):
                    return True
    return False

# ======================
# 收集所有诊断相关字段文本
# ======================
def collect_diagnosis_text(d):
    texts = []
    for k, v in d.items():
        if "诊断" in k and isinstance(v, str):
            texts.append(v)
        elif isinstance(v, dict):
            texts.extend(collect_diagnosis_text(v))
    return texts

# ======================
# Prompt
# ======================
PROMPT_TEMPLATE_1 = """
你是医学病例数据筛选助手。

任务：
判断病例中的诊断结果是否与标题所描述的内容相关联。

标题：{title}
诊断内容：{diagnosis_combined}

如果诊断与标题内容相关, 回答：是
如果不相关, 回答：否

不要输出解释, 只输出“是”或“否”。
"""

PROMPT_TEMPLATE_2 = """
你是医学病例数据筛选助手。

任务：
判断下面的病例是否包含【明确诊断结果】。

“明确诊断结果”的定义：
1. 有清晰的疾病名称或临床诊断结论, 无需猜测。
2. 排除“可能”、“疑似”、“待排查”等不确定表述。
3. 可以来自病例的任何部分, 包括：
   - 标题
   - 简要描述
   - 摘要
   - 病案介绍
   - 诊治过程
   - 其他临床信息段落

注意：
- 只要病例文本中暗示了最终诊断结果, 即使没有专门的“诊断”字段, 也应判断为“是”。
- 如果病例没有任何明确或可推断的诊断信息, 判断为“否”。
- 不要输出任何解释、理由或额外文本, 只回答“是”或“否”。

病例：
{case_text}
"""

# ======================
# Main filtering
# ======================
def filter_cases(
    input_json,
    output_json,
    discard_json,
    image_root,
    new_image_root,
    vote_rounds,
    temperature=0.3,
    top_p=0.9,
    max_tokens=1024,
    model=None,
    limit=None,
    timeout=600,
    api_retries=3,
):
    model = model or model_name()

    try:
        # -------------------
        # 读取输入 JSON
        # -------------------
        with open(input_json, encoding="utf-8") as f:
            data = json.load(f)

        cases = data["cases"]

        if limit is not None:
            cases = cases[:limit]

        # -------------------
        # 去重准备（跨 case + 内部重复）
        # -------------------
        # string_to_case_idx:
        #   记录某个字符串出现在哪些 case 中
        #   string -> {case_idx1, case_idx2, ...}
        #
        # case_idx_to_strings:
        #   每个 case 中出现的字符串及其路径
        #   case_idx -> [(string, path), ...]
        #
        # case_string_count:
        #   每个 case 中每个字符串出现次数
        #   case_idx -> {string: count}
        # -------------------
        string_to_case_idx = {}
        case_idx_to_strings = {}
        case_string_count = {}

        for case in cases:

            case_idx = case["case_idx"]

            # collected:
            #   存储该 case 中所有字符串及其路径
            #   [(string, "字段路径"), ...]
            collected = []

            # -------------------
            # 递归提取 case 中的所有字符串
            # -------------------
            def collect_strings(obj, path=""):
                if isinstance(obj, str):
                    # 记录字符串及其字段路径
                    collected.append((obj, path))

                elif isinstance(obj, dict):
                    for k, v in obj.items():
                        new_path = f"{path}.{k}" if path else k
                        collect_strings(v, new_path)

                elif isinstance(obj, list):
                    for i, v in enumerate(obj):
                        new_path = f"{path}[{i}]"
                        collect_strings(v, new_path)

            collect_strings(case)
            case_idx_to_strings[case_idx] = collected

            # -------------------
            # 统计字符串出现次数
            # -------------------
            string_count = {}
            for s, path in collected:
                # 忽略过短字符串
                if len(s) < DUPLICATE_STRING_MIN_LEN:
                    continue

                # 记录该 case 内出现次数
                string_count[s] = string_count.get(s, 0) + 1

                # 记录该字符串出现在哪些 case
                if s not in string_to_case_idx:
                    string_to_case_idx[s] = set()

                string_to_case_idx[s].add(case_idx)

            case_string_count[case_idx] = string_count

        # -------------------
        # 跨 case + 内部重复判定
        #
        # 只删除满足以下两个条件的 case: 
        #
        # 1. 某字符串在该 case 中出现 >= 2 次
        # 2. 同时该字符串也出现在其他 case 中
        # -------------------
        duplicate_case_idx = {}
        for case_idx, string_count in case_string_count.items():
            for s, count in string_count.items():
                # case 内必须重复
                if count < 2:
                    continue

                # 该字符串必须跨 case 出现
                if len(string_to_case_idx.get(s, set())) <= 1:
                    continue

                duplicate_case_idx.setdefault(case_idx, set()).add(s)

        kept_cases = []
        discarded_cases = []
        for case in cases:
            idx = case["case_idx"]
            # -------------------
            # 删除跨 case + 内部重复的 case
            # -------------------
            if idx in duplicate_case_idx:
                discarded_cases.append(case)
                print(
                    f"Duplicate (internal + cross-case), discard case {idx}, strings:\n"
                    f"{duplicate_case_idx[idx]}\n"
                )
                continue

            # -------------------
            # 同一 case 内部重复清理
            # 
            # 如果一个字符串在多个字段重复, 
            # 删除重复字段, 只保留一个.
            # -------------------
            pairs = case_idx_to_strings[idx]

            # string -> [path1, path2, ...]
            string_paths = {}

            for s, path in pairs:
                if len(s) < DUPLICATE_STRING_MIN_LEN:
                    continue
                string_paths.setdefault(s, []).append(path)

            repeated_strings = []

            for s, paths in string_paths.items():
                if len(paths) <= 1:
                    continue
                # 忽略仅标题重复的情况
                non_title_paths = [p for p in paths if not p.startswith("标题")]
                if len(non_title_paths) <= 1:
                    continue
                repeated_strings.append(s)

            # -------------------
            # 删除重复字段
            # -------------------
            if repeated_strings:
                def remove_repeated(obj, path=""):
                    if isinstance(obj, dict):
                        keys_to_delete = []
                        for k, v in obj.items():
                            new_path = f"{path}.{k}" if path else k
                            # 永远保留标题
                            if new_path == "标题":
                                continue

                            if isinstance(v, str) and v in repeated_strings:
                                keys_to_delete.append(k)

                            else:
                                remove_repeated(v, new_path)

                        for k in keys_to_delete:
                            del obj[k]

                    elif isinstance(obj, list):
                        for i in range(len(obj) - 1, -1, -1):
                            v = obj[i]
                            if isinstance(v, str) and v in repeated_strings:
                                obj.pop(i)
                            else:
                                remove_repeated(v, f"{path}[{i}]")

                remove_repeated(case)
                case["重复描述"] = "；".join(repeated_strings)
                print(
                    f"Internal repeated strings removed for case {idx}:\n"
                    f"{repeated_strings}\n"
                )

            kept_cases.append(case)

        print(
            f"De-duplication done, kept {len(kept_cases)} cases, "
            f"discarded {len(discarded_cases)} cases\n"
        )

        # -------------------
        # 模型筛选
        # 
        # 使用 LLM 判断 case 是否包含明确诊断
        # -------------------
        new_root = Path(new_image_root)

        final_kept_cases = []
        final_discarded_cases = discarded_cases.copy()

        for case in kept_cases:
            try:
                old_idx = case["case_idx"]

                # 如果 case 中存在诊断相关字段
                if has_diagnosis_key(case):
                    title = case.get("标题", "")
                    diagnosis_texts = collect_diagnosis_text(case)
                    diagnosis_combined = "；".join(diagnosis_texts)
                    prompt = PROMPT_TEMPLATE_1.format(
                        title=title,
                        diagnosis_combined=diagnosis_combined
                    )
                    keep = judge_case(
                        model,
                        prompt,
                        vote_rounds,
                        temperature,
                        top_p,
                        max_tokens,
                        timeout,
                        api_retries,
                    )
                else:
                    # 否则使用完整 case 文本判断
                    case_text = case_to_text(case)
                    prompt = PROMPT_TEMPLATE_2.format(case_text=case_text)
                    keep = judge_case(
                        model,
                        prompt,
                        vote_rounds,
                        temperature,
                        top_p,
                        max_tokens,
                        timeout,
                        api_retries,
                    )

                # -------------------
                # 保留 case
                # -------------------
                if keep:
                    new_idx = len(final_kept_cases)
                    new_case = case.copy()
                    new_case["case_idx"] = new_idx

                    # 复制图片到新目录
                    imgs = case.get("images", [])
                    old_paths = [os.path.join(image_root, img) for img in imgs]
                    try:
                        new_paths = copy_images(old_paths, new_idx, new_root)
                    except Exception as e:
                        print(f"[WARN] image copy failed: {e}")
                        new_paths = []
                    new_case["images"] = new_paths
                    final_kept_cases.append(new_case)
                    print(f"Kept case {old_idx} as new case {new_idx}\n")

                else:
                    final_discarded_cases.append(case)
                    print(f"Discarded by model case {old_idx}\n")
            
            except Exception as e:
                print(f"[ERROR] Case {case.get('case_idx')} failed: {e}")
                final_discarded_cases.append(case)
                continue

        # -------------------
        # 输出结果 JSON
        # -------------------
        dump_case_incrementally(
            output_json,
            {"total_cases": len(final_kept_cases)},
            final_kept_cases
        )

        dump_case_incrementally(
            discard_json,
            {"discarded_cases": len(final_discarded_cases)},
            final_discarded_cases
        )

        print("Filtering done.\n")
    
    finally:
        print("[DONE] CFFF filtering finished.")


if __name__ == "__main__":
    spider = Path(__file__).resolve().parent / "spider"
    parser = argparse.ArgumentParser(
        description="Filter crawled cases with a CFFF chat model."
    )
    parser.add_argument("--input", default=str(spider / "succeeded_cases.json"))
    parser.add_argument("--output", default=str(spider / "filtered_cases.json"))
    parser.add_argument("--discard", default=str(spider / "discarded_cases.json"))
    parser.add_argument("--image-root", default=str(spider / "raw_images"))
    parser.add_argument("--new-image-root", default=str(spider / "filtered_images"))
    parser.add_argument("--vote-rounds", type=int, default=5)
    parser.add_argument("--temperature", type=float, default=0.3)
    parser.add_argument("--top-p", type=float, default=0.9)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--model", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--api-retries", type=int, default=3)
    args = parser.parse_args()

    filter_cases(
        input_json=args.input,
        output_json=args.output,
        discard_json=args.discard,
        image_root=args.image_root,
        new_image_root=args.new_image_root,
        vote_rounds=args.vote_rounds,
        temperature=args.temperature,
        top_p=args.top_p,
        max_tokens=args.max_tokens,
        model=args.model,
        limit=args.limit,
        timeout=args.timeout,
        api_retries=args.api_retries,
    )