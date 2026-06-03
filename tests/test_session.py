"""agent 驱动生成(session):plan → 循环 next/submit → 完成 → lint。

模拟 agent:用占位正文代替 LLM 生成,验证确定性那半(规划/上下文/写/状态/顺序)。
"""
import re

import yaml

from knlg.gendocs import session as gd


def test_plan_summary(sample_repo):
    s = gd.plan_repo(sample_repo)
    assert s["units"] == 6 and s["overviews"] == 2 and s["pending"] == 8


def test_drive_loop_order_and_done(sample_repo):
    gd.plan_repo(sample_repo)
    seen = []
    for _ in range(30):
        w = gd.next_work(sample_repo)
        if w.get("done"):
            break
        assert w["system_prompt"] and w["content"]          # 上下文齐
        gd.submit(sample_repo, w["id"], f"# {w['title']}\n{w['id']} 的占位概括。\n\n## 用途\n占位。")
        seen.append(w["id"])
    assert gd.next_work(sample_repo).get("done")            # 全部完成
    assert len(seen) == 8
    assert seen[-2:] == ["ov.src.engine", "_root"]          # 总览在单元后、根最后
    assert set(seen[:6]) == {"src.net", "src.store", "src.engine",
                             "src.engine.alloc", "cli", "_build"}


def test_submit_injects_frontmatter(sample_repo):
    gd.plan_repo(sample_repo)
    w = gd.next_work(sample_repo)
    r = gd.submit(sample_repo, w["id"], f"# {w['title']}\n概括句。\n\n## 用途\nx")
    assert r["ok"] and r["remaining"] == 7
    doc = sample_repo / ".knlg" / "docs" / "generated" / f"{w['id']}.md"
    fm = yaml.safe_load(re.match(r"^---\n(.*?)\n---", doc.read_text(encoding="utf-8"), re.S).group(1))
    assert fm["source"] == "generated" and fm["generated_by"] == "agent"
    assert "自动生成" in doc.read_text(encoding="utf-8")      # banner


def test_overview_waits_for_children(sample_repo):
    gd.plan_repo(sample_repo)
    # 只把单元生成一部分,next 不应吐出 ov.src.engine(子项未齐)
    first = gd.next_work(sample_repo)
    gd.submit(sample_repo, first["id"], "# x\n占位")
    assert gd.next_work(sample_repo)["kind"] == "unit"       # 仍在发单元,没跳到总览


def test_lint_structure(sample_repo):
    gd.plan_repo(sample_repo)
    out = gd.lint_repo(sample_repo)
    assert "count" in out and isinstance(out["issues"], list)
