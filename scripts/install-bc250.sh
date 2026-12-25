#!/usr/bin/env bash
# Deploy EliteForge directly to a BC-250 / SteamOS / CachyOS host over SSH.
# Usage: scripts/install-bc250.sh [ssh-target]
# Example: scripts/install-bc250.sh BC250
set -euo pipefail

TARGET="${1:-BC250}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

bash "$ROOT/scripts/package-zip.sh"

ZIP_PATH="$ROOT/out/decky-eliteforge.zip"
REMOTE_TMP="/tmp/decky-eliteforge-$$.zip"

echo "Copying $ZIP_PATH to $TARGET:$REMOTE_TMP ..."
scp "$ZIP_PATH" "$TARGET:$REMOTE_TMP"

echo "Installing into ~/homebrew/plugins/EliteForge on $TARGET (requires sudo) ..."
REMOTE_SCRIPT='set -euo pipefail
PLUGINS_DIR="$HOME/homebrew/plugins"
TARGET_DIR="$PLUGINS_DIR/EliteForge"
NEW_DIR="$PLUGINS_DIR/.EliteForge.new.$$"
OLD_DIR="$PLUGINS_DIR/.EliteForge.old.$$"
REMOTE_TMP="'"$REMOTE_TMP"'"
CLEANUP_NEW=0
cleanup() {
  if [ "$CLEANUP_NEW" = 1 ]; then
    sudo rm -rf "$NEW_DIR" || true
  fi
  rm -f "$REMOTE_TMP"
}
trap cleanup EXIT
sudo mkdir -p "$PLUGINS_DIR"
sudo rm -rf "$NEW_DIR" "$OLD_DIR"
CLEANUP_NEW=1
sudo mkdir -p "$NEW_DIR"
sudo python3 -m zipfile -e "$REMOTE_TMP" "$NEW_DIR"
sudo test -f "$NEW_DIR/EliteForge/plugin.json"
sudo test -f "$NEW_DIR/EliteForge/main.py"
sudo test -f "$NEW_DIR/EliteForge/dist/index.js"
sudo chown -R root:root "$NEW_DIR/EliteForge"
if sudo test -e "$TARGET_DIR"; then
  sudo mv "$TARGET_DIR" "$OLD_DIR"
fi
if ! sudo mv "$NEW_DIR/EliteForge" "$TARGET_DIR"; then
  if sudo test -e "$OLD_DIR"; then
    sudo mv "$OLD_DIR" "$TARGET_DIR"
  fi
  exit 1
fi
sudo rm -rf "$OLD_DIR" "$NEW_DIR"
CLEANUP_NEW=0
rm -f "$REMOTE_TMP"
sudo systemctl restart plugin_loader
systemctl is-active plugin_loader'
ssh -t "$TARGET" "$REMOTE_SCRIPT"
echo "Done! Open the Decky Quick Access Menu on $TARGET and select EliteForge."
