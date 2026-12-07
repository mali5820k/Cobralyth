/* Benchmark application for the unmodified, pinned H2O library. */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/tcp.h>
#include <signal.h>
#include <stdlib.h>
#include <unistd.h>
#include "h2o.h"
#include "h2o/http2.h"

static volatile sig_atomic_t stopping;
static h2o_accept_ctx_t accept_ctx;

static void shutdown_signal(int number)
{
    (void)number;
    stopping = 1;
}

static void accept_connection(h2o_socket_t *listener, const char *error)
{
    if (error != NULL)
        return;
    h2o_socket_t *socket = h2o_evloop_socket_accept(listener);
    if (socket != NULL)
        h2o_accept(&accept_ctx, socket);
}

static int serve(h2o_handler_t *handler, h2o_req_t *req)
{
    static h2o_generator_t generator = {NULL, NULL};
    static const char body[] = "Hello, World!";
    h2o_iovec_t bytes = h2o_iovec_init(body, sizeof(body) - 1);
    req->res.status = 200;
    req->res.reason = "OK";
    req->res.content_length = bytes.len;
    h2o_add_header(&req->pool, &req->res.headers, H2O_TOKEN_CONTENT_TYPE, NULL,
                   H2O_STRLIT("text/plain"));
    h2o_start_response(req, &generator);
    if (h2o_memis(req->method.base, req->method.len, H2O_STRLIT("HEAD")))
        h2o_send(req, NULL, 0, H2O_SEND_STATE_FINAL);
    else
        h2o_send(req, &bytes, 1, H2O_SEND_STATE_FINAL);
    return 0;
}

int main(int argc, char **argv)
{
    char *end;
    if (argc != 2)
        return 2;
    long port = strtol(argv[1], &end, 10);
    if (*end || port < 1 || port > 65535)
        return 2;
    signal(SIGPIPE, SIG_IGN);
    signal(SIGINT, shutdown_signal);
    signal(SIGTERM, shutdown_signal);
    h2o_globalconf_t config;
    h2o_context_t ctx;
    h2o_config_init(&config);
    config.server_name = h2o_iovec_init(H2O_STRLIT("h2o/2.3.0-DEV@8c95f06"));
    h2o_hostconf_t *host = h2o_config_register_host(&config, h2o_iovec_init(H2O_STRLIT("localhost")), 65535);
    h2o_pathconf_t *path = h2o_config_register_path(host, "/", 0);
    h2o_handler_t *handler = h2o_create_handler(path, sizeof(*handler));
    handler->on_req = serve;
    h2o_loop_t *loop = h2o_evloop_create();
    h2o_context_init(&ctx, loop, &config);
    accept_ctx.ctx = &ctx;
    accept_ctx.hosts = config.hosts;
    int fd = socket(AF_INET, SOCK_STREAM, 0), on = 1;
    struct sockaddr_in addr = {.sin_family = AF_INET, .sin_port = htons(port),
                               .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on)) ||
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof(on)) ||
        bind(fd, (struct sockaddr *)&addr, sizeof(addr)) || listen(fd, SOMAXCONN))
        return 3;
    h2o_socket_t *listener = h2o_evloop_socket_create(loop, fd, H2O_SOCKET_FLAG_DONT_READ);
    h2o_socket_read_start(listener, accept_connection);
    while (!stopping)
        if (h2o_evloop_run(loop, 10) != 0 && errno != EINTR)
            return 4;
    h2o_socket_close(listener);
    h2o_context_request_shutdown(&ctx);
    h2o_context_dispose(&ctx);
    h2o_evloop_destroy(loop);
    h2o_config_dispose(&config);
    return 0;
}
