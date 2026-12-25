from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL_SCRIPT = os.path.join(ROOT, "scripts", "install-bc250.sh")


def _write_executable(path: str, content: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class InstallScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.repo = os.path.join(self.base, "repo")
        self.bin_dir = os.path.join(self.base, "bin")
        self.user_home = os.path.join(self.base, "user_home")
        self.root_home = os.path.join(self.base, "root_home")
        self.remote_tmp = os.path.join(self.base, "remote_tmp")
        self.log_file = os.path.join(self.base, "calls.log")

        for d in (
            os.path.join(self.repo, "scripts"),
            os.path.join(self.repo, "out"),
            self.bin_dir,
            os.path.join(self.user_home, "homebrew", "plugins", "EliteForge"),
            self.root_home,
            self.remote_tmp,
        ):
            os.makedirs(d, exist_ok=True)

        shutil.copy2(INSTALL_SCRIPT, os.path.join(self.repo, "scripts", "install-bc250.sh"))

        with open(
            os.path.join(self.user_home, "homebrew", "plugins", "EliteForge", "marker.txt"),
            "w",
            encoding="utf-8",
        ) as f:
            f.write("old-version")

        _write_executable(
            os.path.join(self.repo, "scripts", "package-zip.sh"),
            """#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ZIP_PATH="$ROOT/out/decky-eliteforge.zip"
python3 - "$ZIP_PATH" "${STUB_ZIP_MODE:-valid}" <<'PY'
import sys, zipfile
zip_path, mode = sys.argv[1], sys.argv[2]
if mode == "corrupt":
    with open(zip_path, "wb") as f:
        f.write(b"not a valid zip archive")
elif mode == "missing_files":
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("WrongFolder/readme.txt", "incomplete")
else:
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("EliteForge/plugin.json", '{"name":"EliteForge"}')
        zf.writestr("EliteForge/main.py", "class Plugin: pass\\n")
        zf.writestr("EliteForge/dist/index.js", "export default {};\\n")
        zf.writestr("EliteForge/marker.txt", "new-version")
PY
""",
        )

        _write_executable(
            os.path.join(self.bin_dir, "scp"),
            """#!/usr/bin/env bash
set -euo pipefail
echo "scp $*" >> "$STUB_LOG"
if [ "${STUB_SCP_FAIL:-0}" = "1" ]; then
  echo "scp: connection refused" >&2
  exit 1
fi
src="$1"
dest="${2#*:}"
mapped="${dest/#\\/tmp\\//$STUB_REMOTE_TMP/}"
cp "$src" "$mapped"
""",
        )

        _write_executable(
            os.path.join(self.bin_dir, "ssh"),
            """#!/usr/bin/env bash
set -euo pipefail
echo "ssh $*" >> "$STUB_LOG"
while [ "$#" -gt 0 ]; do
  case "$1" in
    -t) shift ;;
    *) break ;;
  esac
done
target="$1"
shift
cmd="$*"
mapped_cmd="${cmd//\\/tmp\\//$STUB_REMOTE_TMP/}"
HOME="$STUB_USER_HOME" bash -c "$mapped_cmd"
""",
        )

        _write_executable(
            os.path.join(self.bin_dir, "sudo"),
            """#!/usr/bin/env bash
set -euo pipefail
echo "sudo $*" >> "$STUB_LOG"
export HOME="$STUB_ROOT_HOME"
if [ "${1:-}" = "chown" ]; then
  shift
  while [ "$#" -gt 0 ] && [[ "$1" == -* ]]; do shift; done
  shift
  for p in "$@"; do
    if [ ! -e "$p" ]; then
      echo "chown: cannot access '$p': No such file or directory" >&2
      exit 1
    fi
  done
  exit 0
fi
exec "$@"
""",
        )

        _write_executable(
            os.path.join(self.bin_dir, "systemctl"),
            """#!/usr/bin/env bash
set -euo pipefail
echo "systemctl $*" >> "$STUB_LOG"
if [ "${1:-}" = "is-active" ]; then
  echo "active"
fi
""",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run_install(self, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PATH"] = f"{self.bin_dir}:{env.get('PATH', '')}"
        env["STUB_USER_HOME"] = self.user_home
        env["STUB_ROOT_HOME"] = self.root_home
        env["STUB_REMOTE_TMP"] = self.remote_tmp
        env["STUB_LOG"] = self.log_file
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["bash", os.path.join(self.repo, "scripts", "install-bc250.sh"), "FAKEHOST"],
            env=env,
            capture_output=True,
            text=True,
        )

    def _read_marker(self) -> str | None:
        path = os.path.join(self.user_home, "homebrew", "plugins", "EliteForge", "marker.txt")
        if not os.path.isfile(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def test_upgrade_installs_into_user_home_under_sudo_env_reset(self) -> None:
        res = self._run_install()
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertEqual(self._read_marker(), "new-version")
        self.assertFalse(os.path.exists(os.path.join(self.root_home, "homebrew")))
        self.assertEqual(os.listdir(self.remote_tmp), [])
        plugins_entries = os.listdir(os.path.join(self.user_home, "homebrew", "plugins"))
        self.assertEqual(plugins_entries, ["EliteForge"])
        with open(self.log_file, "r", encoding="utf-8") as f:
            log = f.read()
        self.assertIn("systemctl restart plugin_loader", log)
        self.assertIn("systemctl is-active plugin_loader", log)

    def test_failed_scp_preserves_old_plugin(self) -> None:
        res = self._run_install({"STUB_SCP_FAIL": "1"})
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(self._read_marker(), "old-version")

    def test_corrupt_zip_preserves_old_plugin(self) -> None:
        res = self._run_install({"STUB_ZIP_MODE": "corrupt"})
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(self._read_marker(), "old-version")
        self.assertEqual(os.listdir(self.remote_tmp), [])
        plugins_entries = os.listdir(os.path.join(self.user_home, "homebrew", "plugins"))
        self.assertEqual(plugins_entries, ["EliteForge"])

    def test_incomplete_zip_preserves_old_plugin(self) -> None:
        res = self._run_install({"STUB_ZIP_MODE": "missing_files"})
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(self._read_marker(), "old-version")
        self.assertEqual(os.listdir(self.remote_tmp), [])
        plugins_entries = os.listdir(os.path.join(self.user_home, "homebrew", "plugins"))
        self.assertEqual(plugins_entries, ["EliteForge"])

    def test_fresh_install_creates_plugins_dir(self) -> None:
        shutil.rmtree(os.path.join(self.user_home, "homebrew"))
        res = self._run_install()
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertEqual(self._read_marker(), "new-version")
        self.assertFalse(os.path.exists(os.path.join(self.root_home, "homebrew")))


if __name__ == "__main__":
    unittest.main()
