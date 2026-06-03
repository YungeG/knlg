#!/usr/bin/env bash
# knlg 离线打包:把 代码 + 提示模板 + embedding 模型 打成一个可迁移 tar 包。
# 内网/离线机:解压 → ./install.sh(走内部 pip 镜像;.models/ 已随包,不再下载)。
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
NAME="$(basename "$ROOT")"
VER="$(grep -m1 '^version' pyproject.toml | sed 's/.*"\(.*\)".*/\1/')"
STAMP="$(date +%Y%m%d)"
mkdir -p dist
OUT="$ROOT/dist/knlg-offline-${VER}-${STAMP}.tar.gz"

# 校验模型已预置(否则离线机建不了索引/做不了语义检索)
if [ ! -d .models ] || [ -z "$(ls -A .models 2>/dev/null)" ]; then
  echo "✗ .models/ 为空 —— 先在联网机跑 'knlg fetch-model' 抓下模型再打包。" >&2
  exit 1
fi

echo "▶ 打包 $NAME(代码 + docs-gen + .models[$(du -sh .models | cut -f1)])…"
tar czf "$OUT" \
  --exclude="$NAME/.venv" \
  --exclude="$NAME/.knlg" \
  --exclude="$NAME/dist" \
  --exclude="$NAME/data" \
  --exclude="$NAME/.git" \
  --exclude='*.pyc' \
  --exclude='*.egg-info' \
  --exclude='__pycache__' \
  -C "$ROOT/.." "$NAME"

echo
echo "✓ 离线包:$OUT  ($(du -h "$OUT" | cut -f1))"
echo
echo "  内网三步装:"
echo "    tar xzf $(basename "$OUT") && cd $NAME"
echo "    ./install.sh                       # 走内部 pip 镜像;.models/ 已带,不再下载"
echo "    knlg index <各项目>/.knlg/docs      # 重建索引,再注册 MCP"
