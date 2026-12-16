# 中文真实病例图文诊断 benchmark（v4）

本项目基于爱爱医（iiyi.com）真实病例，构建中文医学图文诊断评测集，并对
CFFF 平台模型和本地 GPU 小型 VLM 进行评测。当前冻结版本为 v4。

## 仓库结构

```text
.
├── src/
│   ├── common/                 # 根 .env 读取、CFFF 配置与 HTTP 客户端
│   ├── crawl/                  # 爱爱医爬取与数据构建流程（过滤/改写使用 CFFF）
│   ├── cfff_eval/              # benchmark 校验、CFFF 评测、修补与汇总
│   └── local_vlm_eval/         # 本地 GPU 小型 VLM 的 vLLM 批跑与评测
├── data/
│   ├── crawl/                  # 100 例爬取/处理结果 + 全部 186 张原图
│   ├── benchmark/              # v4：100 题、300 条冲突候选、172 张图、MANIFEST
│   └── eval_results/
│       ├── cfff/r1/            # CFFF 1 次重复逐题结果
│       └── local_vlm/          # 本地 GPU 小型 VLM 结果与汇总
├── reports/                    # 最终报告占位
├── presentation/
│   ├── midterm/                # 已完成的课堂展示
│   └── final/                  # 期末展示占位
└── docs/
    ├── lectures/               # 课程讲义
    └── project/                # 课程要求、报告规范与选题说明
```

## 数据

- 100 道诊断题：92 道单正确、8 道双正确，全部 A–E 五选项；172 张被引用题图。
- 300 条图文冲突候选：默认评分 273 条，9 组整组隔离。
- 100 个来源病例的爬取记录及全部 186 张原图单独保存在 `data/crawl/`。
- 详见 [`data/benchmark/README.md`](data/benchmark/README.md)、
  [`data/crawl/README.md`](data/crawl/README.md) 和
  [`data/benchmark/FORMAT.md`](data/benchmark/FORMAT.md)。

## 配置

在仓库根目录创建 `.env`（不入库），字段示例见 [`.env.example`](.env.example)：

```dotenv
CFFF_BASE_URL=...
CFFF_API_KEY=...
CFFF_MODEL=deepseek-v4-flash
```

评测和爬取代码优先读取 `CFFF_*`；未配置 CFFF 时，兼容 `LLM_*` 指向本地
OpenAI 兼容端点。过滤和改写默认使用 `deepseek-v4-flash`，可用 `--model` 覆盖。

## 常用命令

```bash
# 数据与冲突题校验
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py

# 回归测试
python -m unittest discover -s src/cfff_eval -p "test*.py"

# 用 CFFF 跑一次重复评测（按需追加 --results-dir）
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 1 --workers 6 \
    --max-tokens 16384

# 跨重复汇总
python src/cfff_eval/pool_repeats.py --root data/eval_results/cfff
```

更多说明见 [`src/cfff_eval/README.md`](src/cfff_eval/README.md)、
[`src/crawl/README.md`](src/crawl/README.md) 和
[`data/eval_results/cfff/README.md`](data/eval_results/cfff/README.md)。

## 当前状态与限制

- v4 CFFF 结果只有 **1 次重复**，不能与已移出当前树的旧 3 次重复基线直接比较。
- 尚无独立临床专家复核；v4 干扰项审核是模型审核，不是完整临床审计。
- 9 道图像质量受限题保留在描述性统计中，另有 9 组冲突题隔离。
- 本地 GPU 小型 VLM 结果尚未运行；`data/eval_results/local_vlm/` 为占位。
  对应脚本 [`src/local_vlm_eval/run_vlm_eval.py`](src/local_vlm_eval/run_vlm_eval.py)
  原样保留，路径尚未迁移，需在有 GPU 的机器上修改后再运行。
