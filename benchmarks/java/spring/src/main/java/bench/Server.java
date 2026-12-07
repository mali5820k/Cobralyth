package bench;
import org.springframework.boot.*;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.web.bind.annotation.*;
@SpringBootApplication
@RestController
public class Server {
    @GetMapping(value="/", produces="text/plain")
    public String root() {return "Hello, World!";}
    public static void main(String[] args) {
        SpringApplication.run(Server.class,"--server.address=127.0.0.1","--server.port="+Integer.parseInt(args[0]),"--server.http2.enabled=" + "h2".equals(System.getenv("BENCH_PROTOCOL")),
            "--server.tomcat.max-keep-alive-requests=-1");
    }
}
