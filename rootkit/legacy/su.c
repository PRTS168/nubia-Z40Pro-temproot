/*
 * su - client for rootd. Gives any process on the device a root command.
 *   su -c "cmd"   run one command, print output, exit with its status
 *   su            interactive: every line read from stdin runs as root
 * Connects to /data/local/tmp/rootd.sock first, then 127.0.0.1:2323.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define SOCK_PATH "/data/local/tmp/rootd.sock"
#define PORT 2323

static int connect_rootd(void) {
    int fd;
    struct sockaddr_un ua;
    struct sockaddr_in ia;

    fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd >= 0) {
        memset(&ua, 0, sizeof ua);
        ua.sun_family = AF_UNIX;
        strncpy(ua.sun_path, SOCK_PATH, sizeof(ua.sun_path) - 1);
        if (connect(fd, (struct sockaddr *)&ua, sizeof ua) == 0) return fd;
        close(fd);
    }
    fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd >= 0) {
        memset(&ia, 0, sizeof ia);
        ia.sin_family = AF_INET;
        ia.sin_port = htons(PORT);
        ia.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (connect(fd, (struct sockaddr *)&ia, sizeof ia) == 0) return fd;
        close(fd);
    }
    return -1;
}

int main(int argc, char **argv) {
    int fd;
    char *cmd = NULL;
    char line[8192];

    if (argc >= 3 && strcmp(argv[1], "-c") == 0) cmd = argv[2];
    else if (argc == 2) cmd = argv[1];

    fd = connect_rootd();
    if (fd < 0) {
        fprintf(stderr, "su: rootd not running (run get_root.ps1 first)\n");
        return 127;
    }

    if (cmd) {
        char buf[4096];
        ssize_t n;
        dprintf(fd, "%s\n", cmd);
        while ((n = read(fd, buf, sizeof buf)) > 0) {
            if (n >= 12 && memcmp(buf + n - 12, "__DONE__ ", 9) == 0) {
                /* marker may be split; just dump and keep going */
            }
            fwrite(buf, 1, (size_t)n, stdout);
        }
        close(fd);
        return 0;
    }

    /* interactive line mode */
    dprintf(fd, "__SHELL__\n");
    for (;;) {
        fd_set rfds;
        int r;
        FD_ZERO(&rfds);
        FD_SET(0, &rfds);
        FD_SET(fd, &rfds);
        r = select(fd + 1, &rfds, NULL, NULL, NULL);
        if (r < 0) { if (errno == EINTR) continue; break; }
        if (FD_ISSET(fd, &rfds)) {
            char buf[4096];
            ssize_t n = read(fd, buf, sizeof buf);
            if (n <= 0) break;
            fwrite(buf, 1, (size_t)n, stdout);
            fflush(stdout);
        }
        if (FD_ISSET(0, &rfds)) {
            if (!fgets(line, sizeof line, stdin)) break;
            if (strcmp(line, "exit\n") == 0) break;
            write(fd, line, strlen(line));
        }
    }
    close(fd);
    return 0;
}