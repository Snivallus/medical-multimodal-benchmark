# `crawler`：按来源索引重抓原始证据

这是独立的原始网页与图片重抓器，不导入 `benchmark`，不筛选、改写或生成题目，也不运行 OCR 或医学判断。它只依赖 `requests` 和 BeautifulSoup；除显式输出目录外不读写额外状态，会访问索引给出的页面及其重定向、从页面提取的图片地址。

## 命令

```sh
python -m crawler fetch \
  --index data/benchmark/sources/index.jsonl \
  --output .tmp/raw-evidence \
  --timeout-s 20 --retries 3 --min-interval-s 1 \
  --max-page-bytes 67108864 --max-image-bytes 134217728 --max-images-per-page 1000
```

`--index` 必须指向来源索引；真实索引每行含正整数 `case_idx`、必填 `retrieved_url` 和 `source_url`，以及可选的 `html_sha256`。`--output` 必须由调用者显式指定，不能是索引所在目录或该数据包的父目录，也不能位于其中；即使把索引复制到包外，可识别的冻结数据包及其仓库常见位置仍受保护，避免写入 `data/benchmark`。程序不会在未显式给出输出目录时写任何路径。

`--refresh` 会重新访问已完成案例；只有本次尝试完整成功才推进该案例的 manifest，失败或部分成功会保留上一份完整快照，并记录 `last_refresh_status`、`last_refresh_error` 和 `last_refresh_at`。不带它时，成功案例在跳过之前会逐一重算页面和全部图片的字节数、SHA-256 并检查路径；缺失、截断或被替换会报错停止，绝不会仍报 `complete`。技术失败或图片不完整的案例会重试。`--retries` 是每个 URL 的最大尝试数，`--min-interval-s` 是同一主机请求开始之间的最小间隔；实际网络请求使用 TLS 校验并带固定 User-Agent。程序逐跳处理重定向并限制跳数，每一跳都经过同一主机限速和同一目的地检查；默认会话不使用环境代理，避免绕过检查。运行中断后以同一输出目录重启即可继续。抓取真实站点前请自行确认其条款、robots 要求和合理请求频率。

响应以流式读取并设有硬上限：默认页面 64 MiB、单张图片 128 MiB、每页至多 1000 个图片候选（可用对应命令行参数或 `crawl` 关键字调整）。限制针对内容解码后的字节；超限会让页面失败或使案例变为不完整，后续普通续跑不会把被截断的案例当作成功。`--timeout-s` 是连接和单次读的空闲超时，不是整次请求的总墙钟期限。目录仍不应交给不受信任的本地用户预置符号链接或 junction；本工具不是对抗恶意本地文件系统或恶意 DNS 重绑定的沙箱。

## 输出

```text
<output>/
  manifest.json
  pages/<html_sha256>.html
  images/<image_sha256>.bin
```

每个案例的 `page` 记录实际请求的规范 URL、最终 URL、字段来源、是否回退、响应内容类型、本地内容寻址路径、字节数、`html_sha256` 和 `recorded_html_sha256`。优先请求 `retrieved_url`；请求失败或异常响应才按顺序回退 `source_url`。保存的是 `requests` 完成 HTTP 内容解码后的响应实体字节，不是抓包层或压缩线格式字节；页面实体写入 `pages/<sha>.html`，绝不改写；如果新页面哈希与原索引不同，`changed=true`，新旧内容寻址文件都保留。

`images` 记录从 `<img>`、`<picture>` 内 `<source>` 的常见懒加载属性、`srcset` 和 `og:image` 提取出的绝对 URL 及对应的原始字节；遵循页面第一个合法 `<base href>`，不把 `<video>/<audio>` 内的资源当图片。相同字节只存一份；不裁剪、不转码、不给图片重命名标签；下载失败记入 `image_errors`，案例状态为 `partial`，后续续跑会重试整案。页面全部候选失败时状态为 `failed`，保留脱敏的错误类型/HTTP 状态记录；完成后状态为 `ok`。成功案例的 `manifest.json` 绑定输入索引的 SHA-256，输入索引改变时会拒绝混写旧输出。

重抓前逐跳检查目标：拒绝非 `http(s)`、非全局可路由 IP（回环、私网、链路本地、组播、保留地址）、解析到这些地址的主机名和带 userinfo 的 URL。拒绝的候选只记录脱敏错误类型，不写入原 URL 或凭据，不阻断其他案例；永久无效的候选记在 `image_errors` 中并带 `permanent=true`，不会使案例一直处于待重试状态。DNS 解析到地址后请求库仍可能重新解析，本工具不是面向恶意 DNS 重绑定的网络沙箱；请只在可信网络运行，并按需进一步隔离出站访问。

`build_plan(index)` 只读返回每个 `case_idx` 的候选 URL 顺序，可用本地真实索引检查 256 条解析和回退计划而无需联网。Python 公开入口为 `load_index`、`build_plan`、`crawl`、`CrawlerError`。`crawl` 的可选参数包括上述大小/数量上限，以及可注入的 `session`、时钟、休眠和解析器，供本地夹具验证。

测试只使用注入的本地假会话和临时目录，不向真实站点发请求；也验证输出路径与索引/数据包重叠会被拒绝。
