# 本地 GPU VLM 评测（待修改）

`run_vlm_eval.py` 是从原 `bench/` 原样移入的本地 vLLM 批跑脚本，**内容尚未修改**。

它把仓库路径硬编码为旧结构（`bench/`、`bench/data`、`bench/results/_v2`），
在当前目录结构下不能直接运行。下一步在 GPU 机器上需要：

- 将评测数据指向 `data/benchmark/`；
- 将评测结果指向 `data/eval_results/local_vlm/`；
- 按新的 `src/cfff_eval/evaluate.py` 路径调用评测；
- 运行后补充 `data/eval_results/local_vlm/` 的结果与 README。

本目录只作为源码占位，当前不要把它当作可复现的本地 VLM 基线。
