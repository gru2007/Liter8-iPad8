#include "lhook_session.h"
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <sys/stat.h>

int main(int argc, char **argv) {
    if (argc != 2) goto usage;
    if (!strcmp(argv[1], "status")) {
        puts(lhook_session_enabled() ? "enabled for this boot" : "disabled for this boot");
        return 0;
    }
    if (!strcmp(argv[1], "disable")) {
        if (unlink(LHOOK_ENABLE_PATH) && errno != ENOENT) { perror("disable"); return 1; }
        if (unlink(LHOOK_BOOT_TIME_PATH) && errno != ENOENT) { perror("disable proof"); return 1; }
        puts("disabled for future spawns; already loaded tweaks remain until their process exits");
        return 0;
    }
    if (!strcmp(argv[1], "enable")) {
        if (lhook_session_publish()) {
            puts("enabled for this boot only; reboot will disable injection");
            return 0;
        }
        fputs("could not publish boot-session flag\n", stderr);
        return 1;
    }
usage:
    fputs("usage: lhookctl enable|disable|status\n", stderr);
    return 2;
}
