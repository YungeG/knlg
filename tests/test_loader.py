"""loader:frontmatter 解析、banner 剥离、链接提取、project 推断、title 回退。"""
from knlg.retrieval.loader import parse_doc


def test_parse_frontmatter_banner_links(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(
        "---\ntitle: T\nsource: note\ntags: [x, y]\n---\n\n"
        "> ⚠️ 本文由 knlg 自动生成\n\n# H\n正文 [[链接目标]] 和 [[另一个]]\n",
        encoding="utf-8")
    d = parse_doc(p, tmp_path)
    assert d.title == "T" and d.source == "note" and d.tags == ["x", "y"]
    assert "自动生成" not in d.body                 # banner 剥离
    assert "链接目标" in d.links and "另一个" in d.links


def test_project_from_knlg_path_and_h1_title(tmp_path):
    p = tmp_path / "myproj" / ".knlg" / "docs" / "x.md"
    p.parent.mkdir(parents=True)
    p.write_text("# 标题来自H1\n正文", encoding="utf-8")
    d = parse_doc(p, tmp_path)
    assert d.project == "myproj"                    # 从 .knlg 路径推断
    assert d.title == "标题来自H1"                    # 无 frontmatter → 回退 H1


def test_project_from_frontmatter(tmp_path):
    p = tmp_path / "x.md"
    p.write_text("---\nproject: explicit\n---\n# T\nbody", encoding="utf-8")
    assert parse_doc(p, tmp_path).project == "explicit"
