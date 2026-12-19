# 中文真实病例医学多模态 benchmark v6

第一套是冻结的交接基线：256 个不同源病例、131 道诊断与 125 道征象题、261 张图片。第二套在负责人决定的补全后为 543 条：支持 298、反驳 219、信息不足 26；207 个对照组及 45 条独立记录。交接时的 74 条原样接受；新增 469 条只由构题者本人做了一轮非盲自查，没有新增独立盲审。详见[第二套补全审计](handoff/v6/audits/second_set_completion.md)。

唯一题库为 [data/benchmark](data/benchmark/README.md)，来源节选在 [data/crawl](data/crawl/README.md)，详细去标识化证据见 [协作审计索引](handoff/v6/audits/README.md)。原始患者材料不入库。历史 v5 数据可从提交 `12ebbdc` 取回；先前文档中的 `benchmark-v5` 标签实际不存在，本次未补建。第一套的正式 CFFF 评测由负责人单独授权并写入忽略区的运行清单，不作为选材依据。

核验命令在仓库根目录执行：

```sh
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py
python -m unittest discover -s src/cfff_eval -p "test*.py"
python -m compileall -q src
```

第一套采用 clinical_only、clinical_image，诊断题另有 clinical_findings。第二套采用支持/反驳/信息不足，所有保留记录计分，不固定组大小、标签数量或第一套覆盖率。指标、默认 3 轮和 10,000 次 Bootstrap、技术异常及续评契约见 [格式说明](data/benchmark/format.md)。代码测试仍为模拟测试；正式 CFFF 评测由负责人另行授权，按第一套冻结快照记录，不代替人工或临床复核。

新评测入口为 `python -m src.cfff_eval.v6_eval --help`，旧 `evaluate.py`、`run_eval.py` 转到该入口；汇总入口为 `python -m src.cfff_eval.v6_report --help`，旧 `report_eval.py`、`pool_repeats.py` 转到该入口。要求明确指定数据目录、验收清单哈希及运行身份，不读取 dotenv。详细用法见 [评测说明](src/cfff_eval/README.md)。

负责人授权的第一套 CFFF 评测当前状态、已完成的 DeepSeek 与 GLM 三轮结果及 Qwen 停点见[评测报告](reports/v6_cfff_first_set_eval.md)。

全部审核由 Agent 执行，无独立临床专家签字，`expert_adjudicated=false`。时间约束导致 1709 例未审查且不使用，269 例优先储备尚未通过素材资格；不能将其算作医学排除或合格率依据。第二套已覆盖 255/256 个第一套来源，但新增记录的复核仅为构题者单轮非盲自查；类不均衡、来源复用和采集风格相关限制均在数据说明披露。工作分支为 `v6/set2-completion`；未经用户决定不推送、合并或创建发布标签。
