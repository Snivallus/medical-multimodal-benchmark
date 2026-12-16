# $100$ 例爱爱医爬取结果

本目录保存最终 benchmark 所用 $100$ 个病例的爬取/处理结果.

## 内容

- `cases.jsonl`: $100$ 条病例记录, 按 `case_idx` 升序. 字段沿用上游
  `iiyi_dataset/results/case_with_images.json`, 包括 `case_idx`、`url`、`images`、
  `标题`、`关键词`、`基本信息`、主诉、病史、查体、辅助检查、诊断依据、诊断结果、
  治疗方案和治疗经过等.
- `images/case_XXXX/`: 这 $100$ 例对应的全部原始图片, 共 $186$ 张、约 $28.7$ MB.
  其中一些图片未被最终 benchmark 引用; 本目录保留完整的 $100$ 例爬取结果,
  benchmark 的冻结题图另存于 [`../benchmark/images/`](../benchmark/images/).
- `url_check.csv`: $100$ 个来源 URL 的 HTTP 状态与检查日期(见下).

## 来源与处理

- 从 `iiyi_dataset/results/case_with_images.json` 按 `benchmark/cases.jsonl` 的
  `case_idx` 抽取, 不重新爬取.
- 上游没有保存网页 HTML; 这里保留的是已经整理/改写后的病例记录.
- 图片来自上游 `iiyi_dataset/results/images/`, 按病例目录整体复制.
- 2026-12-16 对 $100$ 个来源 URL 做了在线核验. 首次并发请求触发站点限流,
  出现 $47$ 个 HTTP `503`; 降频重试后 $100$ 个 URL 均返回 HTTP `200`.
  逐项记录见 [`url_check.csv`](url_check.csv).

## 与 benchmark 的关系

- $100$ 个 `case_idx` 与 `data/benchmark/cases.jsonl` 一一对应.
- `data/benchmark/` 是冻结题面和评测文件, 使用 $174$ 张被题目引用的图片;
  本目录是上游爬取/处理结果的完整 $100$ 例副本.
