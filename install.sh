#!/usr/bin/env bash
# knlg 一键安装:建 venv、装依赖、生成 knlg 命令。
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

echo "▶ 创建 venv (.venv)…"
python3 -m venv .venv

echo "▶ 安装 knlg 及依赖(lancedb / jieba / fastembed / mcp …)…"
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -e . -q

echo "▶ 预置 embedding 模型到 .models/(联网时一次)…"
.venv/bin/knlg fetch-model \
  || echo "  ⚠ 未能下载(离线?)—— 可在联网机跑 'knlg fetch-model' 后把 .models/ 拷过来"

echo
echo "✓ 安装完成。"
echo "  命令:$ROOT/.venv/bin/knlg"
echo
echo "  让 knlg 全局可用(可选,需 ~/.local/bin 在 PATH 上):"
echo "    ln -sf \"$ROOT/.venv/bin/knlg\" ~/.local/bin/knlg"
echo
echo "  注册给 Claude Code(检索 MCP,无需再设 PYTHONPATH):"
echo "    claude mcp add knlg -- \"$ROOT/.venv/bin/knlg\" serve --db \$HOME/.knlg/index"
echo
echo "  生成侧另需本机有已登录的 claude CLI。"
