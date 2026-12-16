# 爱爱医数据构建代码

本目录保留从爱爱医(iiyi.com)抓取病例、筛选、改写和统计的源码. 原先的 Baichuan2
过滤和 DeepSeek V3 改写已过时, 当前统一通过 CFFF 的 OpenAI 兼容接口调用,
默认模型为 `deepseek-v4-flash`.

## 目录

```text
src/crawl/
├── spider/
│   ├── crawl_case_list.py   # 抓取三个病例列表
│   ├── merge_cases.py       # 合并列表
│   ├── crawl_cases.py       # 抓取病例正文和图片
│   ├── README.md            # 爬虫说明
│   └── test/                # 爬虫小样例
├── case_filter.py           # CFFF 过滤 + 去重 + 图片复制
├── case_rewrite.py          # CFFF 结构化改写
├── case_final.py            # 有无图片分流、丢弃无诊断病例
├── case_statistics.py       # 字段统计
├── data_audit.py            # 数据体检(图片格式/重复/诊断健康度)
├── utils.py                 # 日志、增量写 JSON、复制图片
├── requirements.txt
└── README.md
```

## 配置

在仓库根 `.env` 配置, 示例见 [`../../.env.example`](../../.env.example):

```dotenv
CFFF_BASE_URL=...
CFFF_API_KEY=...
CFFF_MODEL=deepseek-v4-flash
```

`case_filter.py` 和 `case_rewrite.py` 都支持 `--model` 覆盖; 未指定时由
`CFFF_MODEL` 决定, 仍未设置则使用 `deepseek-v4-flash`.

## 流程与命令

上游完整流程如下, 中间文件默认写在 `src/crawl/spider/`, 不会进入当前数据目录:

```bash
# 1. 抓取列表(需要网络; 当前仓库不再保存全量列表)
cd src/crawl/spider
python crawl_case_list.py
python merge_cases.py
python crawl_cases.py
cd ../../..

# 2. CFFF 过滤(输入 spider/succeeded_cases.json)
python src/crawl/case_filter.py

# 3. CFFF 结构化改写(输入 spider/filtered_cases.json)
python src/crawl/case_rewrite.py

# 4. 最终筛选, 输出到 spider/final_results/
python src/crawl/case_final.py
```

过滤/改写都接受 `--input`、`--output`、`--limit` 以及各自的生成参数, 便于只跑少量
样例. 例如:

```bash
python src/crawl/case_rewrite.py \
    --input src/crawl/spider/filtered_cases.json \
    --output .tmp/sample_rewritten.json \
    --limit 3
```

爬虫本身仍只使用 `requests` 和 `beautifulsoup4`; 过滤和改写不再加载本地模型,
也不需要 torch/transformers 或 Baichuan2.

## 当前数据

当前仓库只保留了 $100$ 例最终病例的爬取/处理结果, 在
[`../../data/crawl/`](../../data/crawl/); 此处不保存约 $800$ MB 的上游全量语料和原始
中间文件. 要重新跑完整链路, 需要先按 spider 的 readme 重新抓取. CFFF 过滤和改写已用
$3$ 个病例实际调用验证: 过滤 $3/3$ 保留, 改写 $3/3$ 成功且字段完整.
