#define _GNU_SOURCE
#include <unistd.h>
#include <fcntl.h>
#include <dlfcn.h>
#include <stdio.h>

__attribute__((constructor)) static void lspriv_unbuffer_stdio(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
}

#define BASE 330

static int relocate(int fds[2]) {
    int a = fcntl(fds[0], F_DUPFD, BASE);
    int b = fcntl(fds[1], F_DUPFD, BASE);
    if (a < 0 || b < 0) {
        if (a >= 0) close(a);
        if (b >= 0) close(b);
        return 0;
    }
    close(fds[0]);
    close(fds[1]);
    fds[0] = a;
    fds[1] = b;
    return 1;
}

int pipe(int fds[2]) {
    static int (*real_pipe)(int[2]);
    int r;
    if (!real_pipe) real_pipe = (int (*)(int[2]))dlsym(RTLD_NEXT, "pipe");
    r = real_pipe(fds);
    if (r == 0 && (fds[0] < BASE || fds[1] < BASE)) relocate(fds);
    return r;
}

int pipe2(int fds[2], int flags) {
    static int (*real_pipe2)(int[2], int);
    int r;
    if (!real_pipe2) real_pipe2 = (int (*)(int[2], int))dlsym(RTLD_NEXT, "pipe2");
    r = real_pipe2(fds, flags);
    if (r == 0 && (fds[0] < BASE || fds[1] < BASE)) relocate(fds);
    return r;
}
