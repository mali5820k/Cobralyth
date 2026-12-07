// Boost.Beast persistent HTTP/1.1 sessions on one Asio io_context.
#include <boost/asio.hpp>
#include <boost/beast/core.hpp>
#include <boost/beast/http.hpp>
#include <cstdlib>
#include <memory>
#include <thread>
#include <vector>
namespace net = boost::asio;
namespace beast = boost::beast;
namespace http = beast::http;
using tcp = net::ip::tcp;

net::awaitable<void> serve(tcp::socket socket) {
    socket.set_option(tcp::no_delay(true));
    beast::flat_buffer buffer;
    for (;;) {
        http::request<http::empty_body> request;
        boost::system::error_code ec;
        co_await http::async_read(socket, buffer, request, net::redirect_error(net::use_awaitable, ec));
        if (ec) co_return;
        bool ok = request.method() == http::verb::get && request.target() == "/";
        http::response<http::string_body> response(ok ? http::status::ok : http::status::not_found, request.version());
        response.set(http::field::content_type, "text/plain");
        if (ok) response.body() = "Hello, World!";
        response.keep_alive(request.keep_alive());
        response.prepare_payload();
        co_await http::async_write(socket, response, net::redirect_error(net::use_awaitable, ec));
        if (ec || !response.keep_alive()) co_return;
    }
}
net::awaitable<void> accept(tcp::acceptor& listener) {
    for (;;) {
        auto socket = co_await listener.async_accept(net::make_strand(listener.get_executor()), net::use_awaitable);
        auto executor = socket.get_executor();
        net::co_spawn(executor, serve(std::move(socket)), net::detached);
    }
}
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    auto threads = std::getenv("BENCH_WORKERS");
    int workers = threads ? std::stoi(threads) : 1;
    net::io_context io(workers);
    tcp::acceptor listener(io, {net::ip::address_v4::loopback(), static_cast<unsigned short>(std::stoi(argv[1]))});
    net::co_spawn(io, accept(listener), net::detached);
    std::vector<std::thread> pool;
    for (int i=1; i<workers; ++i) pool.emplace_back([&io]{ io.run(); });
    io.run();
    for (auto& worker : pool) worker.join();
}
