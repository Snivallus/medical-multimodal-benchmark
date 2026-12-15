# bench：中文真实病例的图文诊断评测集

`bench/data/` 是已冻结的数据集，随仓库分发，**clone 下来就能评测**：不需要爬虫、不需要上游语料、不需要出题脚本，也不需要任何构建步骤。

- **100 道不定项选择题**中，92 题有一个正确项，8 题有两个正确项。每题有 3 个干扰项和 1 至 4 张图。
- **300 条图文冲突候选记录**中，27 条（9 组）隔离，默认评测 **273 条**（支持、反驳、信息不足各 91 条）。
- 100 个源病例的原文（`cases.jsonl`）供 `text_a` 口径使用。
- 题图数量、总大小与文件哈希见 [`data/MANIFEST.json`](data/MANIFEST.json)。

本分支是基于 [Snivallus 原版](https://github.com/Snivallus/medical-multimodal-benchmark/tree/974a706de082df4f2fb52fd8ddbd67d4ac7fcb6a) 的参考修订。18 题保持原样，71 题在原病例内修改，撤下的 11 题各补入一个新病例。可从[独立审阅清单](../checklist/review_checklist.md)、[替换对照与修订后评分依据](REVIEW_CHANGES.md)和[冲突题逐组表](CONFLICT_REVIEW.md)核对。尚未经临床专家裁定，也未重新实测模型。

历史材料包括 [V2 选题记录](CURATION_V2.md)、[前次问题清单](ISSUE_CHECKLIST.md)、[旧版审查](REVIEW.md)及[旧版文本审计](TEXT_AUDIT.md)。复现旧基线请使用对应提交，修订数据请写入独立目录。

---

## 目录

```bash
bench/
├── requirements.txt
├── evaluate.py         # 变体评测（items 模式）与图文冲突（conflicts 模式）
├── freeze_data.py      # 重算 / 校验 MANIFEST.json
├── check_conflict_pairs.py # 核对跨病例配对、金标与来源
├── llm.py              # OpenAI 兼容客户端（重试、JSON 修复、按阶段指定模型）
├── medical.py          # 模态识别、诊断解析、合并症分离、评分口径
├── report_eval.py      # 汇总逐题结果：配对 bootstrap、符号检验、分层表
├── run_vlm_eval.py     # 本地 vLLM 起服务并批量跑三模型
├── data/
│   ├── items.jsonl             # 100 题
│   ├── conflict_items.jsonl    # 300 条候选，默认评分273条
│   ├── cases.jsonl             # 100 个源病例的原始记录（text_a 用）
│   ├── MANIFEST.json           # 计数 + 每个文件的 sha256
│   └── images/<case>/          # 两套题引用 172 张图，另保留历史图
├── REVIEW_CHANGES.md   # 参考修订、替换对照和判读依据
├── CURATION_V2.md      # 历史选题记录
├── ISSUE_CHECKLIST.md  # 问题清单处理、低清风险及验证结果
├── CONFLICT_REVIEW.md  # 当前100组冲突的逐组可见依据和隔离理由
├── LEGACY_CONFLICT_MAP.md # 旧84条反驳记录与新组的对照
├── AUDIT_V2.md         # 用真实模型逐题测文本可答性与图像增益（分层结果）
├── audit_items.py      # 由逐题结果生成上述分层表与泄漏/不可读候选
├── test_quality_controls.py # 隔离与质量统计的回归测试
├── test_review_snapshot.py  # 数量、来源、替换与历史配图校验
├── RESULTS.md          # 旧版三模型评测报告
├── REVIEW.md           # 数据审查档案（历史，见文末说明）
├── TEXT_AUDIT.md       # 逐题文本充分性审查（哪些题不看图也能答，附修复记录）
└── results/            # 最终逐题结果与 summary.md（日志、smoke 本地）
```

---

## 快速开始

```bash
pip install -r bench/requirements.txt

export LLM_API_KEY=<your key>
export LLM_BASE_URL=http://localhost:8000/v1
export LLM_MODEL=Qwen/Qwen3-VL-8B-Instruct

python bench/freeze_data.py --verify            # 先确认数据完整
python bench/evaluate.py --variants photo,text_b --output bench/results/_review/model/items.jsonl
```

任何 OpenAI 兼容端点都行（vLLM、Ollama、AI STORE、DeepSeek……），三个变量也可以写成 `bench/.env`（该文件被 git 忽略），或者用 `--base-url` / `--api-key` / `--model` 直接指定。

---

## 三种变体

同一道题、同一套提示词，**只换证据**：

| 变体 | 输入 | 用途 |
| --- | --- | --- |
| `photo` | 图片 + 去诊断化文本 | 主评测 |
| `text_b` | 只给去诊断化文本（遮图） | **主指标**的图像必要性对照 |
| `text_a` | 病例原文（保留影像结论），遮图 | proposal 字面口径的严格对照 |

`text_a` 的原文来自 `data/cases.jsonl`。**缺行时脚本直接报错退出**，不会退化成 `text_b` 再冒充一个"严格对照"。

---

## 指标口径

单题得分用部分给分 + 错选扣分：

$$\text{score}_i=\operatorname{clip}\!\left(\frac{TP_i-FP_i}{|G_i|},\,0,\,1\right)$$

$G_i$ 为正确诊断集合，$TP$ 为选中的正确项数，$FP$ 为选中的错误项数。全选得 0 分；单选题（$|G|=1$）退化为 0/1 准确率，因此

$$\Delta\mathrm{acc}_i=\mathrm{acc}_i(\text{图文})-\mathrm{acc}_i(\text{纯文本})$$

仍是准确率之差。`evaluate.py` 会打印：

- 各变体的平均分与**主要诊断命中率**（题目 `main_diagnosis` 标注的那一项是否被选中；它不是选项表里的第一个正确项）；
- `delta_acc (photo - text_b)`，以及 `Δ>0` / `Δ=0` / `Δ<0` 的题目数。

两个纯文本条件都要报：**`text_b`（主指标）**用改写后的文本衡量增加图像后的变化；题干仍可能有诊断线索，差值本身不能证明模型是否看图。**`text_a`（严格对照）**照搬病例原文，对应 proposal 字面口径。

9 道题保留 `status=pilot_quality_limited` 和 `image_quality.visual_gap_eligible=false`。诊断题仍保留 100 题的描述性结果；汇总报告另列排除这些题后的配对差值及区间，不能将其低分用于证明模型视觉能力差。旧版 T1/T2/T3 评级只作历史线索，不自动沿用至修订题。

冲突候选记录覆盖全部 100 个诊断病例，默认评分覆盖其中 91 组。每组提供固定的临床文本和诊断或征象。支持项配同一病例的图，反驳项要求目标部位和判别形态可见，信息不足项缺少判别证据。9 组的原反驳已保守改为信息不足并整组隔离，等待专科复核；不能进入训练或准确率分母。模型只能看到文字与配图。可评分组每组三条共享相同可见文本，三类各一条。

---

## 常用命令

下方列出原有脚本和默认路径。参考修订请使用[独立输出示例](REVIEW_CHANGES.md#复核与复现)，避免覆盖已有结果。重复采样和修补脚本默认写入历史基线目录。

```bash
# 全量三变体（300 次调用）；输出到 bench/results/_v2/<模型>/items.jsonl
python bench/evaluate.py --variants photo,text_b,text_a

# 冒烟测试：先跑 5 题，单独放一层，避免污染正式输出
python bench/evaluate.py --limit 5 --variants photo,text_b \
    --output bench/results/_v2/_smoke/items.jsonl

# 图文冲突三分类（自动排除27条隔离记录，273次调用）
python bench/evaluate.py --mode conflicts

# 冲突题遮图对照，默认写入同一目录下的独立文件
python bench/evaluate.py --mode conflicts --conflict-text-only

# 指定输出文件与端点
python bench/evaluate.py --variants photo,text_b \
    --output bench/results/_v2/local-qwen/items.jsonl \
    --base-url http://localhost:8000/v1 --model Qwen/Qwen3-VL-8B-Instruct

# 慢模型并发跑（每题一个并发槽，不与同题的其它变体互相等待）
python bench/evaluate.py --variants photo,text_b,text_a --workers 8 --timeout 600

# 多次重复采样（结果按重复分目录，再跨重复汇总）
python bench/run_v3.py --model glm-5.3-flash --repeats 3 --workers 8
python bench/pool_repeats.py

# 夜间跑完后的修补：丢掉失败或截断的行，再用更大的 token 预算重问
python bench/repair_v3.py --model glm-5.3-flash --max-tokens 8192
```

`--image-root` 可以换一个图片目录（默认 `bench/data/images`），`--items` / `--conflicts` 同理。单次运行的结果目录为 `bench/results/_v2/<模型>/`，三次重复的基线在 `bench/results/_v3/r<N>/<模型>/`：`report_eval.py` 只扫描一层子目录里的 `items.jsonl` 与 `conflicts.jsonl`，所以逐次汇总用 `--results-dir bench/results/_v3/r1`，跨重复汇总用 `pool_repeats.py`。使用 `--resume` 时只接续同一份题库、同一输入条件下、同一个模型的输出；旧版结果位于 `bench/results/`，两版不能混算。用 `python bench/report_eval.py` 汇总本版的批量运行。复现历史汇总使用 `python bench/report_eval.py --version v1`。推理型后端请把 `--max-tokens` 提到 `2048` 以上：默认 `256` 会被思考段吃光，`photo` 的回答被截断后按 0 分计，$\Delta\mathrm{acc}$ 会凭空变成负值。

`--workers` 把"一次一个请求"改成并发，单位是（题目, 变体）而不是题目：同一道题的三个变体互不依赖，按题并发时慢的那个会把同题另外两个一起拖住。并发会撞上平台按模型部署的配额（`429 No deployments available`），失败的行照常记为 `excluded`，由 `--resume` 或 `repair_v3.py` 补齐，不会被算成答错。`--timeout` 限制单次等待，避免一个挂起的请求占住并发槽一刻钟。

网关还有一个与题目无关的坑：同一个模型名在多副本间轮询，其中部分副本只接受一张图，同一道多图题（本版 29 道）会随机返回 400 `At most 1 image(s) may be provided in one prompt`。`evaluate.py` 把这条 400 当作路由抽签，最多立刻重抽 8 次而不占用普通重试预算；它不是输入问题，重发即可。

---

## 修订前的 v3 基线（2026-12-06，仅适用于原题库）

修订前的冻结题库（100 题 / 261 条可计分冲突题 / 181 张图）上，三个 CFFF 平台模型各跑三次重复；每次重复都重跑 `photo` / `text_b` / `text_a` 三个变体，冲突任务只在第一次重复里跑 `photo` 与遮图两种条件。解码为贪心（`temperature=0`），重复测的是同一配置的可复现程度。逐题结果与跨重复汇总见 [`results/_v3/summary.md`](results/_v3/summary.md)，第一次重复的混淆矩阵与分层明细见 [`results/_v3/r1/summary.md`](results/_v3/r1/summary.md)。

| 模型 | `photo` | `text_b` | `text_a` | $\Delta\mathrm{acc}$ | 95% CI | 冲突（图 / 遮图） |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| `glm-5.3-flash` | 0.792 | 0.580 | 0.893 | **+0.212** | [+0.122, +0.302] | 0.674 / 0.337 |
| `qwen3.8-27b` | 0.762 | 0.640 | 0.917 | **+0.122** | [+0.042, +0.208] | 0.613 / 0.322 |
| `deepseek-v4-flash` | 0.520 | 0.507 | 0.865 | **+0.013** | [+0.000, +0.033] | 0.333 / 0.333 |

- 三次重复之间 $\Delta$ 的极差：glm 0.045、qwen 0.080、deepseek 0.030。区间按"逐题先取三次均值、再对题目做 bootstrap"计算，与单次运行的区间不是同一个东西。
- 逐题翻转率（同一题同变体在三次之间分数不同）：deepseek 2.3%、qwen 11.0%、glm 13.3%。这就是当前"贪心解码 + 网关多副本"下的噪声地板；以后任何小于这个量级的差异都不必解释，也不必据此改题。
- 冲突任务的遮图对照都落在随机水平附近（0.322–0.337，三类均衡时随机为 0.333），说明该任务没有可依赖的文本捷径；有图时 glm 0.674、qwen 0.613 明显高于随机，deepseek 停在 0.333 且从不判"反驳"。
- `text_a`（原始病例文本，保留影像结论）在三个模型上都是最高分（0.865–0.917），与"去诊断化题干 + 图"之间的差距正是 `photo` 变体要衡量的那部分信息损失。
- 约 4300 次调用里没有一条因超时或限流被排除；glm 有 4 条在多图题上被 token 上限（16384）截断（`truncated=true`），按协议计 0 分，已如实留在结果里。

复现与续跑：`python bench/run_v3.py --model <模型> --repeats 3 --workers 4 --retries 6`；汇总 `python bench/pool_repeats.py`；夜间被限流或截断的行用 `python bench/repair_v3.py --model <模型> --max-tokens 8192` 补，它只丢掉坏行再按 `--resume` 重问缺的那些键。

---

## 数据维护

`data/` 是就地维护的：人工裁图、换图、删题都直接改文件，改完把清单重算一次。

```bash
python bench/freeze_data.py --dry-run   # 预览计数
python bench/freeze_data.py             # 重算 MANIFEST.json（哈希 + 计数）
# 历史清单仍需引用撤下的原图，本分支请勿直接执行 --prune
python bench/freeze_data.py --verify    # 校验：clone 下来的数据是否和清单一致
python bench/check_conflict_pairs.py     # 校验跨病例配对、标签均衡和来源
python bench/audit_items.py             # 逐题筛查：文本泄漏 / 看图全错的候选
```

- `--verify` 只需要 `data/`，不需要 key；建议在服务器上每次开跑前先跑一次。
- 有题目引用的图不在 `data/images/` 时，重算清单会**直接报错退出、不写 `MANIFEST.json`**，否则清单会悄悄少一张图却照样校验通过。
- 改了数据就要把 `MANIFEST.json` 一起提交，否则别人 clone 下来校验不过。
- **`cases.jsonl` 不会自动重导**：增删题目时手工同步它；漏了的话 `freeze_data.py` 会提示有多少题缺原文，`text_a` 也会在开跑前报错。
- `results/` 下只入库最终逐题结果与 `summary.md`；`server.log`、`_smoke/` 等本地产物不入库，`MANIFEST.json` 的 `generated_at` 每次重算都会变，属于正常现象。

---

## 已知限制

- 部分病理拼图和单层影像仅支持判断部位或形态，相关题目已收窄评分范围。详见[参考修订说明](REVIEW_CHANGES.md)。
- 新题偏向有清楚结构性证据的影像，骨科题较多；题库分布不代表临床患病率。一些题即使只看文本也可能答对，图像增益须用新版 `photo` / `text_b` 重新测量。
- 源站个别病例没有独立现病史，`text_a` 使用已有字段。旧版的模型结果和置信区间只适用于旧题库；本次 100 题修订仍待实测和独立人工复标。

## 构建过程（历史）

出题管线已经完成使命，脚本从仓库移除（筛选、去诊断化改写、逐诊断审计、干扰项精排、图文冲突配对、原图重下、图片分诊、图注裁剪一共 8 个脚本 + `.env` 模板）。最后包含它们的提交是 `e52a8b6`，需要重跑或改题时从那里取：

```bash
git show e52a8b6:bench/build_items.py > /tmp/build_items.py
```

一句话版本：从 2395 例带图病例里筛出 700 个候选，出 100 题 / 299 条冲突题，人工清理图片后删去 15 个病例的全部图片，定稿为 **85 题 / 254 条 / 155 张图**；文本审查后又删掉 `iiyi-0088`、补齐 `0106` 缺的一条冲突题，形成上一版的 **84 题 / 252 条 / 154 张**（见 `TEXT_AUDIT.md`）。详细的检查项、盲测结果和取舍理由见 [`REVIEW.md`](REVIEW.md)，评测口径与结果见 [`RESULTS.md`](RESULTS.md)。
