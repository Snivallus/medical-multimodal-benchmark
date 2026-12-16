# 中文真实病例图文诊断 benchmark(v5)

本项目基于爱爱医(iiyi.com)真实病例, 构建中文医学图文诊断评测集, 并对 CFFF
平台模型和本地 GPU 小型 VLM 进行评测. 当前冻结版本为 v5.

## 仓库结构

```text
.
├── src/
│   ├── common/                 # 根 .env 读取、CFFF 配置与 HTTP 客户端
│   ├── crawl/                  # 爱爱医爬取与数据构建流程(过滤/改写使用 CFFF)
│   ├── cfff_eval/              # benchmark 校验、CFFF 评测、修补与汇总
│   └── local_vlm_eval/         # 本地 GPU 小型 VLM 的 vLLM 批跑与评测
├── data/
│   ├── crawl/                  # 100 例爬取/处理结果 + 全部 186 张原图
│   ├── benchmark/              # v5: 100 题、300 条冲突候选、174 张图、MANIFEST
│   └── eval_results/
│       ├── cfff/               # v5 CFFF 三轮结果(待补)
│       └── local_vlm/          # v5 本地 GPU 结果(待补)
├── reports/                    # 最终报告占位
├── presentation/
│   ├── midterm/                # 已完成的课堂展示
│   └── final/                  # 期末展示占位
└── docs/
    ├── lectures/               # 课程讲义
    └── project/                # 课程要求、报告规范与选题说明
```

## 数据

- $100$ 道诊断题: $92$ 道单正确、$8$ 道双正确, 全部使用 A–E 五选项; 其中
  $7$ 道保留 `pilot_quality_limited` 标记.
- $300$ 条图文冲突候选: $285$ 条可计分, $15$ 条隔离.
- $100$ 个来源病例的爬取记录及全部 $186$ 张原图单独保存在 `data/crawl/`.
- 详见 [`data/benchmark/README.md`](data/benchmark/README.md)、
  [`data/crawl/README.md`](data/crawl/README.md) 和
  [`data/benchmark/format.md`](data/benchmark/format.md).

## 配置

在仓库根目录创建 `.env`(不入库), 字段示例见 [`.env.example`](.env.example):

```dotenv
CFFF_BASE_URL=...
CFFF_API_KEY=...
CFFF_MODEL=deepseek-v4-flash
```

评测和爬取代码优先读取 `CFFF_*`; 未配置 CFFF 时, 兼容 `LLM_*` 指向本地
OpenAI 兼容端点. 过滤和改写默认使用 `deepseek-v4-flash`, 可用 `--model` 覆盖.

## 常用命令

```bash
# 数据与冲突题校验
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py

# 回归测试
python -m unittest discover -s src/cfff_eval -p "test*.py"

# CFFF 三轮评测
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 3 --workers 6 \
    --max-tokens 16384

# 跨重复汇总
python src/cfff_eval/pool_repeats.py --root data/eval_results/cfff

# 本地 GPU 小型 VLM(在装有 requirements 的 vLLM 环境中运行)
python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b \
    --gpus 0,1,2,3 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --repeats 3 --max-tokens 16384
# GLM-4.1V 需要单独使用图像上限
python src/local_vlm_eval/run_vlm_eval.py \
    --models glm-4.1v-9b-thinking --gpus 4,6 \
    --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --repeats 3 --max-tokens 16384 --max-image-pixels 2500000

# 本地结果汇总
python src/cfff_eval/pool_repeats.py --root data/eval_results/local_vlm
```

更多说明见 [`src/cfff_eval/README.md`](src/cfff_eval/README.md)、
[`src/crawl/README.md`](src/crawl/README.md)、
[`data/eval_results/cfff/README.md`](data/eval_results/cfff/README.md) 和
[`data/eval_results/local_vlm/README.md`](data/eval_results/local_vlm/README.md).

## 当前状态与限制

- v5 数据与代码已经冻结, CFFF 和本地 GPU 的三轮评测尚未完成, 目前没有可引用的
  v5 分数.
- v4 的一轮结果已从当前树移除, 可由 Git tag `benchmark-v4` 取回. v4 结果不能与
  v5 混合计算或直接比较.
- 尚无独立临床专家复核; v5 的质量与冲突修复由 `assistant_visual_screen` 审核,
  `expert_adjudicated` 为 `false`.
- $7$ 道图像质量受限题保留在 $100$ 道诊断题中, 另有 $5$ 组、$15$ 条冲突记录
  隔离.
- 本地 GPU 三个模型与 CFFF 平台三个模型不同, 不能混合计算或直接横向比较. 本地
  GLM 按约 $3800$ 视觉 token 的已知限制使用 `--max-image-pixels 2500000`,
  Qwen 与 InternVL 使用原生图像.
