# 中文真实病例医学多模态 benchmark v6

第一套已通过 G1：256 个不同源病例、131 道诊断与 125 道征象题、261 张图片。第二套已有 74 条逐条独立盲审记录，组成 34 个对照组及 1 条独立记录。[G2 自主验收](handoff/v6/audits/g2.md)已完成，[独立最终全面复核与本地交付记录](handoff/v6/audits/final.md)见审计材料，尚未运行模型评测，没有 v6 分数。

唯一题库为 [data/benchmark](data/benchmark/README.md)，来源节选在 [data/crawl](data/crawl/README.md)，详细去标识化证据见 [协作审计索引](handoff/v6/audits/README.md)。原始患者材料不入库。历史 v5 数据及代码由本地标签 `benchmark-v5` 取回。

核验命令在仓库根目录执行：

```sh
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py
python -m unittest discover -s src/cfff_eval -p "test*.py"
python -m compileall -q src
```

第一套采用 clinical_only、clinical_image，诊断题另有 clinical_findings。第二套采用支持/反驳/信息不足，所有保留记录计分，不固定组大小、标签数量或第一套覆盖率。指标、默认 3 轮和 10,000 次 Bootstrap、技术异常及续评契约见 [格式说明](data/benchmark/format.md)。当前仅做模拟测试，不运行正式模型或本地 GPU 评测。

新评测入口为 `python -m src.cfff_eval.v6_eval --help`，旧 `evaluate.py`、`run_eval.py` 转到该入口；汇总入口为 `python -m src.cfff_eval.v6_report --help`，旧 `report_eval.py`、`pool_repeats.py` 转到该入口。要求明确指定数据目录、验收清单哈希及运行身份，不读取 dotenv。详细用法见 [评测说明](src/cfff_eval/README.md)。

全部审核由 Agent 执行，无独立临床专家签字，`expert_adjudicated=false`。时间约束导致 1709 例未审查且不使用，269 例优先储备尚未通过素材资格；不能将其算作医学排除或合格率依据。第二套覆盖、类不均衡、采集风格相关与第一套第二遍覆盖限制均在数据说明披露。未经用户决定不推送、合并或发布标签。
