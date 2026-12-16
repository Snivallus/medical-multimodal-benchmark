"""Compatibility import for the shared CFFF client.

The implementation lives in :mod:`src.common.cfff`; keeping this module lets the
evaluation scripts continue to use ``import llm`` regardless of their working
directory.
"""

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from common.cfff import (  # noqa: E402,F401
    LLMNotConfigured,
    api_key,
    api_root,
    chat,
    chat_json,
    extract_json,
    is_configured,
    list_models,
    load_env,
    model_name,
    using_cfff,
)
