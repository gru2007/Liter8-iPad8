#!/usr/bin/env python3
"""Compile the real consumer with redirected sandbox/identity syscalls.

Exercises mailbox isolation and fail-closed inputs, not iOS sandbox execution.
"""
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="l8-vpn-") as directory:
    work = Path(directory)
    source = work / "probe.c"
    source.write_text(r'''
#include <dlfcn.h>
#include <fcntl.h>
#include <os/log.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static int opened;
static const char *test_prog(void) { return getenv("VPN_PROCESS"); }
static int test_lstat(const char *p, struct stat *s) {
    (void)p; memset(s,0,sizeof(*s));
    if(getenv("VPN_DISABLED")) return -1;
    s->st_mode=S_IFREG | (getenv("VPN_UNSAFE_MARKER") ? 0666 : 0600);
    return 0;
}
static int test_open(const char *p,int flags) {
    opened++;
    const char *expected=getenv("VPN_MAILBOX");
    if(!expected || strcmp(p,expected)) return -1;
    return open(getenv("VPN_FILE"),flags);
}
static int test_fstat(int fd,struct stat *s) {
    int rc=fstat(fd,s); s->st_uid=getenv("VPN_WRONG_OWNER") ? 501 : 0; return rc;
}
static long long consume(const char *token) { return !strcmp(token,"test-token") ? 37 : -1; }
static void *test_dlsym(void *h,const char *s) { (void)h; return strcmp(s,"sandbox_extension_consume") ? NULL : (void *)consume; }
#define getprogname test_prog
#define lstat test_lstat
#define open test_open
#define fstat test_fstat
#define dlsym test_dlsym
#include "l8vpn.c"
int main(void) { printf("%lld %d\n",grant,opened); return 0; }
''')
    binary = work / "probe"
    subprocess.run(["xcrun", "clang", "-Wall", "-Wextra", "-Werror", "-I",
                    str(ROOT / "device/vpnfix"), str(source), "-o", str(binary)], check=True)
    token = work / "token"
    token.write_text("test-token")
    token.chmod(0o640)

    def probe(process, mailbox, **extra):
        env = dict(os.environ, VPN_PROCESS=process, VPN_MAILBOX=mailbox, VPN_FILE=str(token), **extra)
        result = subprocess.run([binary], env=env, text=True, capture_output=True, check=True)
        return tuple(map(int, result.stdout.split()))

    prefix = "/private/var/jb/etc/liter8-vpn/"
    for key, process in (("karing", "karingService"), ("clashmi", "clashmiService")):
        box = prefix + key + ".token"
        assert probe(process, box) == (37, 1)
        assert probe(process, prefix + ("clashmi" if key == "karing" else "karing") + ".token") == (-1, 1)
        assert probe(process, box, VPN_DISABLED="1") == (-1, 0)
        assert probe(process, box, VPN_UNSAFE_MARKER="1") == (-1, 0)
        assert probe(process, box, VPN_WRONG_OWNER="1") == (-1, 1)
        token.chmod(0o666)
        assert probe(process, box) == (-1, 1)
        token.chmod(0o640)
        token.write_text("")
        assert probe(process, box) == (-1, 1)
        token.write_text("test-token")
    assert probe("SpringBoard", prefix + "karing.token") == (-1, 0)
    assert probe("clashmiWidgetExtension", prefix + "clashmi.token") == (-1, 0)
    target = work / "target"
    token.rename(target)
    token.symlink_to(target)
    assert probe("clashmiService", prefix + "clashmi.token") == (-1, 1)
    filters = plistlib.loads((ROOT / "device/vpnfix/l8vpn.plist").read_bytes())
    assert filters == {"Filter": {"Executables": ["karingService", "clashmiService"]}}
    print("PASS: VPN consumer isolation, disabled/nonmatching processes, unsafe/missing/empty/symlink mailboxes")
