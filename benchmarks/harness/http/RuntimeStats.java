// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package bench;
import java.lang.instrument.Instrumentation;
import java.io.PrintWriter;
import java.lang.management.ManagementFactory;
public class RuntimeStats {
    public static void premain(String args, Instrumentation inst){start();}
    private static boolean active=false;
    public static synchronized void start() {
        String path=System.getenv("BENCH_GC_LOG");
        if(path==null || active)return;
        active=true;
        Thread t=new Thread(()-> {
            var allocations=(com.sun.management.ThreadMXBean)ManagementFactory.getThreadMXBean();
            var mem=ManagementFactory.getMemoryMXBean();
            var collectors=ManagementFactory.getGarbageCollectorMXBeans();
            try(var log=new PrintWriter(path)){
                while(true) {
                    long count=0;
                    for(var c:collectors)count+=c.getCollectionCount();
                    var heap=mem.getHeapMemoryUsage();
                    log.printf("{\"unix_ms\":%d,\"allocated_bytes\":%d,\"collections\":%d,\"heap_used_bytes\":%d,\"heap_committed_bytes\":%d}%n",
                        System.currentTimeMillis(),allocations.getTotalThreadAllocatedBytes(),count,heap.getUsed(),heap.getCommitted());
                    log.flush();Thread.sleep(1000);
                }
            } catch(Exception e){throw new RuntimeException(e);}
        },"benchmark-GC-observer");
        t.setDaemon(true);t.start();
    }
}
