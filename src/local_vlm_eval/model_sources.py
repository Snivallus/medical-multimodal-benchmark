"""Pinned official model repositories for the local-vLLM model slugs.

The served model name and the published report identity are the short slugs in
``MODELS``.  This separate table records the exact Hugging Face repository and
commit that each slug was downloaded from, so the two identities do not get
confused when a model is renamed or a new revision is adopted.
"""

from __future__ import annotations


MODEL_SOURCES = {
    "gemma-4-e4b": {
        "repo": "google/gemma-4-E4B-it",
        "revision": "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c",
    },
    "qwen3-vl-8b": {
        "repo": "Qwen/Qwen3-VL-8B-Instruct",
        "revision": "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b",
    },
    "internvl3.5-8b": {
        "repo": "OpenGVLab/InternVL3_5-8B-Instruct",
        "revision": "27506812aa9914804018996329e895977ee2d0c8",
    },
    "glm-4.1v-9b-thinking": {
        "repo": "zai-org/GLM-4.1V-9B-Thinking",
        "revision": "3c1471e51dc811b589d4d12b1c1c7c1c941267c2",
    },
    "glm-4.6v-flash": {
        "repo": "zai-org/GLM-4.6V-Flash",
        "revision": "411bb4d77144a3f03accbf4b780f5acb8b7cde4e",
    },
    "internvl3.5-20b-a4b": {
        "repo": "OpenGVLab/InternVL3_5-GPT-OSS-20B-A4B-Preview-HF",
        "revision": "49b11e8d5e9d4c822de52dee190f95c988009559",
    },
    "gemma-4-26b-a4b": {
        "repo": "google/gemma-4-26B-A4B-it",
        "revision": "4d7ae4984b7db7de8f8457170b3f1a419ee76d52",
    },
    "qwen3-vl-30b-a3b": {
        "repo": "Qwen/Qwen3-VL-30B-A3B-Instruct",
        "revision": "9c4b90e1e4ba969fd3b5378b57d966d725f1b86c",
    },
}
