"""lint:每种检查各造一例(覆盖/链接/符号/时效),并验证符号不误报。"""
from knlg.gendocs.lint import lint


def _levels(issues):
    return {lv for lv, _ in issues}


def test_clean_generated_no_coverage_or_staleness(built):
    plan, repo, vault, cfg = built
    lv = _levels(lint(plan, repo, vault, cfg))
    assert "覆盖" not in lv and "时效" not in lv      # 刚生成,无漏无旧


def test_dangling_link(built):
    plan, repo, vault, cfg = built
    doc = vault / plan.nodes["src.net"].doc
    doc.write_text(doc.read_text() + "\n相关:[[不存在的文档]]\n", encoding="utf-8")
    issues = lint(plan, repo, vault, cfg)
    assert any(lv == "链接" and "不存在的文档" in m for lv, m in issues)


def test_symbol_hallucination(built):
    plan, repo, vault, cfg = built
    doc = vault / plan.nodes["src.net"].doc
    doc.write_text(doc.read_text() + "\n调用 `nonexistent_fn()`。\n", encoding="utf-8")
    issues = lint(plan, repo, vault, cfg)
    assert any(lv == "符号" and "nonexistent_fn" in m for lv, m in issues)


def test_symbol_no_false_positive(built):
    plan, repo, vault, cfg = built
    doc = vault / plan.nodes["src.net"].doc
    doc.write_text(doc.read_text() + "\n调用 `conn_open()`。\n", encoding="utf-8")   # 真符号
    issues = lint(plan, repo, vault, cfg)
    assert not any(lv == "符号" and "conn_open" in m for lv, m in issues)


def test_staleness(built):
    plan, repo, vault, cfg = built
    (repo / "src/net/conn.c").write_text("// changed\n", encoding="utf-8")
    issues = lint(plan, repo, vault, cfg)
    assert any(lv == "时效" and "src.net" in m for lv, m in issues)
