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

python3 - "$OUT_DIR" "$PLUGIN_DIR_NAME" "$ZIP_PATH" <<'PY'
import os, sys, zipfile
out_dir, folder, zip_path = sys.argv[1], sys.argv[2], sys.argv[3]
base = os.path.join(out_dir, folder)
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, _, files in os.walk(base):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, out_dir)
            zf.write(full, rel)
print(f"Packaged {zip_path} ({os.path.getsize(zip_path)} bytes)")
PY
