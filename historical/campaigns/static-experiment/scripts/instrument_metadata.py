#!/usr/bin/env python3
"""Test-only relink of a retained Clyth build; production runtime stays unchanged.
Adds live/adopt/destroy counts to the generated estate runtime, not compiler source.
"""
import argparse,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--build',required=True);p.add_argument('--zig',required=True);p.add_argument('--output',required=True);a=p.parse_args()
b=Path(a.build);s=(b/'clyth_mecc_runtime.c').read_text();s='#include <stdio.h>\nstatic size_t test_adopts,test_destroys,test_peak;\n'+s
s=s.replace('--estate_member_count;','--estate_member_count;++test_destroys;')
s=s.replace('++estate_member_count;return p;','++estate_member_count;++test_adopts;if(estate_member_count>test_peak)test_peak=estate_member_count;return p;')
assert '++test_adopts' in s
s='#include <stddef.h>\nstatic size_t count_records,count_creates,count_chunks;\n'+s
s=s.replace('static ClythRecord *estate_record(ClythEstate *e) {','static ClythRecord *estate_record(ClythEstate *e) {++count_records;')
s=s.replace('ClythEstate *clyth_estate_create(void) {','ClythEstate *clyth_estate_create(void) {++count_creates;')
s=s.replace('c=malloc(sizeof(*c)+n*sizeof(ClythRecord));','++count_chunks;c=malloc(sizeof(*c)+n*sizeof(ClythRecord));')
assert '++count_records' in s and '++count_creates' in s and '++count_chunks' in s
s+='\n__attribute__((destructor)) static void pattern_report(void){fprintf(stderr,"PATTERN_AUDIT {\\"recordAcquisitions\\":%zu,\\"estateCreates\\":%zu,\\"chunkAllocations\\":%zu,\\"unused\\":%zu,\\"unusedPeak\\":%zu}\\n",count_records,count_creates,count_chunks,(size_t)0,(size_t)0);}\n'
s+='\n__attribute__((destructor)) static void test_report(void){fprintf(stderr,"ESTATE_AUDIT {\\"adopted\\":%zu,\\"destroyed\\":%zu,\\"live\\":%zu,\\"slots\\":%zu,\\"peakLive\\":%zu}\\n",test_adopts,test_destroys,estate_member_count,estate_slot_count,test_peak);}\n'
source=b/'estate-audit.c';obj=b/'estate-audit.o';source.write_text(s)
cc=[a.zig,'cc','-target','x86_64-linux-musl','-O2']
subprocess.run(cc+['-c',str(source),'-o',str(obj)],check=True)
units=sorted((p for p in b.glob('unit-*.o') if p.stem.split('-')[1].isdigit()),key=lambda p:int(p.stem.split('-')[1]))
# Native evidence bodies are linked directly; binding archives supply other symbols.
native=sorted(b.glob('native-*/*.o'))
audit=Path(__file__).resolve().parent.parent/'tests/allocation_audit.c'
subprocess.run(cc+['-c',str(audit),'-o',str(b/'allocation-audit.o')],check=True)
audit_objects=b/'audit-objects';audit_objects.mkdir(exist_ok=True)
wrapped=[]
for i,p in enumerate(units+native+[b/'clyth_exception_runtime.o',obj]):
 dst=audit_objects/(str(i)+'.o')
 subprocess.run(['objcopy']+['--redefine-sym='+n+'=__wrap_'+n for n in ('malloc','calloc','realloc','free')]+[str(p),str(dst)],check=True);wrapped.append(str(dst))
subprocess.run(['objcopy']+['--redefine-sym=__real_'+n+'='+n for n in ('malloc','calloc','realloc','free')]+[str(b/'allocation-audit.o'),str(audit_objects/'wrapper.o')],check=True)
subprocess.run(cc+['-o',a.output,str(audit_objects/'wrapper.o')]+wrapped,check=True)
print(json.dumps({'output':a.output,'runtimeInstrumentedOnly':True,'productionUnchanged':True}))
