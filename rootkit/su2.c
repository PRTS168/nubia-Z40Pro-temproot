/*
 * su2 v2 - standard-compatible su client for rootd v5 (temp root).
 *   su -c "cmd"     run cmd as root, stdin/stdout/stderr passthrough, exit code = cmd's
 *   su              interactive shell over the same socket
 *   su -v / -V / -h / -s <shell> / -p -l -m --mount-master / user(0|root) args accepted
 *   caller environment is forwarded to the root shell (export prefix)
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define SOCK_PATH "/data/local/tmp/rootd.sock"
#define VERSION_STR "TMPROOT:2.0"
#define VERSION_CODE "2"
#define DEF_SHELL "/system/bin/sh"

extern char **environ;

static int connect_rootd(void) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un ua;
    if (fd < 0) return -1;
    memset(&ua, 0, sizeof ua);
    ua.sun_family = AF_UNIX;
    strncpy(ua.sun_path, SOCK_PATH, sizeof(ua.sun_path) - 1);
    if (connect(fd, (struct sockaddr *)&ua, sizeof ua) != 0) { close(fd); return -1; }
    /* verify the daemon on the other end is actually root (a non-root hijacker must not receive commands) */
    {
        struct ucred pc;
        socklen_t pl = sizeof pc;
        pc.uid = (uid_t)-1;
        if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &pc, &pl) == 0 && pc.uid != 0) {
            close(fd);
            errno = EACCES;
            return -1;
        }
    }
    return fd;
}

static int write_all(int fd, const void *buf, size_t n) {
    const char *p = buf;
    while (n) {
        ssize_t w = write(fd, p, n);
        if (w < 0) { if (errno == EINTR) continue; return -1; }
        p += w; n -= (size_t)w;
    }
    return 0;
}

static int read_all(int fd, void *buf, size_t n) {
    char *p = buf;
    while (n) {
        ssize_t r = read(fd, p, n);
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        if (r == 0) return -1;
        p += r; n -= (size_t)r;
    }
    return 0;
}

/* ---------- caller environment forwarding ---------- */

static int valid_name(const char *k) {
    if (!k || !*k) return 0;
    if (!(isalpha((unsigned char)k[0]) || k[0] == '_')) return 0;
    for (const char *p = k + 1; *p; p++)
        if (!(isalnum((unsigned char)*p) || *p == '_')) return 0;
    return 1;
}

static int skipped_key(const char *k) {
    static const char *bl[] = {"PWD", "OLDPWD", "SHLVL", "_", "IFS", "RANDOM", "SECONDS", "LINENO", "PPID", NULL};
    for (int i = 0; bl[i]; i++) if (!strcmp(k, bl[i])) return 1;
    return 0;
}

static int priority_key(const char *k) {
    static const char *pk[] = {"PATH", "HOME", "TERM", "TMPDIR", "LD_LIBRARY_PATH", "LD_PRELOAD", "TZ", "LANG",
                               "SHELL", "USER", "LOGNAME", "ANDROID_DATA", "ANDROID_ROOT", "ANDROID_ART_ROOT",
                               "ANDROID_I18N_ROOT", "ANDROID_TZDATA_ROOT", "ANDROID_CONSOLE", "EXTERNAL_STORAGE", NULL};
    for (int i = 0; pk[i]; i++) if (!strcmp(k, pk[i])) return 1;
    return 0;
}

static size_t append_export(char *out, size_t cap, size_t len, const char *entry) {
    const char *eq = strchr(entry, '=');
    if (!eq) return len;
    size_t klen = (size_t)(eq - entry);
    char key[128];
    if (klen == 0 || klen >= sizeof key) return len;
    memcpy(key, entry, klen); key[klen] = 0;
    if (!valid_name(key) || skipped_key(key)) return len;
    const char *v = eq + 1;
    if (strpbrk(v, "\n\r")) return len;
    size_t need = 9 + klen + 3; /* export K=''; + space/newline margin */
    for (const char *p = v; *p; p++) need += (*p == '\'') ? 4 : 1;
    if (len + need + 2 >= cap) return len;
    len += (size_t)snprintf(out + len, cap - len, "export %s='", key);
    for (const char *p = v; *p; p++) {
        if (*p == '\'') { memcpy(out + len, "'\\''", 4); len += 4; }
        else out[len++] = *p;
    }
    out[len++] = '\''; out[len++] = ';'; out[len++] = ' ';
    out[len] = 0;
    return len;
}

static size_t build_env_prefix(char *out, size_t cap) {
    size_t len = 0;
    out[0] = 0;
    if (cap < 32) return 0;
    for (int pass = 0; pass < 2; pass++) {
        for (char **e = environ; e && *e; e++) {
            const char *eq = strchr(*e, '=');
            if (!eq) continue;
            char key[128];
            size_t klen = (size_t)(eq - *e);
            if (klen == 0 || klen >= sizeof key) continue;
            memcpy(key, *e, klen); key[klen] = 0;
            if ((pass == 0) != (priority_key(key) != 0)) continue;
            len = append_export(out, cap, len, *e);
        }
    }
    return len;
}

/* ---------- stdin pump for su -c (EXEC5) ---------- */

static void *stdin_pump(void *arg) {
    int fd = *(int *)arg;
    char buf[4096];
    for (;;) {
        ssize_t n = read(0, buf, sizeof buf);
        if (n < 0) { if (errno == EINTR) continue; break; }
        if (n == 0) break;
        ssize_t off = 0;
        while (off < n) {
            ssize_t w = send(fd, buf + off, (size_t)(n - off), MSG_NOSIGNAL);
            if (w < 0) { if (errno == EINTR) continue; return NULL; }
            off += w;
        }
    }
    shutdown(fd, SHUT_WR);
    return NULL;
}

static int do_exec(int fd, const char *shell, const char *cmd) {
    char hdr[700];
    char combo[8192];
    char envbuff[2600];
    uint8_t type;
    uint32_t len;
    char buf[4096];
    int rc = 1;

    size_t elen = build_env_prefix(envbuff, sizeof envbuff);
    const char *sendcmd = cmd;
    if (elen > 0) {
        size_t cl = strlen(cmd);
        if (elen + cl + 2 < sizeof combo) {
            memcpy(combo, envbuff, elen);
            memcpy(combo + elen, cmd, cl + 1);
            sendcmd = combo;
        }
    }
    snprintf(hdr, sizeof hdr, "__EXEC5__ %s\n", shell);
    if (write_all(fd, hdr, strlen(hdr)) != 0) return 1;
    if (write_all(fd, sendcmd, strlen(sendcmd)) != 0) return 1;
    if (write_all(fd, "\n", 1) != 0) return 1;

    pthread_t th;
    pthread_attr_t at;
    pthread_attr_init(&at);
    pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
    if (pthread_create(&th, &at, stdin_pump, &fd) != 0) shutdown(fd, SHUT_WR);
    pthread_attr_destroy(&at);

    for (;;) {
        if (read_all(fd, &type, 1) != 0) break;
        if (type == 'X') {
            uint32_t code;
            if (read_all(fd, &code, 4) != 0) break;
            rc = (int)ntohl(code) & 0xff;
            break;
        }
        if (type == 'O' || type == 'E' || type == 'S') {
            if (read_all(fd, &len, 4) != 0) break;
            len = ntohl(len);
            if (len > (64u * 1024u * 1024u)) break;
            while (len) {
                size_t chunk = len > sizeof buf ? sizeof buf : len;
                if (read_all(fd, buf, chunk) != 0) return 1;
                if (type == 'O') { fwrite(buf, 1, chunk, stdout); fflush(stdout); }
                else { fwrite(buf, 1, chunk, stderr); fflush(stderr); }
                len -= (uint32_t)chunk;
            }
            continue;
        }
        break; /* unknown frame */
    }
    return rc;
}

static int do_shell(int fd, const char *shell) {
    char hdr[700];
    char envbuff[2600];
    char buf[4096];
    struct pollfd pf[2];
    int stdin_open = 1;

    snprintf(hdr, sizeof hdr, "__SHELL4__ %s\n", shell);
    if (write_all(fd, hdr, strlen(hdr)) != 0) return 1;

    size_t elen = build_env_prefix(envbuff, sizeof envbuff);
    if (elen > 0) {
        if (write_all(fd, envbuff, elen) != 0) return 1;
        if (write_all(fd, "\n", 1) != 0) return 1;
    }

    memset(pf, 0, sizeof pf);
    pf[0].fd = 0; pf[0].events = POLLIN;
    pf[1].fd = fd; pf[1].events = POLLIN;
    for (;;) {
        int r = poll(pf, 2, -1);
        if (r < 0) { if (errno == EINTR) continue; break; }
        if (pf[1].revents & (POLLIN | POLLHUP | POLLERR)) {
            ssize_t n = read(fd, buf, sizeof buf);
            if (n <= 0) break;
            write_all(1, buf, (size_t)n);
        }
        if (stdin_open && (pf[0].revents & (POLLIN | POLLHUP | POLLERR))) {
            ssize_t n = read(0, buf, sizeof buf);
            if (n <= 0) { stdin_open = 0; pf[0].fd = -1; shutdown(fd, SHUT_WR); continue; }
            if (write_all(fd, buf, (size_t)n) != 0) break;
        }
    }
    return 0;
}

static void usage(void) {
    printf("usage: su [options] [-] [user [argument...]]\n"
           "  -c, --command COMMAND   run COMMAND as root\n"
           "  -s, --shell SHELL       use SHELL instead of /system/bin/sh\n"
           "  -v, --version           show version\n"
           "  -V                      show version code\n"
           "  -h, --help              show this help\n");
}

int main(int argc, char **argv) {
    const char *cmd = NULL;
    const char *shell = NULL;
    int i;
    int want_help = 0, want_version = 0, want_vcode = 0;
    char cmdbuf[8192];

    for (i = 1; i < argc; i++) {
        char *a = argv[i];
        if (!strcmp(a, "--")) { i++; break; }
        if (a[0] == '-' && a[1] == 0) continue; /* "-" login flag */
        if (a[0] == '-' && a[1] != 0) {
            if (!strcmp(a, "-c") || !strcmp(a, "--command")) {
                if (++i >= argc) { fprintf(stderr, "su: option requires an argument -- c\n"); return 2; }
                cmd = argv[i]; continue;
            }
            if (!strncmp(a, "--command=", 10)) { cmd = a + 10; continue; }
            if (!strncmp(a, "-c", 2) && a[2]) { cmd = a + 2; continue; }
            if (!strcmp(a, "-s") || !strcmp(a, "--shell")) {
                if (++i >= argc) { fprintf(stderr, "su: option requires an argument -- s\n"); return 2; }
                shell = argv[i]; continue;
            }
            if (!strncmp(a, "--shell=", 8)) { shell = a + 8; continue; }
            if (!strcmp(a, "-v") || !strcmp(a, "--version")) { want_version = 1; continue; }
            if (!strcmp(a, "-V") || !strcmp(a, "--version-code")) { want_vcode = 1; continue; }
            if (!strcmp(a, "-h") || !strcmp(a, "--help")) { want_help = 1; continue; }
            /* accepted and ignored for compatibility */
            if (!strcmp(a, "-p") || !strcmp(a, "-l") || !strcmp(a, "--login") ||
                !strcmp(a, "-m") || !strcmp(a, "-mm") || !strcmp(a, "--mount-master")) continue;
            if (!strcmp(a, "-Z") || !strcmp(a, "--context")) {
                if (++i >= argc) { fprintf(stderr, "su: option requires an argument -- Z\n"); return 2; }
                continue; /* SELinux context ignored (permissive) */
            }
            if (!strncmp(a, "-Z", 2) && a[2]) continue;
            if (!strncmp(a, "--context=", 10)) continue;
            fprintf(stderr, "su: invalid option -- '%s'\n", a);
            usage();
            return 2;
        }
        /* non-option: user name/uid, then command words */
        if (!strcmp(a, "0") || !strcmp(a, "root")) continue;
        break;
    }

    if (want_version) { puts(VERSION_STR); return 0; }
    if (want_vcode) { puts(VERSION_CODE); return 0; }
    if (want_help) { usage(); return 0; }

    if (!cmd && i < argc) {
        /* remaining args are a command: join with spaces */
        size_t off = 0;
        for (; i < argc && off + 1 < sizeof cmdbuf; i++) {
            size_t l = strlen(argv[i]);
            if (off + l + 2 >= sizeof cmdbuf) break;
            if (off) cmdbuf[off++] = ' ';
            memcpy(cmdbuf + off, argv[i], l); off += l;
        }
        cmdbuf[off] = 0;
        if (off) cmd = cmdbuf;
    }

    int fd = connect_rootd();
    if (fd < 0) { fprintf(stderr, "su: rootd not running\n"); return 127; }

    if (cmd) { int rc = do_exec(fd, shell ? shell : DEF_SHELL, cmd); close(fd); return rc; }
    { int rc = do_shell(fd, shell ? shell : DEF_SHELL); close(fd); return rc; }
}