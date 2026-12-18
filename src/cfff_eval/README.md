# v6 校验、评测与离线汇总

当前仅有模拟测试，没有正式 v6 模型结果。唯一数据入口为 `data/benchmark/`，G2 已自主验收，独立最终复核与返修记录见 [最终审计](../../handoff/v6/audits/final.md)。旧 v5 入口已迁移，原实现由 `benchmark-v5` 取回。`repair_eval.py` 和按模型得分筛题的 `audit_items.py` 已停用。

```sh
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py
python -m unittest discover -s src/cfff_eval -p "test*.py"
python -m compileall -q src
python -m src.cfff_eval.v6_eval --help
python -m src.cfff_eval.v6_report --help
```

`freeze_data.py` 默认只核验实际字节及完整文件集合；显式 `--rebuild` 重建清单会使先前可信哈希失效，不作医学或隐私验收。`check_conflict_pairs.py` 同时核对动态题量、五选项/1–3 正确、模式、图片、来源、逐条及组级审计、处置台账及 G1 复制证明，不固定配对条数或标签配额。

正式执行须另获可引用的验收清单 SHA-256。v6_eval 需 `--dataset`、`--manifest-sha256`、`--output`、`--experiment-id`、`--base-url`（明确 HTTPS /v1）、`--model`、非秘密 `--endpoint-id`。`--validate-only` 只核验，不读取凭据、连接服务或生成分数。执行时才从指定环境变量取密钥，不读 dotenv。默认 3 轮和 10,000 次 Bootstrap；输入/模型/参数/代码/预处理变化另建身份目录，重试等管理调整留痕。未验证实际服务兼容性。v6_transport 尚未消费 Retry-After，正式启用前核对服务限流要求。

离线重算：`python -m src.cfff_eval.v6_report --dataset <目录> --manifest-sha256 <验收哈希> --run <运行身份目录>`。只分析同一 Run Manifest 内各轮，完整校验数据/请求/评分/结果身份，不导入 v5 JSONL，不合并不同实验。输出各轮、均值、标准差、极差、覆盖/异常、置信区间及复用敏感性。该入口不连接模型，退出 0 为完整、2 为不完整、1 为输入或身份错误。

`v6_runtime`、`v6_execution`、`v6_metrics`、`v6_uncertainty`、`v6_dataset`、`v6_offline` 和 `v6_transport` 的模块文档保留各开发单元当时边界；当前集成状态以本页及 [数据说明](../../data/benchmark/README.md) 为准。模拟 CLI 只用于机制测试，合成成绩不是模型成绩。
