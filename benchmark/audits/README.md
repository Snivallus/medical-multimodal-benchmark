# 审核记录

本目录只保留当前两套题逐条审核所必需的证据，不进入模型输入.  
第二套的保留记录为 AI Agent 独立盲审，不是临床专家复核. 第一套保留历史记录原貌，部分 `blind_reviews` 没有 `reviewer` 字段，不能仅凭该文件确认其审阅者的独立性.

| 文件 | 内容 |
| --- | --- |
| [first_set_reviews.jsonl](first_set_reviews.jsonl) | 第一套 $256$ 题的逐题审核记录 |
| [second_set_pre_review_items.jsonl](second_set_pre_review_items.jsonl) | 第二套保留的 $74$ 条旧记录在审阅时的基线 |
| [second_set_initial_blind_reviews.jsonl](second_set_initial_blind_reviews.jsonl) | 上述 $74$ 条的适用最终盲审记录 |
| [second_set_review_inputs.jsonl](second_set_review_inputs.jsonl) | 其余 $293$ 条记录的 $293$ 份适用盲审输入 |
| [second_set_independent_reviews.jsonl](second_set_independent_reviews.jsonl) | 上述 $293$ 条记录的 $293$ 份独立审阅输出，均为 `clear` |

被取代、未采纳和撤回的过程记录不在本目录; 完整原目录保存在本地归档，Git 历史仍可追溯.
