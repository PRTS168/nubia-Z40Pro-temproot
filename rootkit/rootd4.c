/*
 * rootd v5 - temp-root command daemon.
 *  - v3 compat: line protocol (cmd\n -> output + __DONE__ rc), __SHELL__, ADMIN LIST/GRANT/REVOKE/REQUESTS/CLEARREQUESTS/WHOAMI
 *  - v4 framed protocol (used by su2):
 *       client: "__EXEC4__ <shell>\n" then "<cmd>\n"
 *       server: frames: 'O' + u32be len + bytes (stdout+stderr merged)
 *                       'E' + u32be len + bytes (error text)
 *                       'X' + u32be rc  (exit status)
 *       client: "__SHELL4__ <shell>\n" -> raw bidirectional shell on the socket
 *  - v5:
 *       "__EXEC5__ <shell>\n" + cmd + raw stdin bytes (client shutdowns write side for EOF);
 *       output framed like v4. Child runs in its own process group.
 *  - child creds normalised: setgroups(0) setgid(0) setuid(0); default signal dispositions restored
 *  - on start: if /system/bin/su missing, run /data/local/tmp/suinject.sh
 *  - singleton lock: /data/local/tmp/rootd.lock
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define SOCK_PATH   "/data/local/tmp/rootd.sock"
#define ALLOW_PATH  "/data/local/tmp/rootd.allow"
#define ADMIN_PATH  "/data/local/tmp/rootd.admin"
#define REQ_PATH    "/data/local/tmp/rootd.requests"
#define DENY_PATH   "/data/local/tmp/rootd.deny"
#define META_LOCK   "/data/local/tmp/rootd.meta.lock"
#define ACCESS_LOG  "/data/local/tmp/rootd.access.log"
#define DEBUG_FLAG  "/data/local/tmp/rootd.debug"
#define MAXCMD 8192
#define DEF_SHELL "/system/bin/sh"
#define DEF_PATH "/system/bin:/system/xbin:/vendor/bin:/apex/com.android.runtime/bin:/data/local/tmp"

/* ---------- io helpers ---------- */

static int write_all(int fd, const void *buf, size_t n) {
    const char *p = buf;
    while (n) {
        ssize_t w = write(fd, p, n);
        if (w < 0) { if (errno == EINTR) continue; return -1; }
        p += w; n -= (size_t)w;
    }
    return 0;
}

static int send_frame(int cfd, char type, const void *data, size_t len) {
    uint32_t l = htonl((uint32_t)len);
    if (write_all(cfd, &type, 1) != 0) return -1;
    if (write_all(cfd, &l, 4) != 0) return -1;
    if (len && write_all(cfd, data, len) != 0) return -1;
    return 0;
}

static int send_rc(int cfd, int rc) {
    uint32_t l = htonl((uint32_t)rc);
    char t = 'X';
    if (write_all(cfd, &t, 1) != 0) return -1;
    return write_all(cfd, &l, 4);
}

static void child_norm_creds(void) {
    setgroups(0, NULL);
    setgid(0);
    setuid(0);
}

static void reset_child_signals(void) {
    signal(SIGPIPE, SIG_DFL);
    signal(SIGHUP, SIG_DFL);
    signal(SIGCHLD, SIG_DFL);
    signal(SIGINT, SIG_DFL);
    signal(SIGTERM, SIG_DFL);
}

static void setup_child_env(void) {
    if (!getenv("PATH")) setenv("PATH", DEF_PATH, 1);
    if (!getenv("HOME")) setenv("HOME", "/", 1);
    if (!getenv("USER")) setenv("USER", "root", 0);
    if (!getenv("LOGNAME")) setenv("LOGNAME", "root", 0);
}

/* ---------- small lock helper for metadata files ---------- */

static int meta_lock(void) {
    int fd = open(META_LOCK, O_CREAT | O_RDWR, 0600);
    if (fd < 0) return -1;
    if (flock(fd, LOCK_EX) != 0) { close(fd); return -1; }
    return fd;
}

static void meta_unlock(int fd) {
    if (fd >= 0) { flock(fd, LOCK_UN); close(fd); }
}

/* ---------- allow-list helpers ---------- */

static int read_uid_file(const char *path) {
    FILE *f = fopen(path, "r");
    int uid = -1;
    if (!f) return -1;
    if (fscanf(f, "%d", &uid) != 1) uid = -1;
    fclose(f);
    return uid;
}

static int allow_contains(int uid) {
    FILE *f = fopen(ALLOW_PATH, "r");
    char line[512];
    int u;
    if (!f) return 0;
    while (fgets(line, sizeof line, f)) {
        if (sscanf(line, "%d", &u) == 1 && u == uid) { fclose(f); return 1; }
    }
    fclose(f);
    return 0;
}

static void deny_rewrite(int uid, long expire) {
    int lk = meta_lock();
    FILE *in = fopen(DENY_PATH, "r");
    FILE *out = fopen("/data/local/tmp/rootd.deny.new", "w");
    char line[512];
    long now = (long)time(NULL);
    if (out) {
        if (in) {
            while (fgets(line, sizeof line, in)) {
                int u; long e;
                if (sscanf(line, "%d %ld", &u, &e) == 2 && u != uid && e > now) fprintf(out, "%d %ld\n", u, e);
            }
        }
        if (expire > now) fprintf(out, "%d %ld\n", uid, expire);
        fclose(out);
        rename("/data/local/tmp/rootd.deny.new", DENY_PATH);
        chmod(DENY_PATH, 0644);
    }
    if (in) fclose(in);
    meta_unlock(lk);
}

static void allow_add(int uid, const char *name) {
    deny_rewrite(uid, 0);
    int lk = meta_lock();
    FILE *in = fopen(ALLOW_PATH, "r");
    char line[512];
    FILE *out = fopen("/data/local/tmp/rootd.allow.new", "w");
    if (out) {
        if (in) {
            while (fgets(line, sizeof line, in)) {
                int u;
                if (sscanf(line, "%d", &u) == 1 && u == uid) continue;
                fputs(line, out);
            }
        }
        fprintf(out, "%d %s\n", uid, name ? name : "-");
        fclose(out);
        rename("/data/local/tmp/rootd.allow.new", ALLOW_PATH);
        chmod(ALLOW_PATH, 0644);
    }
    if (in) fclose(in);
    meta_unlock(lk);
}

static void allow_del(int uid) {
    int lk = meta_lock();
    FILE *in = fopen(ALLOW_PATH, "r");
    char line[512];
    FILE *out = fopen("/data/local/tmp/rootd.allow.new", "w");
    if (out) {
        if (in) {
            while (fgets(line, sizeof line, in)) {
                int u;
                if (sscanf(line, "%d", &u) == 1 && u == uid) continue;
                fputs(line, out);
            }
        }
        fclose(out);
        rename("/data/local/tmp/rootd.allow.new", ALLOW_PATH);
        chmod(ALLOW_PATH, 0644);
    }
    if (in) fclose(in);
    meta_unlock(lk);
}

static void log_request(int uid) {
    int lk = meta_lock();
    struct stat st;
    if (stat(REQ_PATH, &st) == 0 && st.st_size > 65536) unlink(REQ_PATH);
    FILE *f = fopen(REQ_PATH, "a");
    if (f) {
        fprintf(f, "%d %ld\n", uid, (long)time(NULL));
        fclose(f);
        chmod(REQ_PATH, 0644);
    }
    meta_unlock(lk);
}

static void cat_file(int cfd, const char *path) {
    FILE *f = fopen(path, "r");
    char buf[1024];
    if (f) {
        while (fgets(buf, sizeof buf, f)) dprintf(cfd, "%s", buf);
        fclose(f);
    }
    dprintf(cfd, "__DONE__ 0\n");
}

/* ---------- command execution (legacy line mode) ---------- */

static void run_stream(int cfd, const char *cmd, int mark) {
    int pfd[2];
    pid_t pid;
    char buf[4096];
    ssize_t n;
    int rc = 0;

    if (pipe(pfd) != 0) {
        if (mark) dprintf(cfd, "pipe failed: %s\n__DONE__ 127\n", strerror(errno));
        return;
    }
    pid = fork();
    if (pid < 0) {
        if (mark) dprintf(cfd, "fork failed: %s\n__DONE__ 127\n", strerror(errno));
        close(pfd[0]); close(pfd[1]);
        return;
    }
    if (pid == 0) {
        reset_child_signals();
        child_norm_creds();
        setup_child_env();
        setenv("TERM", "dumb", 1);
        dup2(pfd[1], 1);
        dup2(pfd[1], 2);
        close(pfd[0]); close(pfd[1]); close(cfd);
        execl("/system/bin/sh", "sh", "-c", cmd, (char *)NULL);
        _exit(127);
    }
    close(pfd[1]);
    while ((n = read(pfd[0], buf, sizeof buf)) > 0) {
        ssize_t off = 0;
        while (off < n) {
            ssize_t w = write(cfd, buf + off, (size_t)(n - off));
            if (w <= 0) break;
            off += w;
        }
    }
    close(pfd[0]);
    if (waitpid(pid, &rc, 0) == pid && WIFEXITED(rc)) rc = WEXITSTATUS(rc);
    else rc = 128;
    if (mark) dprintf(cfd, "\n__DONE__ %d\n", rc);
}

/* ---------- command execution (v4 framed) ---------- */

static void run_exec4(int cfd, const char *shell, const char *cmd) {
    int pfd[2];
    pid_t pid;
    char buf[4096];
    ssize_t n;
    int st = 0, rc = -1, reaped = 0;

    if (pipe(pfd) != 0) {
        const char *e = "pipe failed\n";
        send_frame(cfd, 'E', e, strlen(e));
        send_rc(cfd, 127);
        return;
    }
    pid = fork();
    if (pid < 0) {
        const char *e = "fork failed\n";
        send_frame(cfd, 'E', e, strlen(e));
        send_rc(cfd, 127);
        close(pfd[0]); close(pfd[1]);
        return;
    }
    if (pid == 0) {
        reset_child_signals();
        child_norm_creds();
        setup_child_env();
        dup2(pfd[1], 1);
        dup2(pfd[1], 2);
        close(pfd[0]); close(pfd[1]); close(cfd);
        execlp(shell, "sh", "-c", cmd, (char *)NULL);
        { const char *e = "exec shell failed\n"; ssize_t w = write(2, e, strlen(e)); (void)w; }
        _exit(127);
    }
    close(pfd[1]);
    fcntl(pfd[0], F_SETFL, fcntl(pfd[0], F_GETFL) | O_NONBLOCK);
    for (;;) {
        struct pollfd pf = { pfd[0], POLLIN, 0 };
        int pr = poll(&pf, 1, 100);
        if (pr > 0 && (pf.revents & (POLLIN | POLLHUP | POLLERR))) {
            n = read(pfd[0], buf, sizeof buf);
            if (n > 0) {
                if (send_frame(cfd, 'O', buf, (size_t)n) != 0) {
                    /* client gone: nobody is waiting for the result */
                    kill(pid, SIGKILL);
                    reaped = 1;
                    waitpid(pid, &st, 0);
                    rc = 137;
                    break;
                }
                continue;
            }
            if (n == 0) break; /* all writers closed */
            if (errno != EAGAIN && errno != EINTR) break;
        }
        if (!reaped && waitpid(pid, &st, WNOHANG) == pid) {
            reaped = 1;
            /* direct child finished: flush whatever is left in the pipe, then stop */
            for (;;) {
                n = read(pfd[0], buf, sizeof buf);
                if (n > 0) { if (send_frame(cfd, 'O', buf, (size_t)n) != 0) break; }
                else break;
            }
            break;
        }
    }
    close(pfd[0]);
    if (!reaped) {
        if (waitpid(pid, &st, 0) != pid) { rc = 128; }
    }
    if (rc < 0) {
        if (WIFEXITED(st)) rc = WEXITSTATUS(st);
        else if (WIFSIGNALED(st)) rc = 128 + WTERMSIG(st);
        else rc = 128;
    }
    send_rc(cfd, rc);
}

/* v5: separate stdout ('O') / stderr ('S') frames, raw stdin relayed from cfd until client shuts down its write side */
static void run_exec5(int cfd, const char *shell, const char *cmd) {
    int in[2], po[2], pe[2];
    pid_t pid;
    char buf[4096];
    int in_open = 1, o_open = 1, e_open = 1, reaped = 0, client_dead = 0;
    int st = 0, rc = -1;

    if (pipe(in) != 0 || pipe(po) != 0 || pipe(pe) != 0) {
        const char *e = "pipe failed\n";
        send_frame(cfd, 'E', e, strlen(e));
        send_rc(cfd, 127);
        return;
    }
    pid = fork();
    if (pid < 0) {
        const char *e = "fork failed\n";
        send_frame(cfd, 'E', e, strlen(e));
        send_rc(cfd, 127);
        close(in[0]); close(in[1]); close(po[0]); close(po[1]); close(pe[0]); close(pe[1]);
        return;
    }
    if (pid == 0) {
        reset_child_signals();
        child_norm_creds();
        setup_child_env();
        dup2(in[0], 0); dup2(po[1], 1); dup2(pe[1], 2);
        close(in[0]); close(in[1]); close(po[0]); close(po[1]); close(pe[0]); close(pe[1]); close(cfd);
        execlp(shell, "sh", "-c", cmd, (char *)NULL);
        { const char *e = "exec shell failed\n"; ssize_t w = write(2, e, strlen(e)); (void)w; }
        _exit(127);
    }
    close(in[0]); close(po[1]); close(pe[1]);
    fcntl(po[0], F_SETFL, fcntl(po[0], F_GETFL) | O_NONBLOCK);
    fcntl(pe[0], F_SETFL, fcntl(pe[0], F_GETFL) | O_NONBLOCK);
    while (o_open || e_open) {
        struct pollfd pf[3];
        int cnt = 0, i_in = -1, i_o = -1, i_e = -1;
        if (in_open) { i_in = cnt; pf[cnt].fd = cfd; pf[cnt].events = POLLIN; pf[cnt].revents = 0; cnt++; }
        if (o_open) { i_o = cnt; pf[cnt].fd = po[0]; pf[cnt].events = POLLIN; pf[cnt].revents = 0; cnt++; }
        if (e_open) { i_e = cnt; pf[cnt].fd = pe[0]; pf[cnt].events = POLLIN; pf[cnt].revents = 0; cnt++; }
        int pr = poll(pf, cnt, 100);
        if (pr < 0) { if (errno == EINTR) continue; break; }
        if (i_in >= 0 && (pf[i_in].revents & (POLLIN | POLLHUP | POLLERR))) {
            ssize_t k = read(cfd, buf, sizeof buf);
            if (k <= 0) {
                in_open = 0;
                if (in[1] >= 0) { close(in[1]); in[1] = -1; }
            } else {
                ssize_t off = 0;
                while (off < k) {
                    ssize_t w = write(in[1], buf + off, (size_t)(k - off));
                    if (w <= 0) break;
                    off += w;
                }
            }
        }
        if (i_o >= 0 && (pf[i_o].revents & (POLLIN | POLLHUP | POLLERR))) {
            ssize_t k = read(po[0], buf, sizeof buf);
            if (k > 0) { if (send_frame(cfd, 'O', buf, (size_t)k) != 0) { client_dead = 1; break; } }
            else if (k == 0) o_open = 0;
        }
        if (i_e >= 0 && (pf[i_e].revents & (POLLIN | POLLHUP | POLLERR))) {
            ssize_t k = read(pe[0], buf, sizeof buf);
            if (k > 0) { if (send_frame(cfd, 'S', buf, (size_t)k) != 0) { client_dead = 1; break; } }
            else if (k == 0) e_open = 0;
        }
        if (waitpid(pid, &st, WNOHANG) == pid) {
            reaped = 1;
            for (;;) {
                ssize_t k = read(po[0], buf, sizeof buf);
                if (k > 0) { if (send_frame(cfd, 'O', buf, (size_t)k) != 0) break; }
                else break;
            }
            for (;;) {
                ssize_t k = read(pe[0], buf, sizeof buf);
                if (k > 0) { if (send_frame(cfd, 'S', buf, (size_t)k) != 0) break; }
                else break;
            }
            break;
        }
    }
    if (in[1] >= 0) close(in[1]);
    close(po[0]);
    close(pe[0]);
    if (client_dead) {
        kill(pid, SIGKILL);
        if (!reaped) waitpid(pid, &st, 0);
        return;
    }
    if (!reaped) {
        /* one pipe may still be open if a background grandchild inherited it: don't wait on it */
        if (waitpid(pid, &st, 0) != pid) { /* ignore */ }
    }
    if (WIFEXITED(st)) rc = WEXITSTATUS(st);
    else if (WIFSIGNALED(st)) rc = 128 + WTERMSIG(st);
    else rc = 128;
    send_rc(cfd, rc);
}

static void run_shell4(int cfd, const char *shell) {
    int in[2], out[2];
    if (pipe(in) != 0 || pipe(out) != 0) { return; }
    pid_t pid = fork();
    if (pid < 0) { close(in[0]); close(in[1]); close(out[0]); close(out[1]); return; }
    if (pid == 0) {
        reset_child_signals();
        child_norm_creds();
        setup_child_env();
        dup2(in[0], 0); dup2(out[1], 1); dup2(out[1], 2);
        close(in[0]); close(in[1]); close(out[0]); close(out[1]); close(cfd);
        execlp(shell, "sh", (char *)NULL);
        _exit(127);
    }
    close(in[0]); close(out[1]);
    int in_open = 1, out_open = 1;
    char buf[4096];
    while (in_open || out_open) {
        struct pollfd pf[2];
        int n = 0;
        if (in_open) { pf[n].fd = cfd; pf[n].events = POLLIN; n++; }
        if (out_open) { pf[n].fd = out[0]; pf[n].events = POLLIN; n++; }
        int r = poll(pf, n, 15000);
        if (r < 0) { if (errno == EINTR) continue; break; }
        if (r == 0) continue; /* idle: keep the persistent shell alive */
        for (int i = 0; i < n; i++) {
            if (!(pf[i].revents & (POLLIN | POLLHUP | POLLERR))) continue;
            if (pf[i].fd == cfd) {
                ssize_t k = read(cfd, buf, sizeof buf);
                if (k <= 0) { in_open = 0; close(in[1]); in[1] = -1; continue; }
                ssize_t off = 0;
                while (off < k) { ssize_t w = write(in[1], buf + off, (size_t)(k - off)); if (w <= 0) break; off += w; }
            } else {
                ssize_t k = read(out[0], buf, sizeof buf);
                if (k <= 0) { out_open = 0; break; }
                ssize_t off = 0;
                while (off < k) { ssize_t w = write(cfd, buf + off, (size_t)(k - off)); if (w <= 0) break; off += w; }
            }
        }
        if (!out_open) break; /* shell exited: stop relaying, client sees EOF */
    }
    if (in[1] >= 0) close(in[1]);
    close(out[0]);
    int st; waitpid(pid, &st, 0);
}

/* returns length, -2 on overflow (line consumed), -1/0 on eof */
static ssize_t read_line(int fd, char *out, size_t cap) {
    size_t len = 0;
    int over = 0;
    out[0] = 0;
    for (;;) {
        char c;
        ssize_t r = read(fd, &c, 1);
        if (r <= 0) { out[len] = 0; if (over) return -2; return len ? (ssize_t)len : r; }
        if (c == '\n') { out[len] = 0; return over ? -2 : (ssize_t)len; }
        if (len + 1 < cap) out[len++] = c; else over = 1;
    }
}

/* wait up to ms for the first byte, then read a line; -3 on timeout */
static ssize_t read_line_to(int fd, char *out, size_t cap, int ms) {
    struct pollfd p = { fd, POLLIN, 0 };
    int r = poll(&p, 1, ms);
    if (r == 0) return -3;
    if (r < 0) return -1;
    return read_line(fd, out, cap);
}

static int is_privileged_uid(int uid) { return uid == 0 || uid == 2000; }

static const char *skip_spaces(const char *s) { while (*s == ' ') s++; return s; }

static void access_log(const char *tag, int uid, const char *s) {
    if (access(DEBUG_FLAG, F_OK) != 0) return;
    FILE *f = fopen(ACCESS_LOG, "a");
    if (!f) return;
    fprintf(f, "%ld %d %s %s\n", (long)time(NULL), uid, tag, s ? s : "");
    fclose(f);
    chmod(ACCESS_LOG, 0644);
}

static void handle(int cfd, int uid) {
    char cmd[MAXCMD];
    char cmd2[MAXCMD];
    ssize_t n = read_line_to(cfd, cmd, sizeof cmd, 30000);
    if (n == 0 || n == -1 || n == -3) { close(cfd); return; }
    if (n == -2) { dprintf(cfd, "rootd: command too long\n__DONE__ 126\n"); close(cfd); return; }
    access_log("L1", uid, cmd);

    int admin_uid = read_uid_file(ADMIN_PATH);
    int is_admin = is_privileged_uid(uid) || (admin_uid >= 0 && uid == admin_uid);

    if (strncmp(cmd, "ADMIN ", 6) == 0) {
        if (!is_admin) {
            log_request(uid);
            dprintf(cfd, "rootd: admin denied for uid %d\n__DONE__ 126\n", uid);
            close(cfd);
            return;
        }
        const char *arg = cmd + 6;
        if (strcmp(arg, "LIST") == 0) {
            cat_file(cfd, ALLOW_PATH);
        } else if (strncmp(arg, "GRANT ", 6) == 0) {
            int u = -1; char name[256] = "-";
            if (sscanf(arg + 6, "%d %255s", &u, name) >= 1 && u >= 0) {
                allow_add(u, name);
                dprintf(cfd, "granted %d %s\n__DONE__ 0\n", u, name);
            } else dprintf(cfd, "bad GRANT\n__DONE__ 2\n");
        } else if (strncmp(arg, "REVOKE ", 7) == 0) {
            int u = atoi(arg + 7);
            allow_del(u);
            dprintf(cfd, "revoked %d\n__DONE__ 0\n", u);
        } else if (strcmp(arg, "REQUESTS") == 0) {
            cat_file(cfd, REQ_PATH);
        } else if (strcmp(arg, "CLEARREQUESTS") == 0) {
            unlink(REQ_PATH);
            dprintf(cfd, "__DONE__ 0\n");
        } else if (strcmp(arg, "WHOAMI") == 0) {
            dprintf(cfd, "uid %d admin %d\n__DONE__ 0\n", uid, is_admin);
        } else if (strcmp(arg, "VERSION") == 0) {
            dprintf(cfd, "rootd 5.0\n__DONE__ 0\n");
        } else if (strncmp(arg, "DENY ", 5) == 0) {
            int u = atoi(arg + 5);
            deny_rewrite(u, (long)time(NULL) + 300);
            dprintf(cfd, "denied %d\n__DONE__ 0\n", u);
        } else dprintf(cfd, "unknown admin cmd\n__DONE__ 2\n");
        close(cfd);
        return;
    }

    int is_exec4 = (strncmp(cmd, "__EXEC4__", 9) == 0) && (cmd[9] == 0 || cmd[9] == ' ');
    int is_exec5 = (strncmp(cmd, "__EXEC5__", 9) == 0) && (cmd[9] == 0 || cmd[9] == ' ');
    int is_shell4 = (strncmp(cmd, "__SHELL4__", 10) == 0) && (cmd[10] == 0 || cmd[10] == ' ');

    if (!is_admin && !allow_contains(uid)) {
        /* record the request for the manager popup, then deny right away */
        log_request(uid);
        if (is_exec4 || is_exec5) {
            const char *e = "Permission denied\n";
            send_frame(cfd, 'E', e, strlen(e));
            send_rc(cfd, 1);
        } else if (is_shell4) {
            const char *e = "Permission denied\n";
            ssize_t w = write(cfd, e, strlen(e)); (void)w;
        } else {
            dprintf(cfd, "rootd: uid %d is not authorised - grant it in the manager app\n__DONE__ 126\n", uid);
        }
        close(cfd);
        return;
    }

    if (is_exec4 || is_exec5) {
        const char *sh = skip_spaces(cmd + 9);
        if (*sh == 0) sh = DEF_SHELL;
        ssize_t m = read_line_to(cfd, cmd2, sizeof cmd2, 15000);
        if (m <= 0) {
            if (m == -2) {
                const char *e = "command too long\n";
                send_frame(cfd, 'E', e, strlen(e));
                send_rc(cfd, 126);
            }
            close(cfd);
            return;
        }
        access_log("C2", uid, cmd2);
        if (is_exec5) run_exec5(cfd, sh, cmd2);
        else run_exec4(cfd, sh, cmd2);
        close(cfd);
        return;
    }
    if (is_shell4) {
        const char *sh = skip_spaces(cmd + 10);
        if (*sh == 0) sh = DEF_SHELL;
        run_shell4(cfd, sh);
        close(cfd);
        return;
    }

    if (strcmp(cmd, "__SHELL__") == 0) {
        char line[MAXCMD];
        for (;;) {
            ssize_t m = read_line(cfd, line, sizeof line);
            if (m <= 0) break;
            if (line[0] == 0) continue;
            if (strcmp(line, "exit") == 0) break;
            run_stream(cfd, line, 0);
        }
        close(cfd);
        return;
    }
    run_stream(cfd, cmd, 1);
    close(cfd);
}

static int listen_unix(void) {
    int fd;
    struct sockaddr_un addr;
    unlink(SOCK_PATH);
    fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    memset(&addr, 0, sizeof addr);
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, SOCK_PATH, sizeof(addr.sun_path) - 1);
    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) != 0) { close(fd); return -1; }
    chmod(SOCK_PATH, 0666);
    if (listen(fd, 16) != 0) { close(fd); return -1; }
    return fd;
}

static void try_inject(void) {
    if (access("/system/bin/su", X_OK) == 0) return;
    if (access("/data/local/tmp/suinject.sh", R_OK) != 0) return;
    pid_t p = fork();
    if (p == 0) {
        reset_child_signals();
        execl("/system/bin/sh", "sh", "/data/local/tmp/suinject.sh", (char *)NULL);
        _exit(0);
    }
    if (p > 0) waitpid(p, NULL, 0);
}

static char **g_argv = NULL;

int main(int argc, char **argv) {
    (void)argc;
    g_argv = argv;
    int us, cfd;
    struct ucred cred;

    /* normalise our own creds too (the exploit handoff may leave odd gid/groups) */
    umask(022);
    setgroups(0, NULL);
    setgid(0);
    setuid(0);
    /* refuse to run unprivileged: a non-root "daemon" would fail setuid(0) silently,
       skip the flock check (open EACCES) and hijack the socket path as uid 2000 */
    if (geteuid() != 0) {
        fprintf(stderr, "rootd4: refusing to run without root\n");
        return 1;
    }

    try_inject();

    signal(SIGPIPE, SIG_IGN);
    signal(SIGCHLD, SIG_IGN);
    signal(SIGHUP, SIG_IGN);
    if (fork() != 0) _exit(0);
    setsid();
    if (fork() != 0) _exit(0);
    chdir("/data/local/tmp");
    for (int i = 3; i < 1024; i++) close(i);

    /* singleton: only one daemon may own the socket (fail closed if the lock can't be opened) */
    int lockfd = open("/data/local/tmp/rootd.lock", O_CREAT | O_RDWR, 0600);
    if (lockfd < 0) return 1;
    if (flock(lockfd, LOCK_EX | LOCK_NB) != 0) _exit(0);

    chmod(ALLOW_PATH, 0644);
    chmod(REQ_PATH, 0644);

    us = listen_unix();
    if (us < 0) return 1;

    /* pidfile: watchdog/scripts must look at the real daemon, not at handler children
       (handler children share /proc/pid/cmdline with the daemon, so pidof is unreliable) */
    {
        char pb[64];
        snprintf(pb, sizeof pb, "%d\n", (int)getpid());
        int pf = open("/data/local/tmp/rootd.pid", O_CREAT | O_WRONLY | O_TRUNC, 0644);
        if (pf >= 0) {
            ssize_t w = write(pf, pb, strlen(pb)); (void)w;
            close(pf);
            chmod("/data/local/tmp/rootd.pid", 0644);
        }
    }

    for (;;) {
        socklen_t cl = sizeof cred;
        pid_t pid;
        cfd = accept(us, NULL, NULL);
        if (cfd < 0) { if (errno == EINTR) continue; break; }
        cred.uid = (uid_t)-1;
        if (getsockopt(cfd, SOL_SOCKET, SO_PEERCRED, &cred, &cl) != 0)
            cred.uid = (uid_t)-1;
        pid = fork();
        if (pid < 0) { close(cfd); continue; }
        if (pid == 0) {
            close(us);
            if (lockfd >= 0) close(lockfd);
            /* handler children must NOT show up as "rootd4" (pidof/watchdog would be fooled
               by an orphaned handler after the main daemon dies) */
            prctl(PR_SET_NAME, "rootd4-h", 0, 0, 0);
            /* also rewrite argv[0] so tools that match /proc/pid/cmdline (pidof, ps NAME) don't
               mistake an orphaned handler for the main daemon */
            if (g_argv && g_argv[0] && strlen(g_argv[0]) >= 8) {
                memset(g_argv[0], 0, strlen(g_argv[0]) + 1);
                memcpy(g_argv[0], "rootd4-h", 8);
            }
            signal(SIGCHLD, SIG_DFL);
            handle(cfd, (int)cred.uid);
            _exit(0);
        }
        close(cfd);
    }
    return 0;
}