package bench;
import io.netty.bootstrap.ServerBootstrap;
import io.netty.buffer.Unpooled;
import io.netty.channel.*;
import io.netty.channel.nio.NioEventLoopGroup;
import io.netty.channel.socket.SocketChannel;
import io.netty.channel.socket.nio.NioServerSocketChannel;
import io.netty.handler.codec.http.*;
import io.netty.handler.codec.http2.*;
import java.nio.charset.StandardCharsets;
public class Server {
    public static void main(String[] args) throws Exception {
        var group = new NioEventLoopGroup(1);
        try {
            new ServerBootstrap().group(group).channel(NioServerSocketChannel.class)
                .childHandler(new ChannelInitializer<SocketChannel>() {
                    protected void initChannel(SocketChannel ch) {
                        if ("h2".equals(System.getenv("BENCH_PROTOCOL"))) {
                            ch.pipeline().addLast(Http2FrameCodecBuilder.forServer().build(),
                                new Http2MultiplexHandler(new ChannelInitializer<Channel>() {
                                    protected void initChannel(Channel stream) {
                                        stream.pipeline().addLast(new Http2StreamFrameToHttpObjectCodec(true));
                                        addHandler(stream);
                                    }
                                }));
                        } else {
                            ch.pipeline().addLast(new HttpServerCodec());
                            addHandler(ch);
                        }
                    }
                    private void addHandler(Channel ch) {
                        ch.pipeline().addLast(new HttpObjectAggregator(8192),
                            new SimpleChannelInboundHandler<FullHttpRequest>() {
                                protected void channelRead0(ChannelHandlerContext ctx, FullHttpRequest req) {
                                    boolean ok=req.method().equals(HttpMethod.GET) && req.uri().equals("/");
                                    var body=Unpooled.copiedBuffer(ok?"Hello, World!":"",StandardCharsets.US_ASCII);
                                    var res=new DefaultFullHttpResponse(HttpVersion.HTTP_1_1,ok?HttpResponseStatus.OK:HttpResponseStatus.NOT_FOUND,body);
                                    res.headers().set(HttpHeaderNames.CONTENT_TYPE,"text/plain");
                                    HttpUtil.setContentLength(res,body.readableBytes());
                                    ctx.writeAndFlush(res);
                                }
                            });
                    }
                }).bind("127.0.0.1",Integer.parseInt(args[0])).sync().channel().closeFuture().sync();
        } finally {group.shutdownGracefully();}
    }
}
