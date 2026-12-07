import {startMetrics} from '../metrics.mjs';
startMetrics();
function batch(seed) {
  const values = [];
  for (let i=0;i<16384;i++) values.push((i*40503+seed)&16383);
  for (let i=0;i<values.length;i++) if(values[i]!==((i*40503+seed)&16383)) throw Error('checksum');
}
const origin=process.hrtime.bigint(); let seed=173;
for(let sec=1;sec<=Number(process.argv[2]);sec++){
  const bins=new Uint32Array(256);let end;
  do {
    const start=process.hrtime.bigint(); batch(seed); end=process.hrtime.bigint();
    let ns=Number(end-start),s=0;while(ns>=16 && s<30){ns=Math.floor(ns/2);s++;}
    bins[Math.min(255,8*s+ns)]++;seed=(seed+1)&16383;
  }while(end-origin<BigInt(sec)*1000000000n);
  console.log(String(end-origin),bins.join(' ')); await new Promise(setImmediate);
}
