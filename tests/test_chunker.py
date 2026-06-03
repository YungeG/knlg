"""chunker:gist 块、标题路径、超长小节再分。"""
from knlg.retrieval.loader import Doc
from knlg.retrieval.chunker import chunk_doc, MAX_CHARS


def _doc(body, summary="概括语"):
    return Doc(path="p", project="x", title="标题", summary=summary, source="note",
               tier="", tags=[], links=[], body=body)


def test_gist_and_heading_path():
    chunks = chunk_doc(_doc("# 标题\n引言\n\n## 小节A\n内容A\n\n## 小节B\n内容B"))
    assert chunks[0].level == "summary" and "概括语" in chunks[0].text
    details = [c for c in chunks if c.level == "detail"]
    assert any("小节A" in c.heading_path for c in details)


def test_big_section_split():
    body = "# T\n## big\n" + ("para\n\n" * (MAX_CHARS // 2))   # 远超 MAX_CHARS
    details = [c for c in chunk_doc(_doc(body)) if c.level == "detail"]
    assert len(details) >= 2


def test_gist_falls_back_to_title():
    chunks = chunk_doc(_doc("# 标题\n正文", summary=""))
    assert chunks[0].level == "summary" and "标题" in chunks[0].text
