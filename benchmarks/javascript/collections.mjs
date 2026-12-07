import fs from 'node:fs';
import {hrtime} from 'node:process';
const [op,n,seed,repeats] = fs.readFileSync('case.input','utf8').trim().split(/\s+/).map(Number);
const key = i => (i*40503+seed)&(n-1);
function sample() {
  const a=new Int32Array(n), vector=[], map=new Map(), set=new Set();
  const text=['ab\0x','ab\0y'];
  let head=null, tail=null, sum=0, state=BigInt(seed);
  for(let i=0;i<n;i++) {
    if(op===4) map.set(key(i),0);
    if(op===5) set.add(key(i));
    if(op===8 || op===9 || op===15) a[i]=key(i);
  }
  let copy,cursor,real=seed;
  if(op===15) copy=new Int32Array(n);
  const material=op===16 ? ['haystack.bin','hit.bin','miss.bin'].map(f=>fs.readFileSync(f).toString('latin1')) : [];
  if(op===11) {
    head={value:-1,prev:null};cursor={value:-2,prev:head};tail={value:-3,prev:cursor,next:null};
    head.next=cursor;cursor.next=tail;
  }
  const start=hrtime.bigint();
  switch(op) {
    case 1: for(let i=0;i<n;i++) a[key(i)]=i;
            for(let i=0;i<n;i++) sum+=a[key(i)]; break;
    case 2: for(let i=0;i<n;i++) vector.push(key(i)); break;
    case 3: for(let i=0;i<n;i++) {
      const node={value:key(i),prev:tail,next:null};
      if(tail) tail.next=node; else head=node;
      tail=node;
    } break;
    case 4: for(let i=0;i<n;i++) map.set(key(i),i+1); break;
    case 5: for(let i=0;i<n;i++) sum+=Number(!set.has(key(i)+n)); break;
    case 6: for(let i=0;i<n;i++) sum+=1+text[key(i)&1].indexOf('\0x'); break;
    case 7: for(let i=0;i<n;i++) state=(state*1664525n+1013904223n)%2147483647n; break;
    case 8: a.sort(); break;
    case 9: copy=a.slice();break;
    case 10: for(let i=0;i<n;i++) {
      const node={value:key(i),prev:null,next:head};
      if(head) head.prev=node; else tail=node;
      head=node;
    }break;
    case 11: for(let i=0;i<n;i++) {
      const node={value:key(i),prev:cursor.prev,next:cursor};
      node.prev.next=node;cursor.prev=node;sum+=Number(node.value===key(i));
      node.prev.next=cursor;cursor.prev=node.prev;
    }break;
    case 13: for(let i=0;i<n;i++) real=(real+key(i))*0.5;break;
    case 15: copy.set(a);break;
    case 16: for(let i=0;i<n;i++){let k=key(i);sum+=1+material[0].indexOf(material[1+(k&1)],k&31);}break;
    default: throw Error('unknown case');
  }
  const ns=hrtime.bigint()-start;
  if(op===2) vector.forEach((x,i)=>{sum+=Number(x===key(i))});
  if(op===3) {let i=0;for(let e=head;e;e=e.next) sum+=Number(e.value===key(i++));}
  if(op===4) for(let i=0;i<n;i++) sum+=Number(map.get(key(i))===i+1);
  if(op===7) sum=Number(state);
  if(op===8) a.forEach((x,i)=>{sum+=Number(x===i)});
  if(op===9||op===15){copy[0]=-1;for(let i=0;i<n;i++)sum+=Number(a[i]===key(i)&&copy[i]===(i?key(i):-1));}
  if(op===10){let i=n;for(let e=head;e;e=e.next)sum+=Number(e.value===key(--i));}
  if(op===11 && (head.next!==cursor || cursor.prev!==head || cursor.next!==tail)) throw Error('cursor');
  if(op===13) sum=Math.trunc(real*1024);
  console.log(String(ns),(op===1||op===11)?2*n:n,sum);
}
for(let i=0;i<repeats;i++) sample();
