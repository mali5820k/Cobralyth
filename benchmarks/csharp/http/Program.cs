using Microsoft.AspNetCore.Server.Kestrel.Core;
using System.Net;
RuntimeStats.Start();
var builder=WebApplication.CreateSlimBuilder();
builder.Logging.ClearProviders();
builder.WebHost.ConfigureKestrel(options => options.Listen(IPAddress.Loopback,int.Parse(args[0]),listen => listen.Protocols=Environment.GetEnvironmentVariable("BENCH_PROTOCOL")=="h2" ? HttpProtocols.Http2 : HttpProtocols.Http1));
var app=builder.Build();
var bytes="Hello, World!"u8.ToArray();
app.MapGet("/",(HttpContext ctx) => {
    ctx.Response.ContentType="text/plain"; ctx.Response.ContentLength=bytes.Length;
    return ctx.Response.Body.WriteAsync(bytes).AsTask();
});
app.Run();
