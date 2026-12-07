// Single-connection loopback HTTP/1.1 benchmark adapter. No request body or TLS.
#include <arpa/inet.h>
#include <csignal>
#include <cstdlib>
#include <string>
#include <string_view>
#include <sys/socket.h>
#include <unistd.h>
bool send_all(int fd,std::string_view bytes) {
    while(!bytes.empty()) {
        auto n=send(fd,bytes.data(),bytes.size(),MSG_NOSIGNAL);
        if(n<=0) return false;
        bytes.remove_prefix(n);
    }
    return true;
}
int main(int argc,char **argv) {
    if(argc!=2) return 1;
    int fd=socket(AF_INET,SOCK_STREAM,0);
    sockaddr_in addr{};addr.sin_family=AF_INET;addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    addr.sin_port=htons(std::stoi(argv[1]));
    if(bind(fd,(sockaddr*)&addr,sizeof addr)<0 || listen(fd,16)<0) return 2;
    while(true) {
        int client=accept(fd,nullptr,nullptr); if(client<0) return 3;
        std::string pending; char buf[2048];
        while(true) {
            auto end=pending.find("\r\n\r\n");
            if(end==std::string::npos) {
                auto n=recv(client,buf,sizeof buf,0);if(n<=0 || pending.size()+n>8192) break;
                pending.append(buf,n);continue;
            }
            if(!pending.starts_with("GET / HTTP/1.1\r\n")) {
                send_all(client,"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");break;
            }
            pending.erase(0,end+4);
            if(!send_all(client,"HTTP/1.1 200 OK\r\nContent-Length: 13\r\nContent-Type: text/plain\r\n\r\nHello, World!")) break;
        }
        close(client);
    }
}
