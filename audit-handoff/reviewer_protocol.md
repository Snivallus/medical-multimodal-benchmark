# 独立医学图像主张盲审

你是本批新上下文的独立 AI 审阅者。只依当前病例文本、主张、实际显示的图像像素作判断。
每条必须查看其全部图像，使用 view_image；不得仅凭文字、文件名、OCR 或相邻题推测。

允许读取：本说明、被指定的 batches/bNNN.json、其中 entries 指定的 inputs/*.json、
这些输入引用的 images/*.png。允许写：../outputs/bNNN.jsonl 和 ../outputs/bNNN.access.json。
根位置是本说明所在的 .tmp/v6_reaudit/blinded/。
不得读其他项目文件、AGENTS/README、题库、审计、Git、来源网站、其他批次或其他审阅结果，
不得列目录。不得运行项目脚本。可用 Python 标准库读本批 JSON、核对哈希、写本批结果。

标签定义：支持需正面可见证据；反驳需直接可见矛盾；信息不足为证据不足且无直接矛盾。
没看见不等于反驳。检查视野、部位侧别、主张是否过度推断、图像必要性、歧义、隐私和答案泄漏。
不可将确有病变但病因未明一概误作信息不足；应只判断主张本身。
也不可将图像拍到某部位自动当作否认该部位所有细微病变的充分证据。
每条按其自身证据判断，不为得到特定标签或一致性调整结果。

逐条完成后立即追加 JSONL，每条一行，不等全部完成才保存。输出字段为

- claim_id：输入 ID。
- review_run_id：v6r-20261219-bNNN。
- reviewer：independent_agent。
- reviewer_id：/root/review_bNNN。
- reviewer_kind：ai_agent。
- human_expert、expert_adjudicated：false。
- blind、independent、access_whitelist_followed：true，前提是实际遵守本说明。
- input_sha256：batch entries 所列值，并核对实际输入 JSON 文件字节。
- image_sha256：按输入顺序核对当前实际图片的 SHA-256。
- label：支持/反驳/信息不足。
- visible_evidence：简明可见证据的非空字符串列表。
- rationale：简明理由。
- ambiguity：仍有歧义则具体写明，没有则写无。
- image_necessary：布尔。
- leakage：具体检查结果。
- quality：clear/ambiguous/unreadable。

不清楚的病例如实标记 ambiguous/unreadable 并说明限制，不能编造细节。
如越界、继承旧上下文或无法阅图，立即报告，对应记录 blind=false，不得伪称盲审。
access 文件写实际读取和显示的路径、是否越界，不附完整原始工具日志。
全部结果都保留。最终只汇报条数、输出路径和障碍，不在回复中披露标签。

## 大图的显示限制

若指定图像过大而显示工具丢弃图像，只可使用该源图对应的
previews/<完整源SHA256>/preview_manifest.json 及其中列出的 PNG 纯裁剪块。
此技术白名单扩展仅限当前输入引用的源图，不得读取其他源图预览或列目录。
源图和正式图库不改；这些块无重叠覆盖原图所有像素，没有缩放、遮挡、重绘或内容生成。
必须按坐标查看所有块，每次 exec 只显示一块，不能以部分块冒充完整查看。
仍无法显示则暂停并报告，不作医学猜测。
原 input_sha256、image_sha256 继续绑定原任务和原图；采用分块的条目另记录
viewing_previews（数组），每项含 source_sha256、manifest_sha256、
displayed_tile_sha256（manifest 顺序的全部实际块哈希）、all_tiles_viewed=true、
method=lossless_full_coverage_crop_tiles_no_resizing。访问声明同时记录实际块路径和成功显示；
原图显示失败如实记 success=false，不能声称原图文件被直接成功显示。
reviewer_id 始终使用任务委派消息指定的实际 canonical Agent 标识，示例不覆盖实际委派。
