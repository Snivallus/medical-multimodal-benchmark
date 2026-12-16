# 爱爱医病例爬虫

本目录保存从 [iiyi.com](https://bingli.iiyi.com/) 抓取医学病例的源码. 所有请求都用
普通 HTTP 库完成, 不需要浏览器或 WebDriver.

## 目录结构

```text
spider/
├── README.md            # 本文件
├── .gitignore
├── crawl_case_list.py   # 从列表页收集病例标题和 URL
├── merge_cases.py       # 合并三份列表
└── crawl_cases.py       # 抓取病例正文并下载图片
```

`merged_cases.json` 等生成文件都被 `.gitignore` 忽略. 仓库只交付
`data/crawl/` 下的 $100$ 条最终记录, 不保存完整候选列表.

## 两种页面模板

站点通过两种模板发布同一病例:

- 桌面版: `https://bingli.iiyi.com/show/{case_id}-1.html`, 使用 `.case_details`,
  `.case_summary`, `.case_study` 等选择器;
- 移动版: `https://m.iiyi.com/bl/d-{case_id}.html`, 使用 `.article-details`,
  `.abstract`, `.case-container` 等旧选择器.

桌面版通常提供最完整的图库: `.case_focus_map` 还会补充正文内嵌图. 因此优先使用
桌面版, 移动版作为回退. `crawl_cases.py --site auto` 会跟随输入 URL 的模板,
当前模板解析失败时自动切换到另一模板.

## 抓取流程

### 第一步: 收集病例列表

运行 `crawl_case_list.py`, 从三个入口收集标题和 URL:

- 推荐案例: `https://bingli.iiyi.com/` → `recommended_cases.json`;
- 精选案例: `https://bingli.iiyi.com/cull/` → `selected_cases.json`;
- 最新案例: `https://bingli.iiyi.com/news/` → `newest_cases.json`.

索引页把 `p=<page>` 提交到当前 URL, 返回下一批病例的 JSON. 脚本直接使用该接口.
只有推荐案例入口支持分页, 另外两个入口各收集第一页. 每份列表只保存标题和 URL.

### 第二步: 合并列表

运行 `merge_cases.py`, 把三份列表合并为 `merged_cases.json`, 并按 URL 去重.

### 第三步: 抓取正文和图片

运行 `crawl_cases.py`, 输入 `merged_cases.json`, 输出成功病例、失败病例和原始图片:

```text
spider/
├── succeeded_cases.json    # 成功抓取的病例
├── failed_cases.json       # 抓取失败的病例
├── raw_images/             # 网站图片
│   ├── case_0000/
│   │   ├── img_00.jpg
│   │   ├── img_01.jpg
│   │   └── ...
│   ├── case_0001/
│   │   └── ...
│   └── ...
└── ...
```

完整抓取需要数小时, 主要耗时来自主动降频, 以避免被站点封禁. 常用选项:

```bash
python crawl_cases.py --limit 20          # 前 20 个病例的冒烟测试
python crawl_cases.py --site mobile       # 强制使用移动版模板
python crawl_cases.py --link-field alternate_url  # 改抓移动版 URL
python crawl_cases.py --no-resume         # 忽略检查点, 从头开始
```

爬取可以随时中断. 每个完成的病例会追加到 `temp.jsonl` 检查点; 终止后最多只丢失
正在处理的病例. `succeeded_cases.json` 写完后会删除检查点, 下次运行从该输出继续,
重复执行同一命令只会补齐缺项. 使用 `--no-resume` 可重新抓取全部.

## 注意事项

- 图库会重复提供同一图片的大图和缩略图; `_w150`、`_w300`、`_w600` 缩略图会折叠到
  原图, 并优先下载原图.
- 顶栏、头像、二维码和横幅等站点装饰会被过滤, 只保留 `.../bingli/...` 下的病例
  图片.
- 小于 `$5$ KB` 的图片按图标丢弃; 病例目录没有可用图片时会被删除, 因此
  "有图片"等价于"有文件".
- `case_rewrite.py` 和 `case_filter.py` 读取这里的 `标题`、`关键词`、`简要描述`、
  `摘要`、`内容`、`images` 字段, 字段结构保持不变.
- 短时间内大量请求会触发图片验证页. 爬虫会暂停后重试, 并切换到另一模板; 遇到
  验证页后还会冷却 $30$ 至 $60$ 秒. 持续被拦截的病例写入 `failed_cases.json`,
  下次运行会重试.
- 少数病例在桌面版需要登录, 但移动版可读, 这也是保留回退模板的原因.
