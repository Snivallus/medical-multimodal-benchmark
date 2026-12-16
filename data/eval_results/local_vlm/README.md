# 本地 GPU VLM 评测结果（占位）

本目录预留给在另一台有 GPU 的机器上运行本地 vLLM 小型 VLM 后的结果。

建议沿用 CFFF 结果的结构：

```text
r1/<model>/items.jsonl
r1/<model>/conflicts.jsonl
r1/<model>/conflicts_text_only.jsonl
summary.md
```

评测代码见 [`src/local_vlm_eval/`](../../../src/local_vlm_eval/)，该脚本目前原样保留，
路径尚未迁移，需要在 GPU 机器上完成修改后再运行。
