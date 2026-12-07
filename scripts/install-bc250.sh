#!/usr/bin/env bash
# Deploy EliteForge directly to a BC-250 / SteamOS / CachyOS host over SSH.
# Usage: scripts/install-bc250.sh [ssh-target]
# Example: scripts/install-bc250.sh BC250
set -euo pipefail

TARGET="${1:-BC250}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

bash "$ROOT/scripts/package-zip.sh"

ZIP_PATH="$ROOT/out/decky-eliteforge.zip"
REMOTE_TMP="/tmp/decky-eliteforge.zip"

echo "Copying $ZIP_PATH to $TARGET:$REMOTE_TMP ..."
scp "$ZIP_PATH" "$TARGET:$REMOTE_TMP"

echo "Installing into ~/homebrew/plugins/EliteForge on $TARGET (requires sudo) ..."
ssh -t "$TARGET" "set -euo pipefail
  sudo rm -rf ~/homebrew/plugins/EliteForge
  sudo python3 -c 'import zipfile, os; zipfile.ZipFile(\"$REMOTE_TMP\").extractall(os.path.expanduser(\"~/homebrew/plugins\"))'
  sudo chown -R root:root ~/homebrew/plugins/EliteForge
  rm -f \"$REMOTE_TMP\"
  sudo systemctl restart plugin_loader
  systemctl is-active plugin_loader
"
echo "Done! Open the Decky Quick Access Menu on $TARGET and select EliteForge."
