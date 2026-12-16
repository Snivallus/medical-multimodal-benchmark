# 公共 CFFF 客户端

- `cfff.py`: 读取仓库根 `.env`, 提供 OpenAI 兼容的 chat 调用、重试、模型列表和 JSON 提取.
- `CFFF_*` 是首选配置; 没有 CFFF 配置时回退到 `LLM_*`, 用于本地 vLLM/Ollama 等端点.
- 真实密钥只放在根 `.env`, 示例见 [`../../.env.example`](../../.env.example).
- 过滤、改写和评测代码共用此模块; 旧的 `src/cfff_eval/llm.py` 只是兼容导入层.
