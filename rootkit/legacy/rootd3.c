/*
 * rootd v3 - root command daemon with UID allow-list authorisation.
 *
 * Transport: unix socket /data/local/tmp/rootd.sock (0666)
 *   peer uid is read with SO_PEERCRED; only uid 0, 2000(shell) or uids
 *   explicitly granted through the manager are executed.
 *
 * Files (all in /data/local/tmp):
 *   rootd.allow    lines: "<uid> <pkgname>"
 *   rootd.admin    single line: "<uid>"  (uid of the manager app)
 *   rootd.requests appended lines: "<uid> <unix_ts>"  (denied attempts)
 *
 * Protocol:
 *   one line  -> run it, stream output, then "\n__DONE__ <rc>\n", close
 *   "__SHELL__" -> run following lines until EOF
 *   "ADMIN LIST" | "ADMIN GRANT <uid> <name>" | "ADMIN REVOKE <uid>"
 *   "ADMIN REQUESTS" | "ADMIN CLEARREQUESTS"
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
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
#define MAXCMD 8192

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

static void allow_add(int uid, const char *name) {
    FILE *in = fopen(ALLOW_PATH, "r");
    char line[512];
    FILE *out = fopen("/data/local/tmp/rootd.allow.new", "w");
    if (!out) return;
    if (in) {
        while (fgets(line, sizeof line, in)) {
            int u;
            if (sscanf(line, "%d", &u) == 1 && u == uid) continue; /* drop old entry */
            fputs(line, out);
        }
        fclose(in);
    }
    fprintf(out, "%d %s\n", uid, name ? name : "-");
    fclose(out);
    rename("/data/local/tmp/rootd.allow.new", ALLOW_PATH);
    chmod(ALLOW_PATH, 0644);
}

static void allow_del(int uid) {
    FILE *in = fopen(ALLOW_PATH, "r");
    char line[512];
    FILE *out = fopen("/data/local/tmp/rootd.allow.new", "w");
    if (!out) return;
    if (in) {
        while (fgets(line, sizeof line, in)) {
            int u;
            if (sscanf(line, "%d", &u) == 1 && u == uid) continue;
            fputs(line, out);
        }
        fclose(in);
    }
    fclose(out);
    rename("/data/local/tmp/rootd.allow.new", ALLOW_PATH);
    chmod(ALLOW_PATH, 0644);
}

static void log_request(int uid) {
    FILE *f = fopen(REQ_PATH, "a");
    if (!f) return;
    fprintf(f, "%d %ld\n", uid, (long)time(NULL));
    fclose(f);
    chmod(REQ_PATH, 0644);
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

/* ---------- command execution ---------- */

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
        setenv("PATH", "/system/bin:/system/xbin:/vendor/bin:/apex/com.android.runtime/bin:/data/local/tmp", 1);
        setenv("HOME", "/data/local/tmp", 1);
        setenv("TERM", "dumb", 1);
        dup2(pfd[1], 1);
        dup2(pfd[1], 2);
        close(pfd[0]); close(pfd[1]);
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

static ssize_t read_line(int fd, char *out, size_t cap) {
    size_t len = 0;
    out[0] = 0;
    for (;;) {
        char c;
        ssize_t r = read(fd, &c, 1);
        if (r <= 0) { out[len] = 0; return len ? (ssize_t)len : r; }
        if (c == '\n') { out[len] = 0; return (ssize_t)len; }
        if (len + 1 < cap) out[len++] = c;
    }
}

static int is_privileged_uid(int uid) { return uid == 0 || uid == 2000; }

static void handle(int cfd, int uid) {
    char cmd[MAXCMD];
    ssize_t n = read_line(cfd, cmd, sizeof cmd);
    if (n <= 0) { close(cfd); return; }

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
        } else dprintf(cfd, "unknown admin cmd\n__DONE__ 2\n");
        close(cfd);
        return;
    }

    if (!is_admin && !allow_contains(uid)) {
        log_request(uid);
        dprintf(cfd, "rootd: uid %d is not authorised - grant it in the manager app\n__DONE__ 126\n", uid);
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
    if (listen(fd, 8) != 0) { close(fd); return -1; }
    return fd;
}

int main(void) {
    int us, cfd;
    struct ucred cred;

    signal(SIGPIPE, SIG_IGN);
    signal(SIGCHLD, SIG_IGN);   /* connection children are reaped automatically */
    signal(SIGHUP, SIG_IGN);
    if (fork() != 0) _exit(0);
    setsid();
    if (fork() != 0) _exit(0);
    chdir("/data/local/tmp");
    for (int i = 3; i < 1024; i++) close(i);

    chmod(ALLOW_PATH, 0644);
    chmod(REQ_PATH, 0644);

    us = listen_unix();
    if (us < 0) return 1;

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
            signal(SIGCHLD, SIG_DFL);   /* run_stream() must be able to waitpid() */
            handle(cfd, (int)cred.uid);
            _exit(0);
        }
        close(cfd);
    }
    return 0;
}