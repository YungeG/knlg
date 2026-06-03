"""存储与检索(DESIGN.md §6.3/§6.4):LanceDB 全文索引 + jieba 中文分词。

阶段一:关键词/BM25 检索。query/text 都用 jieba 预分词(空格分隔),
让 FTS 的空白分词器对中文也有效。检索结果按 source 信任加权、按文档去重 → 回忆卡片。
"""
from __future__ import annotations

from pathlib import Path

import jieba

from .loader import Doc, iter_docs, TRUST
from .chunker import chunk_doc

TABLE = "chunks"


def tokenize(text: str) -> str:
    return " ".join(jieba.lcut(text.lower()))


def _connect(db_path: Path):
    import lancedb
    Path(db_path).mkdir(parents=True, exist_ok=True)
    return lancedb.connect(str(db_path))


def build_index(roots: list[Path], db_path: Path) -> dict:
    docs = iter_docs(roots)
    rows = []
    for d in docs:
        for c in chunk_doc(d):
            rows.append({
                "id": c.id, "project": d.project, "file_path": d.path,
                "title": d.title, "summary": d.summary, "source": d.source,
                "tier": d.tier, "tags": " ".join(d.tags),
                "heading_path": c.heading_path, "level": c.level,
                "text": c.text, "text_tok": tokenize(c.text), "body": c.body,
            })
    if not rows:
        return {"docs": 0, "chunks": 0}
    from . import embedder
    for r, v in zip(rows, embedder.embed_docs([r["text"] for r in rows])):
        r["vector"] = v
    db = _connect(db_path)
    tbl = db.create_table(TABLE, data=rows, mode="overwrite")
    try:
        tbl.create_fts_index("text_tok", use_tantivy=False, replace=True)
    except TypeError:
        tbl.create_fts_index("text_tok", replace=True)
    return {"docs": len(docs), "chunks": len(rows)}


def _open(db_path: Path):
    db = _connect(db_path)
    if TABLE not in db.table_names():
        return None
    return db.open_table(TABLE)


def recall(db_path: Path, query: str, k: int = 8, project: str | None = None,
           source: str | None = None, mode: str = "hybrid") -> list[dict]:
    """混合检索:关键词(FTS/BM25)+ 语义(向量),RRF 融合 → 信任加权 → 按文档去重(§6.4)。

    mode: hybrid(默认)| keyword | semantic。
    """
    tbl = _open(db_path)
    if tbl is None:
        return []
    n = k * 6
    fts_hits: list[dict] = []
    vec_hits: list[dict] = []
    if mode in ("hybrid", "keyword"):
        try:
            fts_hits = tbl.search(tokenize(query), query_type="fts").limit(n).to_list()
        except Exception:
            pass
    if mode in ("hybrid", "semantic"):
        try:
            from . import embedder
            vec_hits = tbl.search(embedder.embed_query(query)).limit(n).to_list()
        except Exception:
            pass

    rrf: dict[str, float] = {}
    chunks: dict[str, dict] = {}
    for rank, h in enumerate(fts_hits):
        rrf[h["id"]] = rrf.get(h["id"], 0.0) + 1.0 / (60 + rank)
        chunks[h["id"]] = h
    for rank, h in enumerate(vec_hits):
        rrf[h["id"]] = rrf.get(h["id"], 0.0) + 1.0 / (60 + rank)
        chunks[h["id"]] = h

    best: dict[str, dict] = {}
    for cid, rs in rrf.items():
        h = chunks[cid]
        if project and h.get("project") != project:
            continue
        if source and h.get("source") != source:
            continue
        score = rs * TRUST.get(h.get("source", ""), 0.7)
        fp = h["file_path"]
        if fp not in best or score > best[fp]["score"]:
            best[fp] = {
                "title": h["title"], "summary": h["summary"],
                "snippet": (h["body"] or "")[:200].strip(),
                "path": fp, "heading_path": h["heading_path"],
                "source": h["source"], "tier": h["tier"], "project": h["project"],
                "score": round(score, 5),
            }
    return sorted(best.values(), key=lambda c: c["score"], reverse=True)[:k]


def get_note(db_path: Path, path: str) -> str | None:
    p = Path(path)
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else None


def relate(db_path: Path, path: str, k: int = 8) -> list[dict]:
    """顺某篇笔记的 [[双链]] 找关联笔记(§6.9 relate)。"""
    from .loader import LINK_RE
    note = get_note(db_path, path)
    tbl = _open(db_path)
    if not note or tbl is None:
        return []
    by_title, by_stem = {}, {}
    for r in tbl.to_arrow().to_pylist():
        if r["level"] != "summary":
            continue
        card = {"title": r["title"], "summary": r["summary"], "path": r["file_path"],
                "source": r["source"], "tier": r["tier"], "project": r["project"]}
        by_title[r["title"]] = card
        by_stem[Path(r["file_path"]).stem] = card
    out, seen = [], {str(path)}
    for ln in LINK_RE.findall(note):
        card = by_title.get(ln.strip()) or by_stem.get(ln.strip())
        if card and card["path"] not in seen:
            seen.add(card["path"]); out.append(card)
        if len(out) >= k:
            break
    return out


def stats(db_path: Path) -> dict:
    tbl = _open(db_path)
    if tbl is None:
        return {}
    rows = tbl.to_arrow().to_pylist()
    from collections import Counter
    docs = {r["file_path"] for r in rows}
    by_project = Counter(r["project"] for r in rows)
    by_source = Counter(r["source"] for r in rows)
    by_tier = Counter(r["tier"] for r in rows if r["tier"])
    return {"docs": len(docs), "chunks": len(rows),
            "by_project": dict(by_project), "by_source": dict(by_source),
            "by_tier": dict(by_tier)}
