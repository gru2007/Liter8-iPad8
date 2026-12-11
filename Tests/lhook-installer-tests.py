#!/usr/bin/env python3
"""Exercise the SSHRD hook installer against local, isolated mount stand-ins."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="l8-hook-installer-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        hook = self.root / "device/launchdhook"
        boot = self.root / "device/boothelper"
        tools = self.root / "tools"
        for path in (hook, boot, tools, self.root / "device/payload",
                     self.root / "mnt1/sbin", self.root / "mnt1/usr/lib",
                     self.root / "mnt1/usr/local/bin", self.root / "mnt2/jb/usr/bin"):
            path.mkdir(parents=True, exist_ok=True)
        self.script = hook / "install-sshrd.sh"
        shutil.copy2(ROOT / "device/launchdhook/install-sshrd.sh", self.script)
        (hook / "build.sh").write_text("printf hook-new > lhook.dylib\nprintf ctl-new > lhookctl\n")
        (boot / "build.sh").write_text('printf boot-new > "$(dirname "$0")/l8boot"\n')
        (self.root / "device/payload/launchd.hooked").write_text("launchd")
        self.paths = {"hook": self.root / "mnt1/usr/lib/lhook",
                      "ctl": self.root / "mnt2/jb/usr/bin/lhookctl",
                      "boot": self.root / "mnt1/usr/local/bin/l8boot"}
        (self.root / "mnt1/sbin/launchd").write_text("launchd")
        for name, path in self.paths.items():
            path.write_text(name + "-old")
        ssh = tools / "sshdev"
        ssh.write_text('''#!/usr/bin/env python3
import os, pathlib, subprocess, sys
root = pathlib.Path(__file__).resolve().parents[1]
original = sys.argv[1]
command = original.replace('/mnt1', str(root / 'mnt1')).replace('/mnt2', str(root / 'mnt2'))
result = subprocess.run(command, shell=True)
if result.returncode == 0 and os.environ.get('CORRUPT_STAGE') and 'cat > /mnt1/usr/local/bin/l8boot.session-new' in original:
    (root / 'mnt1/usr/local/bin/l8boot.session-new').write_bytes(b'corrupt')
sys.exit(result.returncode)
''')
        ssh.chmod(0o755)
        otool = tools / "otool"
        otool.write_text("#!/bin/sh\nprintf 'cmd LC_LOAD_WEAK_DYLIB\\ncmdsize 40\\nname /usr/lib/lhook (offset 24)\\n'\n")
        otool.chmod(0o755)
        self.env = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ["PATH"])

    def install(self):
        return subprocess.run(["sh", str(self.script)], env=self.env, text=True, capture_output=True)

    def test_installs_and_verifies_existing_helper_without_touching_enable_state(self):
        marker = self.root / "mnt2/jb/.lhook_enabled"
        marker.write_bytes(b"existing-session")
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name, path in self.paths.items():
            self.assertEqual(path.read_text(), name + "-new")
            self.assertEqual(Path(str(path) + ".before-session-guard").read_text(), name + "-old")
            self.assertEqual(path.stat().st_mode & 0o777, 0o755)
        self.assertEqual(marker.read_bytes(), b"existing-session")
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(Path(str(self.paths["hook"]) + ".before-session-guard").read_text(), "hook-old")

    def test_does_not_install_an_absent_optional_auto_enable_helper(self):
        self.paths["boot"].unlink()
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.paths["boot"].exists())

    def test_bad_staged_helper_preserves_all_installed_binaries(self):
        self.env["CORRUPT_STAGE"] = "1"
        self.assertNotEqual(self.install().returncode, 0)
        for name, path in self.paths.items():
            self.assertEqual(path.read_text(), name + "-old")

    def test_wrong_launchd_stops_before_backups_or_writes(self):
        (self.root / "mnt1/sbin/launchd").write_text("wrong-launchd")
        self.assertNotEqual(self.install().returncode, 0)
        for name, path in self.paths.items():
            self.assertEqual(path.read_text(), name + "-old")
            self.assertFalse(Path(str(path) + ".before-session-guard").exists())


if __name__ == "__main__":
    unittest.main()
