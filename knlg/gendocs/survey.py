"""① 测绘:发现源文件 + 生成 repo-map(全局骨架,便宜)。

源文件发现优先用 `git ls-files`(自动尊重 .gitignore);非 git 仓库回退到 rglob。
纯启发式,不解析代码(语言无关)。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .model import GenConfig, BUILD_FILES, EXCLUDE_DIRS, TEST_DIRNAMES


def _git_tracked(repo_root: Path) -> list[str] | None:
    try:
        r = subprocess.run(["git", "-C", str(repo_root), "ls-files"],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return [ln for ln in r.stdout.splitlines() if ln.strip()]
    except Exception:
        pass
    return None


def _rglob_tracked(repo_root: Path) -> list[str]:
    out = []
    for p in repo_root.rglob("*"):
        if p.is_file():
            out.append(p.relative_to(repo_root).as_posix())
    return out


def _excluded(rel: str, include_tests: bool) -> bool:
    parts = Path(rel).parts[:-1]
    if any(d in EXCLUDE_DIRS or d.startswith(".") for d in parts):
        return True
    if not include_tests and any(d in TEST_DIRNAMES for d in parts):
        return True
    return False


def _all_files(repo_root: Path) -> list[str]:
    return _git_tracked(repo_root) or _rglob_tracked(repo_root)


def iter_source_files(repo_root: Path, cfg: GenConfig, include_tests: bool = False) -> list[str]:
    """所有源文件(相对 repo 的 posix 路径)。"""
    return sorted(
        rel for rel in _all_files(repo_root)
        if Path(rel).suffix in cfg.source_exts and not _excluded(rel, include_tests)
    )


def find_build_files(repo_root: Path) -> list[str]:
    return sorted(
        rel for rel in _all_files(repo_root)
        if Path(rel).name in BUILD_FILES and not _excluded(rel, include_tests=True)
    )


def _read_head(path: Path, n: int) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [ln for ln in lines[: n * 2] if ln.strip()][:n]


def build_repo_map(repo_root: Path, cfg: GenConfig, head_per_file: int = 4) -> str:
    """生成 repo-map(markdown):README + 构建文件 + 目录/文件头部信号。"""
    sources = iter_source_files(repo_root, cfg)
    builds = find_build_files(repo_root)
    lines: list[str] = [f"# repo-map: {repo_root.name}", ""]

    readme = next((repo_root / n for n in ("README.md", "README", "README.rst")
                   if (repo_root / n).exists()), None)
    if readme:
        head = readme.read_text(encoding="utf-8", errors="replace").strip().splitlines()[:30]
        lines += ["## README(节选)", "", *head, ""]
    if builds:
        lines += ["## 构建 / 工程文件", "", *[f"- `{b}`" for b in builds], ""]

    lines += ["## 源码结构(目录 / 文件头部信号)", ""]
    by_dir: dict[str, list[str]] = {}
    for rel in sources:
        by_dir.setdefault(Path(rel).parent.as_posix(), []).append(rel)
    for d in sorted(by_dir):
        lines.append(f"### {d if d != '.' else '(根)'}/")
        for rel in by_dir[d]:
            lines.append(f"- `{rel}`")
            head = _read_head(repo_root / rel, head_per_file)
            if head:
                lines += ["  ```", *[f"  {s}" for s in head], "  ```"]
        lines.append("")
    return "\n".join(lines)
