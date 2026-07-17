#!/bin/bash
# build_submission.sh — Kaggle 提出用 tar.gz を生成
#
# submission.tar.gz の内容:
#   main.py, deck_io.py, evaluate.py, cards.py,
#   search_util.py, greedy.py, turn_search.py,
#   belief.py, pimc.py, deck.csv
#
# 注意: import はフラット構造（agent.xxx ではなく xxx）

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="$PROJECT_DIR/build"
AGENT_DIR="$PROJECT_DIR/agent"
OUTPUT="$PROJECT_DIR/submission.tar.gz"

echo "=== Building submission ==="

# ビルドディレクトリをクリーン
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR/agent"

# agent/*.py をコピー
echo "Copying agent modules..."
for f in "$AGENT_DIR"/*.py "$AGENT_DIR"/*.csv; do
    if [ -f "$f" ]; then
        cp "$f" "$BUILD_DIR/agent/"
        echo "  $(basename "$f")"
    fi
done

# フラットな提出用ディレクトリも作成
mkdir -p "$BUILD_DIR/flat"
for f in "$BUILD_DIR/agent"/*.py "$BUILD_DIR/agent"/*.csv; do
    if [ -f "$f" ]; then
        cp "$f" "$BUILD_DIR/flat/"
    fi
done

# フラット版の import を修正（agent.xxx → xxx）
echo "Fixing imports for flat submission..."
for f in "$BUILD_DIR/flat"/*.py; do
    sed -i 's/from agent\./from /g' "$f"
    sed -i 's/import agent\./import /g' "$f"
    sed -i "s/'agent\./'/g" "$f"
done

# priors ディレクトリがあればコピー
if [ -d "$AGENT_DIR/priors" ]; then
    cp -r "$AGENT_DIR/priors" "$BUILD_DIR/flat/"
    echo "  priors/ (copied)"
fi

# tar.gz にパッケージ
echo "Packaging submission.tar.gz..."
cd "$BUILD_DIR/flat"
tar czf "$OUTPUT" .

echo ""
echo "=== Done: $OUTPUT ==="
echo "Contents:"
tar tzf "$OUTPUT" | head -20
echo "  ..."
