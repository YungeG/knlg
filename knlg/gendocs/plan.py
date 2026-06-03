"""② 规划:把仓库分解成"单元树",产出 DocPlan(DESIGN.md §7.4/§7.5)。

递归构建目录树:
- 叶目录(只有直接源码)= 叶单元(unit)。
- 内部目录(含子目录源码)= 子系统总览(overview);若它还有直接源码,
  这些直接文件成为该总览下的一个叶单元。
- 容器折叠:纯容器目录(src/lib/…)或子项不足的目录 → 不成层,子节点上提。
- 根永远是系统总览。tests 不单独成文;构建文件单独成"构建与运行"。
"""
from __future__ import annotations

from pathlib import Path

from .model import DocPlan, GenConfig, Node, hash_files
from .survey import iter_source_files, find_build_files


def _slug(rel_dir: str) -> str:
    return rel_dir.strip("/").replace("/", ".") or "_top"


def _parent(d: str) -> str:
    return Path(d).parent.as_posix()


def make_plan(repo_root: Path, vault: Path, generated_into: str,
              cfg: GenConfig, gen_version: str, repo_name: str) -> DocPlan:
    repo_root = Path(repo_root)
    sources = iter_source_files(repo_root, cfg)

    # —— 构建"含源码目录"的树 ——
    direct: dict[str, list[str]] = {}        # dir -> 直接源文件
    source_dirs: set[str] = set()
    for f in sources:
        d = Path(f).parent.as_posix()
        direct.setdefault(d, []).append(f)
        while True:
            source_dirs.add(d)
            if d in (".", ""):
                break
            d = _parent(d)
    children: dict[str, list[str]] = {}      # dir -> 直接子目录(含源码)
    for d in source_dirs:
        if d in (".", ""):
            continue
        children.setdefault(_parent(d), []).append(d)

    plan = DocPlan(repo=repo_name, repo_root=str(repo_root), vault=str(vault),
                   generated_into=generated_into, gen_model=cfg.gen_model, root_id="_root")

    def docpath(stem: str) -> str:
        return f"{generated_into}/{stem}.md"

    def make_unit(d: str) -> str:
        files = sorted(direct[d])
        uid = _slug(d)
        plan.nodes[uid] = Node(
            id=uid, title=Path(d).name if d not in (".", "") else repo_name,
            role="unit", type="module", doc=docpath(uid),
            source_ref=[d + "/"], source_files=files,
            source_hash=hash_files(repo_root, files), gen_version=gen_version)
        return uid

    def build(d: str) -> list[str]:
        """处理目录 d,返回应挂到其父节点的节点 id 列表。"""
        attach: list[str] = []
        for sub in sorted(children.get(d, [])):
            attach += build(sub)
        self_ids = [make_unit(d)] if direct.get(d) else []
        if d in (".", ""):                       # 根:交给调用方做系统总览
            return self_ids + attach
        name = Path(d).name
        kids = self_ids + attach
        is_container = name in cfg.containers
        if (not is_container) and len(attach) >= 1 and len(kids) >= cfg.min_children_for_overview:
            gid = "ov." + _slug(d)
            plan.nodes[gid] = Node(
                id=gid, title=f"{name} 总览", role="overview", type="overview",
                doc=docpath(_slug(d) + "-总览"), children=kids,
                source_ref=[d + "/"], gen_version=gen_version)
            for k in kids:
                plan.nodes[k].parent = gid
            return [gid]
        return kids                               # 折叠:上提

    root = Node(id="_root", title=f"{repo_name} 系统总览", role="overview",
                type="overview", doc=docpath("00-系统总览"), source_ref=["."],
                gen_version=gen_version)
    plan.nodes["_root"] = root
    root.children = build(".")
    for k in root.children:
        plan.nodes[k].parent = "_root"

    # 构建/工程文件 → "构建与运行"(D-d)
    builds = find_build_files(repo_root)
    if builds:
        plan.nodes["_build"] = Node(
            id="_build", title="构建与运行", role="unit", type="build",
            doc=docpath("构建与运行"), parent="_root", source_ref=builds,
            source_files=builds, source_hash=hash_files(repo_root, builds),
            gen_version=gen_version)
        root.children.append("_build")

    return plan


def valid_link_names(plan: DocPlan) -> list[str]:
    return sorted(Path(n.doc).stem for n in plan.nodes.values())


def plan_summary(plan: DocPlan, cfg: GenConfig) -> str:
    """文本化单元树 + 统计,给 CLI 展示。"""
    units = [n for n in plan.nodes.values() if n.role == "unit"]
    ovs = [n for n in plan.nodes.values() if n.role == "overview"]
    lines = [f"repo: {plan.repo}  →  {plan.generated_into}/",
             f"文档数: {len(plan.nodes)}(总览 {len(ovs)} + 单元 {len(units)})", ""]

    def walk(nid: str, depth: int):
        n = plan.nodes[nid]
        tag = "📁" if n.role == "overview" else "📄"
        extra = ""
        if n.role == "unit":
            nf = len(n.source_files)
            extra = f"  ({nf} 文件)" + ("  ⚠️过大" if nf > cfg.max_unit_files else "")
        lines.append("  " * depth + f"{tag} {n.title}  [{Path(n.doc).stem}]{extra}")
        for c in n.children:
            walk(c, depth + 1)

    walk("_root", 0)
    return "\n".join(lines)
