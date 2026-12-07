import fs from 'node:fs';
import v8 from 'node:v8';
import { PerformanceObserver } from 'node:perf_hooks';
let active=false;
export function startMetrics() {
    if (!process.env.BENCH_GC_LOG || active) return;
    active=true;
    let events=0, duration=0;
    const obs=new PerformanceObserver(list=>{
        for (const e of list.getEntries()){events++;duration+=e.duration;}
    });
    obs.observe({entryTypes:['gc']});
    function report(){
        const h=v8.getHeapStatistics();
        fs.appendFileSync(process.env.BENCH_GC_LOG,JSON.stringify({unix_ms:Date.now(),
            collections:events,pause_ns:Math.round(duration*1e6),heap_used_bytes:h.used_heap_size,
            heap_committed_bytes:h.total_heap_size,allocated_bytes:h.total_allocated_bytes??null})+'\n');
    }
    report();setInterval(report,1000).unref();process.once('beforeExit',report);
}
startMetrics();
