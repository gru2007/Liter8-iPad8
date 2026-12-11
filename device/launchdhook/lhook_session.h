#ifndef LITER8_LHOOK_SESSION_H
#define LITER8_LHOOK_SESSION_H
#include <sys/sysctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>

#ifndef LHOOK_ENABLE_PATH
#define LHOOK_ENABLE_PATH "/var/jb/.lhook_enabled"
#endif
#ifndef LHOOK_SESSION_OWNER
#define LHOOK_SESSION_OWNER 0
#endif
#define LHOOK_BOOT_TIME_PATH LHOOK_ENABLE_PATH ".boot-time"

/* A persistent empty flag is unsafe at early boot. Bind permission to the
 * kernel's boot-session UUID, not wall time, PID reuse or a persisted boolean.
 * Unsupported sysctl, unreadable, malformed and previous-boot flags fail closed.
 * No Foundation, heap allocation or stateful lock in launchd's spawn path. */
static inline int lhook_boot_id(char out[64]) {
    size_t size = 64;
    if (sysctlbyname("kern.bootsessionuuid", out, &size, NULL, 0) ||
        size == 0 || size > 64) return 0;
    out[63] = '\0';
    return strlen(out) == 36;
}

/* App sandboxes on iPad11,6/23H128 deny kern.bootsessionuuid, even after
 * the rootless read grant was consumed. kern.boottime is a separate, readable
 * kernel query. A privileged publisher records it together with the UUID;
 * the fallback requires BOTH that exact UUID flag and this boot's timeval.
 * No inherited environment value or file timestamp authorizes injection.
 * A changed system clock can invalidate this proof: fail closed and re-enable.
 * Keep the 36-byte main flag compatible with an already-running launchd hook. */
static inline int lhook_boot_time_proof(const char *boot, char out[128]) {
    struct timeval time = {0};
    size_t size = sizeof time;
    if (sysctlbyname("kern.boottime", &time, &size, NULL, 0) ||
        size != sizeof time || time.tv_sec <= 0 ||
        time.tv_usec < 0 || time.tv_usec >= 1000000) return 0;
    int n = snprintf(out, 128, "%s\n%lld %ld\n", boot,
                     (long long)time.tv_sec, (long)time.tv_usec);
    return n > 0 && n < 128 ? n : 0;
}

static inline int lhook_session_enabled(void) {
    char current[64] = {0}, stored[64] = {0};
    errno = 0;
    int have_uuid = lhook_boot_id(current);
    int uuid_error = errno;
    if (!have_uuid && uuid_error != EPERM && uuid_error != EACCES) return 0;
    int fd = open(LHOOK_ENABLE_PATH, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) return 0;
    struct stat flag = {0};
    int trusted = fstat(fd, &flag) == 0 && S_ISREG(flag.st_mode) &&
        flag.st_uid == (uid_t)LHOOK_SESSION_OWNER && !(flag.st_mode & 0022);
    ssize_t n = read(fd, stored, sizeof(stored));
    close(fd);
    if (n != 36 && !(n == 37 && stored[36] == '\n')) return 0;
    stored[36] = '\0';
    if (have_uuid) return !strcmp(current, stored);
    if (!trusted) return 0;
    char expected[128], proof[128];
    int length = lhook_boot_time_proof(stored, expected);
    if (!length) return 0;
    fd = open(LHOOK_BOOT_TIME_PATH, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) return 0;
    struct stat st = {0};
    trusted = fstat(fd, &st) == 0 && S_ISREG(st.st_mode) &&
        st.st_uid == (uid_t)LHOOK_SESSION_OWNER && !(st.st_mode & 0022);
    n = read(fd, proof, sizeof proof);
    close(fd);
    return trusted && n == length && !memcmp(proof, expected, (size_t)length);
}

static inline int lhook_publish_file(const char *path, const char *bytes, size_t length) {
    char temporary[1024];
    int n = snprintf(temporary, sizeof temporary, "%s.XXXXXX", path);
    if (n < 0 || (size_t)n >= sizeof temporary) return 0;
    int fd = mkstemp(temporary);
    if (fd < 0) return 0;
    int ok = fchmod(fd, 0644) == 0 && write(fd, bytes, length) == (ssize_t)length && fsync(fd) == 0;
    if (close(fd)) ok = 0;
    if (ok && rename(temporary, path) == 0) return 1;
    unlink(temporary);
    return 0;
}

static inline int lhook_session_publish(void) {
    char boot[64] = {0}, proof[128];
    if (!lhook_boot_id(boot)) return 0;
    int length = lhook_boot_time_proof(boot, proof);
    /* Publish the proof first: interrupted creation must never arm a missing
     * main flag. Disable removes that main flag, invalidating both readers. */
    return length && lhook_publish_file(LHOOK_BOOT_TIME_PATH, proof, (size_t)length) &&
        lhook_publish_file(LHOOK_ENABLE_PATH, boot, 36);
}
#endif
