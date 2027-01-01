// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Linux process boundary. The Clyth main chooses the route. Replacing the
// process preserves stdin, stdout, stderr, exit status and signal delivery.
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

extern int clyth_start(int, char **);
int main(int argc, char **argv) {
    int route = clyth_start(argc, argv);
    char path[PATH_MAX];
    char *version[] = {path, "--version", NULL};
    char *build[] = {path, "build", ".", "-o", "app", NULL};
    char *check[] = {path, "check", ".", NULL};
    char **args = argv;
    const char *tool = "clythc";
    switch (route) {
    case 10: break;
    case 11: tool = "clythp"; break;
    case 13: tool = "clyth-lsp"; args = argv + 1; break;
    case 14: args = version; break;
    case 15: args = build; break;
    case 16: args = check; break;
    default: return route;
    }
    ssize_t size = readlink("/proc/self/exe", path, sizeof path);
    if (size <= 0 || (size_t)size >= sizeof path) {
        fputs("clyth: cannot locate SDK executable\n", stderr);
        return 126;
    }
    path[size] = 0;
    char *leaf = strrchr(path, '/');
    if (!leaf || (size_t)(leaf + 1 - path) + strlen(tool) >= sizeof path) return 126;
    strcpy(leaf + 1, tool);
    args[0] = path;
    execv(path, args);
    int error = errno;
    fprintf(stderr, "clyth: cannot start %s: %s\n", path, strerror(error));
    return error == ENOENT ? 127 : 126;
}
