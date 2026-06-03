"""核心数据模型与常量(DESIGN.md §7.5)。

- GenConfig:可配项(语言、模型、排除、容器目录、阈值……)。
- Node:单元树节点(role=unit 叶模块 / overview 总览)。
- DocPlan:整份规划 = 单元注册表 + 生成状态(即 manifest)。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

import yaml

# —— 语言无关的启发式常量(纯目录/文件名层面,不解析代码)——
SOURCE_EXTS = {
    ".c", ".h", ".cc", ".cpp", ".hpp", ".cxx", ".hh", ".py", ".pyi", ".sh",
    ".bash", ".zsh", ".go", ".rs", ".js", ".ts", ".tsx", ".jsx", ".mjs",
    ".java", ".rb", ".kt", ".swift", ".m", ".mm", ".lua", ".pl", ".php",
    ".scala", ".cs", ".vue", ".sql",
}
BUILD_FILES = {
    "Makefile", "makefile", "GNUmakefile", "CMakeLists.txt", "configure",
    "meson.build", "Cargo.toml", "go.mod", "pyproject.toml", "setup.py",
    "setup.cfg", "package.json", "build.gradle", "pom.xml", "Dockerfile",
    "requirements.txt", "requirements.in", "Pipfile",
}
TEST_DIRNAMES = {"test", "tests", "__tests__", "spec", "specs", "testing"}
# 纯容器目录:折叠,不单独成层(DESIGN.md §7.4)
COMMON_CONTAINERS = {"src", "lib", "source", "app", "pkg", "internal",
                     "modules", "packages", "cmd"}
EXCLUDE_DIRS = {".git", "node_modules", "build", "dist", ".venv", "venv",
                "__pycache__", ".mypy_cache", "target", ".idea", ".vscode",
                ".pytest_cache", "vendor", "third_party", ".tox"}


@dataclass
class GenConfig:
    doc_language: str = "中文"
    gen_model: str = "claude-opus-4-8"          # 默认强模型(质量优先)
    min_children_for_overview: int = 2          # 子总览的最小子项数
    flat_warn_threshold: int = 30               # 某层超过此数 → 模块化告警(D22)
    max_unit_files: int = 25                     # 单元文件数超此 → 过大告警(应再拆)
    max_file_bytes: int = 60_000                # 喂给 agent 的单文件内容上限
    head_lines: int = 30                        # repo-map 每文件取头部行数
    containers: set[str] = field(default_factory=lambda: set(COMMON_CONTAINERS))
    source_exts: set[str] = field(default_factory=lambda: set(SOURCE_EXTS))

    @classmethod
    def load(cls, path: Optional[Path]) -> "GenConfig":
        cfg = cls()
        if path and Path(path).exists():
            data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
            g = data.get("gen_docs", data) if isinstance(data, dict) else {}
            for k, v in (g or {}).items():
                if hasattr(cfg, k):
                    cur = getattr(cfg, k)
                    setattr(cfg, k, set(v) if isinstance(cur, set) else v)
        return cfg


@dataclass
class Node:
    id: str                                     # 稳定 id(路径 slug)
    title: str                                  # 人类标题
    role: str                                   # "unit" | "overview"
    type: str                                   # module|lib|entrypoint|tests|build|overview
    doc: str                                    # 输出路径(相对 vault)
    parent: Optional[str] = None
    children: list[str] = field(default_factory=list)   # overview:直接子节点 id
    source_ref: list[str] = field(default_factory=list)  # 覆盖的源码路径(相对 repo)
    source_files: list[str] = field(default_factory=list)  # 实际读取的文件(相对 repo)
    source_hash: str = ""
    gen_version: str = ""
    status: str = "pending"                     # pending|generated|stale|error
    patch_count: int = 0                        # 叶 patch 累计次数(到阈值→全量 re-baseline)


@dataclass
class DocPlan:
    repo: str
    repo_root: str
    vault: str
    generated_into: str
    gen_model: str = ""                         # 持久化生成模型(sticky → gen_version 自洽)
    revision: str = ""
    root_id: str = "_root"
    nodes: dict[str, Node] = field(default_factory=dict)

    # —— 序列化 ——
    def to_yaml(self) -> str:
        units = [asdict(n) for n in self.nodes.values() if n.role == "unit"]
        overviews = [asdict(n) for n in self.nodes.values() if n.role == "overview"]
        doc = {
            "repo": self.repo,
            "repo_root": self.repo_root,
            "vault": self.vault,
            "generated_into": self.generated_into,
            "gen_model": self.gen_model,
            "revision": self.revision,
            "root_id": self.root_id,
            "units": units,
            "overviews": overviews,
        }
        return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=100)

    def save(self, path: Path) -> None:
        Path(path).write_text(self.to_yaml(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "DocPlan":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        plan = cls(
            repo=data["repo"], repo_root=data["repo_root"], vault=data["vault"],
            generated_into=data["generated_into"], gen_model=data.get("gen_model", ""),
            revision=data.get("revision", ""), root_id=data.get("root_id", "_root"),
        )
        for raw in (data.get("units", []) + data.get("overviews", [])):
            n = Node(**raw)
            plan.nodes[n.id] = n
        return plan

    def children_of(self, node_id: str) -> list[Node]:
        return [self.nodes[c] for c in self.nodes[node_id].children if c in self.nodes]


def sha1_short(text: str, n: int = 12) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:n]


def hash_files(repo_root: Path, rel_files: list[str]) -> str:
    """对一组文件的内容做稳定哈希(增量判定用)。"""
    h = hashlib.sha1()
    for rel in sorted(rel_files):
        p = repo_root / rel
        h.update(rel.encode("utf-8"))
        try:
            h.update(p.read_bytes())
        except OSError:
            h.update(b"<missing>")
    return h.hexdigest()[:12]
