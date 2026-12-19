#!/bin/bash
# 本地预览 / 构建检查脚本。
# 部署已交给 GitHub Actions（push 到 main 自动构建发布），不再手动 commit docs/。

set -eu
cd "$(dirname "$0")"

case "${1:-serve}" in
  serve)
    echo "🚀 本地预览（含草稿），打开 http://localhost:1313"
    hugo server -D --navigateToChanged
    ;;
  build)
    echo "🔨 生产构建到 public/（仅本地检查，产物不入库）"
    hugo --gc --minify
    echo "✅ 构建完成，产物在 public/。push 到 main 后由 GitHub Actions 自动部署。"
    ;;
  check)
    python3 -B -m unittest discover -s scripts -p 'test_*.py'
    # 单独构建，避免 public/ 中过期的文件掩盖失效链接。
    output=$(mktemp -d)
    trap 'rm -rf "$output"' EXIT
    hugo --gc --minify --panicOnWarning --destination "$output"
    python3 scripts/check_site.py "$output"
    ;;
  *)
    echo "用法: ./build.sh [serve|build|check]"
    echo "  serve  本地预览（默认）"
    echo "  build  生产构建检查"
    echo "  check  在临时目录构建并检查站内链接、订阅和搜索索引"
    exit 1
    ;;
esac
