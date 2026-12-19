# 中文真实病例医学多模态基准

本仓库提供一份冻结的中文医学多模态评测数据包，以及配套的校验、评测、离线汇总与来源重抓代码. 数据包含两套题: 第一套为诊断与征象选择题，第二套为医学主张的证据判定题.

## 目录

```text
.
├── benchmark/              # 冻结数据包
│   ├── first_set/         # 第一套选择题
│   ├── second_set/        # 第二套主张判定题
│   ├── images/            # 两套使用的 PNG 图片
│   ├── sources/           # 来源索引与审核节选
│   ├── audits/            # 逐条审核证据
│   ├── README.md          # 数据构成、指标与重复缺失处理
│   └── MANIFEST.json      # 文件字节 SHA-256 清单
├── src/
│   ├── benchmark/         # 校验、评测、传输与离线报告
│   │   ├── data/
│   │   ├── evaluation/
│   │   └── reporting/
│   └── crawler/           # 按来源索引重抓原始证据
├── tests/
│   ├── benchmark/         # 数据、执行与报告测试
│   └── crawler/           # 抓取器测试
├── .env.example
├── pyproject.toml
└── README.md
```

## 指引文档

| 文档 | 内容 |
| --- | --- |
| [数据说明](benchmark/README.md) | 数据构成、评分指标、重复与缺失的处理 |
| [来源说明](benchmark/sources/README.md) | 来源索引、抓取证据与已审核去标识化节选 |
| [审核索引](benchmark/audits/README.md) | 两套题的逐条审核证据、覆盖范围、审阅者与归档说明 |
| [源码说明](src/benchmark/README.md) | 环境与测试、数据加载与校验、评测执行及离线报告 |
| [爬虫说明](src/crawler/README.md) | 原始网页与图片的重抓规则、安全边界和输出结构 |
