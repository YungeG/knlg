"""⑤ critic:LLM 语义审校,把发现二分类为 doc(生成问题)/ code(代码问题)。

体现用户原则:文档忠实反映代码 → 即使代码有问题也归 code(标识保留,不改文档);
只有文档与代码不符 / 无依据 → 归 doc(要修)。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .model import DocPlan, GenConfig
from .backends import Backend, GenRequest

CONTENT_BUDGET = 50_000


def _read_prompt(docs_gen: Path) -> str:
    return (docs_gen / "critic_prompt.md").read_text(encoding="utf-8")


def _parse(out: str):
    t = out.strip()
    t = re.sub(r"^```\w*\n?|\n?```$", "", t).strip()
    m = re.search(r"\[.*\]", t, re.S)
    try:
        return json.loads(m.group(0) if m else t)
    except Exception:
        return {"_raw": out[:500]}


def run_critic(plan: DocPlan, repo_root: Path, vault: Path, cfg: GenConfig,
               backend: Backend, docs_gen: Path, only: str | None = None) -> dict:
    repo_root, vault = Path(repo_root), Path(vault)
    sys = _read_prompt(docs_gen)
    results: dict[str, list] = {}
    units = [n for n in plan.nodes.values()
             if n.role == "unit" and n.source_files and (only is None or n.id == only)]
    for n in units:
        doc = vault / n.doc
        if not doc.exists():
            continue
        src, used = [], 0
        for f in n.source_files:
            p = repo_root / f
            if not p.exists():
                continue
            c = p.read_text(encoding="utf-8", errors="replace")[: CONTENT_BUDGET - used]
            src.append(f"### {f}\n```\n{c}\n```")
            used += len(c)
            if used >= CONTENT_BUDGET:
                break
        uc = (f"## 待审文档\n{doc.read_text(encoding='utf-8', errors='replace')}\n\n"
              f"## 对应源码\n" + "\n\n".join(src))
        out = backend.generate(GenRequest(n, sys, uc, [], cfg.doc_language, cfg.gen_model))
        results[n.id] = _parse(out)
        nd = sum(1 for f in results[n.id] if isinstance(f, dict) and f.get("kind") == "doc") \
            if isinstance(results[n.id], list) else 0
        nc = sum(1 for f in results[n.id] if isinstance(f, dict) and f.get("kind") == "code") \
            if isinstance(results[n.id], list) else 0
        print(f"  ✓ {n.id}: doc 问题 {nd} · code 发现 {nc}")
    _write_report(vault, plan, results)
    return results


def _write_report(vault: Path, plan: DocPlan, results: dict) -> Path:
    lines = [f"# critic 审校报告 — {plan.repo}", ""]
    doc_total = code_total = 0
    for uid, findings in results.items():
        if not isinstance(findings, list) or not findings:
            continue
        stem = Path(plan.nodes[uid].doc).stem
        lines.append(f"## [[{stem}]]  (`{uid}`)")
        for f in findings:
            if not isinstance(f, dict):
                continue
            kind = f.get("kind", "?")
            tag = "🔴 doc(需修文档)" if kind == "doc" else "🟡 code(代码问题·标识保留)"
            if kind == "doc":
                doc_total += 1
            elif kind == "code":
                code_total += 1
            lines += [
                f"- **{tag}** [{f.get('severity','?')}] @ {f.get('where','')}",
                f"  - 文档:{f.get('claim','')}",
                f"  - 代码:{f.get('evidence','')}",
                f"  - 结论:{f.get('note','')}",
            ]
        lines.append("")
    header = [f"> doc 问题(需修文档):{doc_total} · code 发现(代码问题,文档保留):{code_total}", ""]
    out = Path(plan.vault).parent / "state" / "findings.md"   # <proj>/.knlg/state/(D26)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines[:1] + header + lines[1:]), encoding="utf-8")
    print(f"\n报告: {out}  (doc {doc_total} · code {code_total})")
    return out
