# `crawler`：按来源索引重抓原始证据

这是独立的原始网页与图片重抓器，不导入 `benchmark`，不筛选、改写或生成题目，也不运行 OCR 或医学判断。默认只使用标准库 `requests` 和 BeautifulSoup；它在不读写额外状态的情况下只连接索引给出的地址。

## 命令

```sh
python -m crawler fetch \
  --index data/benchmark/sources/index.jsonl \
  --output .tmp/raw-evidence \
  --timeout-s 20 --retries 3 --min-interval-s 1
```

`--index` 必须指向来源索引；真实索引每行含正整数 `case_idx`、必填 `retrieved_url` 和 `source_url`，以及可选的 `html_sha256`。`--output` 必须由调用者显式指定，不能是索引所在目录或该数据包的父目录，也不能位于其中，避免覆盖 `data/benchmark`。程序不会在未显式给出输出目录时写任何路径。

`--refresh` 会重新访问已完成案例；不带它时，成功案例会从已有 manifest 中跳过，技术失败或图片不完整的案例会重试。`--retries` 是每个 URL 的最大尝试数，`--min-interval-s` 是同一主机请求开始之间的最小间隔；实际网络请求使用 TLS 校验并带固定 User-Agent。程序逐跳处理重定向并限制跳数，每一跳都经过同一主机限速和同一目的地检查；默认会话不使用环境代理，避免绕过检查。运行中断后以同一输出目录重启即可继续。抓取真实站点前请自行确认其条款、robots 要求和合理请求频率。

## 输出

```text
<output>/
  manifest.json
  pages/<html_sha256>.html
  images/<image_sha256>.bin
```

每个案例的 `page` 记录实际请求的规范 URL、最终 URL、字段来源、是否回退、响应内容类型、本地内容寻址路径、原始字节数、`html_sha256` 和 `recorded_html_sha256`。优先请求 `retrieved_url`；请求失败或异常响应才按顺序回退 `source_url`。页面原始字节写入 `pages/<sha>.html`，绝不改写；如果新页面哈希与原索引不同，`changed=true`，新旧内容寻址文件都保留。

`images` 记录从 `<img>`、`<picture>` 内 `<source>` 的常见懒加载属性、`srcset` 和 `og:image` 提取出的绝对 URL 及对应的原始字节；遵循页面第一个合法 `<base href>`，不把 `<video>/<audio>` 内的资源当图片。相同字节只存一份；不裁剪、不转码、不给图片重命名标签；下载失败记入 `image_errors`，案例状态为 `partial`，后续续跑会重试整案。页面全部候选失败时状态为 `failed`，保留脱敏的错误类型/HTTP 状态记录；完成后状态为 `ok`。成功案例的 `manifest.json` 绑定输入索引的 SHA-256，输入索引改变时会拒绝混写旧输出。

重抓前逐跳检查目标：拒绝非 `http(s)`、非全局可路由 IP（回环、私网、链路本地、组播、保留地址）、解析到这些地址的主机名和带 userinfo 的 URL。拒绝的候选只记录脱敏错误类型，不写入原 URL 或凭据，不阻断其他案例；永久无效的候选记在 `image_errors` 中并带 `permanent=true`，不会使案例一直处于待重试状态。DNS 解析到地址后请求库仍可能重新解析，本工具不是面向恶意 DNS 重绑定的网络沙箱；请只在可信网络运行，并按需进一步隔离出站访问。

`build_plan(index)` 只读返回每个 `case_idx` 的候选 URL 顺序，可用本地真实索引检查 256 条解析和回退计划而无需联网。Python 公开入口为 `load_index`、`build_plan`、`crawl`、`CrawlerError`。

测试只使用注入的本地假会话和临时目录，不向真实站点发请求；也验证输出路径与索引/数据包重叠会被拒绝。
