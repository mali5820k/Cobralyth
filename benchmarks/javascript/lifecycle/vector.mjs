import {startMetrics} from '../metrics.mjs';
startMetrics();
function batch(seed, kind) {
    if(kind==2){
        const m=new Map();
        for(let i=0;i<16384;i++)m.set(((i*40503+seed)&16383),i+1);
        for(let i=0;i<16384;i++)if(m.get(((i*40503+seed)&16383))!==i+1)throw Error('checksum');
        return true;
    }
    if(kind==3){
        const s=new Set();
        for(let i=0;i<16384;i++)s.add(((i*40503+seed)&16383));
        for(let i=0;i<16384;i++)if(!s.has(((i*40503+seed)&16383)))throw Error('checksum');
        return true;
    }
  const values = [];
  for (let i=0;i<16384;i++) values.push((i*40503+seed)&16383);
  for (let i=0;i<values.length;i++) if(values[i]!==((i*40503+seed)&16383)) throw Error('checksum');
}
const kind=Number(process.argv[3]??1);
if(kind<1 || kind>3)throw Error('invalid mode');
const origin=process.hrtime.bigint(); let seed=173;
for(let sec=1;sec<=Number(process.argv[2]);sec++){
  const bins=new Uint32Array(256);let end;
  do {
    const start=process.hrtime.bigint(); batch(seed, kind); end=process.hrtime.bigint();
    let ns=Number(end-start),s=0;while(ns>=16 && s<30){ns=Math.floor(ns/2);s++;}
    bins[Math.min(255,8*s+ns)]++;seed=(seed+1)&16383;
  }while(end-origin<BigInt(sec)*1000000000n);
  console.log(String(end-origin),bins.join(' ')); await new Promise(setImmediate);
}
