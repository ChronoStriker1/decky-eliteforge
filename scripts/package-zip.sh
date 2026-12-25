#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PLUGIN_DIR_NAME="EliteForge"
OUT_DIR="$ROOT/out"
STAGE="$OUT_DIR/$PLUGIN_DIR_NAME"
ZIP_PATH="$OUT_DIR/decky-eliteforge.zip"

rm -rf "$STAGE" "$ZIP_PATH"
mkdir -p "$STAGE"

# Ensure frontend is freshly built
pnpm run build

cp "$ROOT/plugin.json" "$STAGE/"
cp "$ROOT/package.json" "$STAGE/"
cp "$ROOT/main.py" "$STAGE/"
cp "$ROOT/LICENSE" "$STAGE/"
cp "$ROOT/README.md" "$STAGE/"
cp -R "$ROOT/dist" "$STAGE/dist"
cp -R "$ROOT/py_modules" "$STAGE/py_modules"

# Clean any Python caches from the package
find "$STAGE" -type d -name "__pycache__" -exec rm -rf {} +
find "$STAGE" -type f -name "*.pyc" -delete

(cd "$OUT_DIR" && python3 -m zipfile -c "$ZIP_PATH" "$PLUGIN_DIR_NAME")
echo "Packaged $ZIP_PATH ($(wc -c < "$ZIP_PATH" | tr -d ' ') bytes)"
