"""本地 embedding(DESIGN.md §6.4 阶段二)。

用 fastembed(ONNX,不依赖 torch,CPU 友好)+ bge-small-zh-v1.5(中英、512 维)。
bge 系列文档/查询非对称:文档用 embed,查询用 query_embed(自带检索指令)。
"""
from __future__ import annotations

MODEL = "BAAI/bge-small-zh-v1.5"
DIM = 512
_model = None


def cache_dir() -> str:
    """模型缓存目录:优先 env KNLG_MODEL_CACHE,否则安装树内 `<knlg>/.models`。

    默认放进源码树 → 模型随安装/迁移一起走,内网无需另外下载(见 README §8)。
    """
    import os
    from pathlib import Path
    return os.environ.get("KNLG_MODEL_CACHE") or str(Path(__file__).resolve().parents[2] / ".models")


def _get():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(MODEL, cache_dir=cache_dir())
    return _model


def fetch() -> str:
    """触发模型下载并缓存到默认目录(联网时预热);返回缓存目录。"""
    _get()
    return cache_dir()


def embed_docs(texts: list[str]) -> list[list[float]]:
    return [[float(x) for x in v] for v in _get().embed(texts)]


def embed_query(text: str) -> list[float]:
    v = next(iter(_get().query_embed([text])))
    return [float(x) for x in v]
