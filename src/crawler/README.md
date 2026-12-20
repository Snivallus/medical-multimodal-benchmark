# `crawler`: 按来源索引重抓原始证据

独立的原始网页与图片重抓器，不导入 `benchmark`，不筛选、改写或生成题目，也不运行 OCR 或医学判断. 它只依赖 `requests` 和 BeautifulSoup; 除显式输出目录外不写额外状态，会访问索引给出的页面、其重定向及从页面提取的图片地址.

## 命令

```sh
python -m crawler fetch \
  --index benchmark/sources/index.jsonl \
  --output .tmp/raw-evidence \
  --timeout-s 20 --retries 3 --min-interval-s 1 \
  --max-page-bytes 67108864 --max-image-bytes 134217728 --max-images-per-page 1000
```

`--index` 必须指向来源索引; 每行含正整数 `case_idx`、必填的 `retrieved_url` 和 `source_url`，以及可选的 `html_sha256`. `--output` 必须显式指定，不能是索引所在目录或其父目录，也不能位于其中; 即使索引被复制到包外，可识别的冻结数据包及其仓库常见位置仍受保护，避免写入 `benchmark`.

## 抓取规则

- 每个案例优先请求 `retrieved_url`; 请求失败、异常响应或被判为软 $404$ 时才按顺序回退 `source_url`.
- `--retries` 是每个 URL 的最大尝试数，`--min-interval-s` 是同一主机请求开始之间的最小间隔. 请求使用 TLS 校验和固定 User-Agent; 重定向逐跳处理并限制跳数，每一跳都经过同一主机限速及目标地址检查. 默认会话不使用环境代理.
- `--timeout-s` 是每个 URL 每次尝试的总墙钟预算，覆盖同主机限速等待、目标解析、完整重定向链、响应头以及流式读取和解码. 限速等待也计入预算并可被期限唤醒; 它是该次尝试的期限，不是连接超时、单次读空闲超时，也不是整个 `crawl` 或所有资源的总时限. 若等待间隔不短于超时，后续同主机尝试可能在等待阶段耗尽预算.
- 到期后的成功、HTTP 错误或关闭动作统一记为 `request_timeout`，不得写入证据. 若注入的会话无法取消且仍在阻塞，后续重试、回退、图片和其他案例不再启动，整体返回 `aborted=request_timeout`; 迟到线程的结果被丢弃.
- 响应以流式读取并设有硬上限: 默认页面 $64$ MiB、单张图片 $128$ MiB、每页至多 $1000$ 个图片候选，可用对应的命令行参数或 `crawl` 关键字调整. 限制针对内容解码后的字节; 超限会使页面失败或案例不完整，后续普通续跑不会把截断内容当作成功.
- 同一输出目录可续跑. 不带 `--refresh` 时，成功案例在跳过前逐一核对页面和全部图片的字节数、`SHA-256` 与路径; 缺失、截断或被替换会报错停止，不会报 `complete`. 技术失败或图片不完整的案例会重试.
- `--refresh` 会重新访问已完成案例. 只有本次尝试完整成功才推进该案例的 manifest; 失败或部分成功保留上一份完整快照，并记录 `last_refresh_status`、`last_refresh_error` 和 `last_refresh_at`.

## 响应分类

对每个 HTTP $2xx$ 且非空的页面或图片实体，在写入证据前先做保守的 HTML 软 $404$ 分类，检查标题、`h1` 至 `h3`、正文中的明确缺失或拒绝提示，以及短页中的登录表单或密码控件. `not_found`、`login_required` 和 `access_denied` 在本次抓取中不重试，直接尝试下一候选; 通用 `error_page` 按 `--retries` 重试. 被拒绝的响应不写入 `pages`/`images`，也不提取其中的图片.

分类器不信任 Content-Type 对 HTML 的否认: 即使图片地址把 HTML 登录页或错误页声明为 `image/*`、`application/octet-stream` 或 `text/plain`，只要字节有明确的 HTML 开头也会被拒绝并记入 `image_errors`. 这是基于可见结构与文案的启发式，可能漏掉依赖 JavaScript 的空壳页或使用全新文案的页面，也可能误判正文恰好包含这些提示的真实网页. 已完成输出只有在 `--refresh` 时才会重新检查.

## 输出

```text
<output>/
  manifest.json
  pages/<html_sha256>.html
  images/<image_sha256>.bin
```

每个案例的 `page` 记录实际请求的规范 URL、最终 URL、字段来源、是否回退、响应内容类型、本地内容寻址路径、字节数、`html_sha256` 和 `recorded_html_sha256`. 保存的是 `requests` 完成 HTTP 内容解码后的实体字节，不是压缩线格式字节. 页面按内容寻址写入且不改写; 若新页面哈希与原索引不同，则 `changed=true`，新旧文件都保留.

`images` 记录从 `<img>`、`<picture>` 内 `<source>` 的常见懒加载属性、`srcset` 和 `og:image` 提取出的绝对 URL 及对应原始字节; 遵循页面第一个合法 `<base href>`，不把 `<video>`/`<audio>` 内的资源当图片. 相同字节只存一份; 不裁剪、不转码、不按标签改名. 下载失败或软 $404$ 记入 `image_errors`，案例状态为 `partial`，后续续跑会重试整案; 页面全部候选失败时状态为 `failed`. 完成后状态为 `ok`，其 `manifest.json` 绑定输入索引的 `SHA-256`，输入索引改变时拒绝混写旧输出. 失败记录只保留脱敏的错误类型和 HTTP 状态，不写入原 URL 或凭据.

## 访问边界与公开接口

访问前逐跳拒绝非 `http(s)`、非全局可路由 IP (回环、私网、链路本地、组播、保留地址)、解析到这些地址的主机名和带 userinfo 的 URL. 永久无效的图片候选记入 `image_errors` 并带 `permanent=true`，不会使案例一直处于待重试状态. DNS 解析后请求库仍可能重新解析，本地目录也不应交给不受信任用户预置符号链接或 junction; 本工具不是针对恶意 DNS 重绑定或本地文件系统的沙箱.

`build_plan(index)` 只读返回每个 `case_idx` 的候选 URL 顺序，可用本地真实索引检查 $256$ 条解析和回退计划而无需联网. 公开入口为 `load_index`、`build_plan`、`crawl` 和 `CrawlerError`; `crawl` 接受上述大小与数量上限，以及可注入的 `session`、时钟、休眠和解析器. 测试只使用注入的本地假会话与临时目录，不向真实站点发请求.
