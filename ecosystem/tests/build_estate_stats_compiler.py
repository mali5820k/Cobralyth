#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Test-only generated-runtime counters. Never install this compiler as production."""
import argparse,os,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True);s=b/'source';shutil.copytree(r,s,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
f=s/'compiler/clyth/bootstrap-v1/internal/compiler/driver/toolchain.clyth';text=f.read_text();text=text.replace('static ClythEstate *estate_queue_head, *estate_queue_tail;','static size_t clyth_test_live_estates;\nstatic ClythEstate *estate_queue_head, *estate_queue_tail;');text=text.replace('else {estate_free_record_chunks(e);free(e);}','else {estate_free_record_chunks(e);--clyth_test_live_estates;free(e);}');text=text.replace('*e=(ClythEstate){.sustaining=1,.inline_left=2,.next_capacity=2};return e;','*e=(ClythEstate){.sustaining=1,.inline_left=2,.next_capacity=2};++clyth_test_live_estates;return e;');text=text.replace('void* clyth_estate_foreign_acquire(void* context){','''int64_t clyth_test_estate_stat(int32_t kind){estate_runtime_enter();size_t value=kind==0?clyth_test_live_estates:kind==1?estate_member_count:kind==2?estate_slot_count:kind==3?estate_member_capacity:estate_slot_capacity;estate_runtime_leave();return (int64_t)value;}
void* clyth_estate_foreign_acquire(void* context){''');f.write_text(text)
env=dict(os.environ,CLYTH_HOME=str(s),CLYTH_DISTRIBUTION_ROOT=str(s),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
with (b/'build.log').open('w') as log:subprocess.run([a.compiler.resolve(),'build',s/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth','--mecc=true','-j4','-o',b/'compiler'],env=env,cwd=s,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
print('TEST-ONLY ESTATE STATS COMPILER BUILT',flush=True)
