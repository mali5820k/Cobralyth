// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Optional out-of-band telemetry. No forced collections.
internal static class RuntimeStats {
    public static void Start() {
        var path=Environment.GetEnvironmentVariable("BENCH_GC_LOG");
        if (string.IsNullOrEmpty(path)) return;
        var thread=new Thread(() => {
            using var log=new StreamWriter(path);
            while(true) {
                var info=GC.GetGCMemoryInfo();
                log.WriteLine(string.Join(" ",DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),
                    GC.GetTotalAllocatedBytes(false),GC.CollectionCount(0),GC.CollectionCount(1),GC.CollectionCount(2),
                    GC.GetTotalPauseDuration().Ticks*100,GC.GetTotalMemory(false),info.HeapSizeBytes,info.FragmentedBytes));
                log.Flush();
                Thread.Sleep(1000);
            }
        });
        thread.IsBackground=true;thread.Start();
    }
}
