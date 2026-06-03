"""plan 分解:容器折叠、子系统、目录(直接文件+子目录)、tests 排除、build、层级。"""
from knlg.gendocs.plan import valid_link_names


def test_container_collapse_no_src_overview(made_plan):
    plan, *_ = made_plan
    assert "ov.src" not in plan.nodes           # 容器 src 折叠,无 src 子总览
    root = plan.nodes["_root"]
    for uid in ("src.net", "src.store", "cli"):
        assert uid in root.children             # 叶单元直接挂根


def test_engine_subsystem(made_plan):
    plan, *_ = made_plan
    assert "ov.src.engine" in plan.nodes
    ov = plan.nodes["ov.src.engine"]
    assert ov.role == "overview"
    assert set(ov.children) == {"src.engine", "src.engine.alloc"}
    # engine 目录的直接文件 → 自身叶单元
    assert plan.nodes["src.engine"].role == "unit"


def test_tests_excluded(made_plan):
    plan, *_ = made_plan
    assert not any("test" in nid for nid in plan.nodes)


def test_build_unit(made_plan):
    plan, *_ = made_plan
    assert plan.nodes["_build"].type == "build"
    assert "Makefile" in plan.nodes["_build"].source_ref


def test_doc_counts(made_plan):
    plan, *_ = made_plan
    units = [n for n in plan.nodes.values() if n.role == "unit"]
    ovs = [n for n in plan.nodes.values() if n.role == "overview"]
    assert len(ovs) == 2 and len(units) == 6     # _root + ov.src.engine;6 叶


def test_parent_links(made_plan):
    plan, *_ = made_plan
    assert plan.nodes["src.engine.alloc"].parent == "ov.src.engine"
    assert plan.nodes["src.net"].parent == "_root"


def test_valid_link_names(made_plan):
    plan, *_ = made_plan
    names = valid_link_names(plan)
    assert "src.net" in names and "00-系统总览" in names
