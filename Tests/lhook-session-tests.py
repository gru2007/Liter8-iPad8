#!/usr/bin/env python3
"""Compile the real gate/controller and exercise persistent flags on macOS."""
import pathlib
import os
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "device/launchdhook"
with tempfile.TemporaryDirectory(prefix="l8-lhook-session-") as work:
    work = pathlib.Path(work)
    marker = work / "enabled"
    ctl, probe = work / "lhookctl", work / "probe"
    proof = pathlib.Path(str(marker) + ".boot-time")
    flags = ["-Wall", "-Wextra", "-Werror", f'-DLHOOK_ENABLE_PATH="{marker}"',
             f"-DLHOOK_SESSION_OWNER={os.getuid()}", "-I", str(SRC)]
    subprocess.run(["xcrun", "clang", *flags, str(SRC / "lhookctl.c"), "-o", str(ctl)], check=True)
    source = work / "probe.c"
    source.write_text('''
#include <sys/sysctl.h>
#include <sys/time.h>
#include <errno.h>
#include <string.h>
#include <stdlib.h>
static int mode;
static int query(const char *name, void *old, size_t *size, void *new_value, size_t new_size);
#define sysctlbyname query
#include "lhook_session.h"
#undef sysctlbyname
static int query(const char *name, void *old, size_t *size, void *new_value, size_t new_size) {
    if (mode && mode != 7 && !strcmp(name, "kern.bootsessionuuid")) {
        if (mode == 4) { *size = 0; return 0; }
        errno = mode == 2 ? EACCES : mode == 3 ? ENOENT : EPERM;
        return -1;
    }
    if (!strcmp(name, "kern.boottime")) {
        if (mode == 5 || mode == 7) { errno = EPERM; return -1; }
        int rc = sysctlbyname(name, old, size, new_value, new_size);
        if (!rc && mode == 6) ((struct timeval *)old)->tv_sec++;
        return rc;
    }
    return sysctlbyname(name, old, size, new_value, new_size);
}
int main(int argc, char **argv) {
    mode = argc > 1 ? atoi(argv[1]) : 0;
    if (argc > 2) return !lhook_session_publish();
    return !lhook_session_enabled();
}
''')
    subprocess.run(["xcrun", "clang", *flags, str(source), "-o", str(probe)], check=True)

    def enabled(mode=0):
        return subprocess.run([str(probe), str(mode)]).returncode == 0

    assert not enabled(), "absent flag must disable"
    assert not enabled(1), "absent flag must disable sandboxed children too"
    assert subprocess.run([str(probe), "7", "publish"]).returncode != 0
    assert not marker.exists(), "failed publication must not create the enable flag"
    marker.touch()
    assert not enabled(), "legacy empty flag must disable"
    subprocess.run([str(ctl), "enable"], check=True)
    assert enabled(), "controller must authorize current session"
    current = marker.read_bytes()
    assert proof.read_bytes().startswith(current + b"\n")
    assert proof.stat().st_mode & 0o777 == 0o644
    assert enabled(1) and enabled(2), "sandbox EPERM/EACCES must use the current boot proof"
    for mode in (3, 4, 5, 6):
        assert not enabled(mode), "unsupported UUID, malformed UUID reply, unreadable/stale boot time must fail closed"
    original_proof = proof.read_bytes()
    for invalid in (b"", original_proof[:-1], original_proof + b"extra",
                    b"00000000-0000-0000-0000-000000000000" + original_proof[36:]):
        proof.write_bytes(invalid)
        assert not enabled(1), "malformed, truncated or UUID-mismatched proof must disable"
    proof.write_bytes(original_proof)
    proof.chmod(0o666)
    assert not enabled(1), "writable proof must not authorize a sandboxed child"
    proof.chmod(0o644)
    marker.chmod(0o666)
    assert not enabled(1), "writable main flag must not authorize a sandboxed child"
    marker.chmod(0o644)
    proof.unlink()
    assert enabled() and not enabled(1), "legacy flags retain privileged behavior but cannot authorize fallback"
    target = work / "proof-target"
    target.write_bytes(original_proof)
    proof.symlink_to(target)
    assert not enabled(1), "symlink proof must not authorize"
    proof.unlink()
    proof.write_bytes(original_proof)
    assert len(current) == 36 and marker.stat().st_mode & 0o777 == 0o644
    marker.write_bytes(current + b"\n")
    assert enabled() and enabled(1), "sysctl redirection newline must be accepted"
    for invalid in [b"invalid", current + b"garbage", b"00000000-0000-0000-0000-000000000000", bytes(64)]:
        marker.write_bytes(invalid)
        assert not enabled(), "old boot or malformed flag must disable"
        assert not enabled(1), "fallback must reject the same stale or malformed flag"
    subprocess.run([str(ctl), "enable"], check=True)
    assert enabled()
    subprocess.run([str(ctl), "disable"], check=True)
    assert not marker.exists() and not proof.exists() and not enabled() and not enabled(1)
    subprocess.run([str(ctl), "disable"], check=True)
    print("PASS: session flags and sandbox-denied UUID fallback; stale/malformed/unsafe proofs fail closed; enable/disable")
