/*
 * rootd v2 - root command daemon.
 *   unix socket  /data/local/tmp/rootd.sock  (chmod 666, for on-device apps)
 *   tcp          127.0.0.1:2323              (for adb forward on the PC)
 *
 * Protocol:
 *   one line  -> run it, stream output, then "\n__DONE__ <rc>\n", close
 *   "__SHELL__" -> run every following line, stream output, until EOF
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
#include <unistd.h>

#define PORT 2323
#define SOCK_PATH "/data/local/tmp/rootd.sock"
#define MAXCMD 8192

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

static void handle(int cfd) {
    char cmd[MAXCMD];
    ssize_t n = read_line(cfd, cmd, sizeof cmd);
    if (n <= 0) { close(cfd); return; }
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

static int listen_tcp(void) {
    int fd, one = 1;
    struct sockaddr_in addr;
    fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    memset(&addr, 0, sizeof addr);
    addr.sin_family = AF_INET;
    addr.sin_port = htons(PORT);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) != 0) { close(fd); return -1; }
    if (listen(fd, 8) != 0) { close(fd); return -1; }
    return fd;
}

int main(void) {
    int us, ts, maxfd, cfd;
    fd_set rfds;

    signal(SIGPIPE, SIG_IGN);
    signal(SIGCHLD, SIG_DFL);   /* must stay reapable: run_stream() waits for the exit status */
    if (fork() != 0) _exit(0);
    setsid();
    if (fork() != 0) _exit(0);
    chdir("/data/local/tmp");
    /* never keep the launcher's descriptors (client sockets, pipes, LD_PRELOAD hooks) */
    for (int i = 3; i < 1024; i++) close(i);

    us = listen_unix();
    ts = listen_tcp();
    if (us < 0 && ts < 0) return 1;
    maxfd = (us > ts ? us : ts) + 1;

    for (;;) {
        FD_ZERO(&rfds);
        if (us >= 0) FD_SET(us, &rfds);
        if (ts >= 0) FD_SET(ts, &rfds);
        if (select(maxfd, &rfds, NULL, NULL, NULL) < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (us >= 0 && FD_ISSET(us, &rfds)) {
            cfd = accept(us, NULL, NULL);
            if (cfd >= 0) handle(cfd);
        }
        if (ts >= 0 && FD_ISSET(ts, &rfds)) {
            cfd = accept(ts, NULL, NULL);
            if (cfd >= 0) handle(cfd);
        }
    }
    return 0;
}