"""store/recall:关键词命中、信任加权、按文档去重、三模式、relate、get_note、stats。

用 fake_embedder(conftest)免模型;LanceDB FTS + jieba 用真的。
"""
from knlg.retrieval import store


def test_recall_keyword_hits(index):
    cards = store.recall(index, "风控 拦截", mode="keyword")
    assert cards
    hit = {card["path"].split("/")[-1] for card in cards}
    assert "net.md" in hit or "note.md" in hit


def test_trust_weight_note_over_generated(index):
    # dup_gen / dup_note 同文本、不同来源 → note 信任更高,排第一
    cards = store.recall(index, "alpha beta gamma delta", mode="keyword")
    assert cards and cards[0]["source"] == "note"


def test_dedup_per_doc(index):
    cards = store.recall(index, "风控 拦截 订单 预检")
    paths = [c["path"] for c in cards]
    assert len(paths) == len(set(paths))


def test_three_modes_return(index):
    for m in ("keyword", "semantic", "hybrid"):
        assert isinstance(store.recall(index, "风控", mode=m), list)


def test_project_filter(index):
    assert all(c["project"] == "p1" for c in store.recall(index, "风控", project="p1"))
    assert store.recall(index, "风控", project="不存在") == []


def test_relate_follows_links(index, sample_docs):
    rel = store.relate(index, str(sample_docs / "net.md"))   # net 链到 [[存储模块]]
    assert any(c["title"] == "存储模块" for c in rel)


def test_get_note(index, sample_docs):
    assert "存储模块" in store.get_note(index, str(sample_docs / "store.md"))


def test_stats(index):
    s = store.stats(index)
    assert s["docs"] >= 5
    assert "note" in s["by_source"] and "generated" in s["by_source"]
    assert s["by_project"].get("p1")
