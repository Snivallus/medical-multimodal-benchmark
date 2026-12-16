# v6 来源盘点与环境验证

用户提供的 [iiyi_dataset](https://github.com/Snivallus/iiyi_dataset/tree/7b52c56ea751ebd69074dfb9355e285d71f4c4c4) 下载日期为 2026-12-16（按用户说明及本地 ZIP 时间记录）。本地核验日期为 2026-12-16。ZIP 注释记录上游提交 `7b52c56ea751ebd69074dfb9355e285d71f4c4c4`。

| 检查项 | 结果 |
| --- | --- |
| ZIP | 825076189 字节，SHA-256 为 `c340bba8a94e4f41f5a1a3b3509de03dbf458448ea4db49055a96488f114bdf1` |
| 归档文件 | 4354 个文件，解压共 840911686 字节，逐个与 ZIP 字节比对一致 |
| 本地 files.jsonl | SHA-256 为 `9b079e03563b3b5bcfbee2628ec1f9ab96998860cb56d837054e25f902f343e3` |
| 图片 | 4334 张，829260979 字节，全部可解码且均为单帧 |
| 实际格式 | JPEG 2224 张，PNG 2106 张，GIF 4 张。不可仅按 .jpg 扩展名判型 |
| 内容哈希 | 4224 种 SHA-256。32 种跨病例复用，涉及 106 例，保留待复核 |
| 来源 | 2395 个规范化病例键，已按 URL 对齐 v5 全部 100 例 |
| 固定排除 | 7 例、17 张图，按 v5 状态直接排除，未对这 7 例重做医学阅图 |
| 初始待审 | 2388 例、4317 张图。此数尚未扣除可能的跨 URL 同源病例 |

## 复现方式

从仓库根目录运行。ZIP 位于 `.tmp/iiyi_dataset-main.zip`，解压后的仓库根位于 `.tmp/iiyi_dataset-main/iiyi_dataset/`。使用 Python 3.14、Pillow 13.0.0、requests 2.34.2、beautifulsoup4 4.15.0。Windows OCR 需安装简体中文识别语言。原始文件、逐例映射和原始识别文本留在忽略目录内。

```powershell
.tmp/v6_build/venv/Scripts/python.exe -X utf8 src/crawl/v6_inventory.py
.tmp/v6_build/venv/Scripts/python.exe -m unittest -v src.crawl.test_v6_intake
powershell.exe -NoProfile -File src/crawl/v6_ocr.ps1 .tmp/iiyi_dataset-main/iiyi_dataset/results/images/case_1886/img_01.jpg
.tmp/v6_build/venv/Scripts/python.exe -X utf8 src/crawl/spider/v6_text.py 1886
```

以上命令均已运行成功。盘点结果写入 `.tmp/v6_build/intake/`，包含逐文件校验、初始来源台账、共享哈希索引及汇总。台账只表示开工时状态，后续审核记录单独保存。OCR 识别 17 行，需对照原图逐项核实。爱爱医移动站与桌面站的 robots.txt 本次均返回 HTTP 404。样例抓取一次命中桌面站，第二次使用本地缓存。5 项离线测试通过，覆盖 URL 规范化、限流、超时、验证页暂停、模板回退和缓存校验。
