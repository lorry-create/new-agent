#!/usr/bin/env bash
set -e

# ── 全链路产品迭代决策 Agent 启动脚本 ──────────────────────────────────────
echo "🤖 产品迭代决策 Agent 启动中..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# 检查 .env
if [ ! -f .env ]; then
  if [ -f .env.example ]; then
    echo "⚠  未找到 .env，请先配置 API Key:"
    echo "   cp .env.example .env && vim .env"
    exit 1
  fi
fi

# 加载环境变量
export $(grep -v '^#' .env | xargs) 2>/dev/null || true

if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo "❌ ANTHROPIC_API_KEY 未设置，请检查 .env 文件"
  exit 1
fi

# 安装依赖
if ! python -c "import fastapi" 2>/dev/null; then
  echo "📦 安装依赖..."
  pip install -r requirements.txt -q
fi

echo "✅ 环境就绪"
echo "🌐 访问地址: http://localhost:8000"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

python main.py
