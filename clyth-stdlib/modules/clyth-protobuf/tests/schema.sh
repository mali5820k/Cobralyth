#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set -eu
cd "$(dirname "$0")/.."
p=$PWD
mkdir -p .build
w=$(mktemp -d "$PWD/.build/schema.XXXXXXXX")
trap 'rm -rf -- "$w"' EXIT
export TMPDIR="$w" PYTHONDONTWRITEBYTECODE=1
cp tools/protoc-gen-clyth "$w/plugin"
chmod +x "$w/plugin"
cp tests/all.proto examples/schema/events.proto "$w/"
clythc build-module . --name clyth-protobuf --no-packages -o "$w/pb.cmod"
cd "$w"
python3 -m grpc_tools.protoc -I. --plugin=protoc-gen-clyth="$w/plugin" --clyth_out=. --python_out=. events.proto
cat events.clyth "$p/examples/schema/main.clyth" > sample.clyth
clythc build sample.clyth --module clyth-protobuf=pb.cmod --no-packages -o sample
./sample
python3 - <<'PY'
from events_pb2 import Event
assert Event(id=150,label="ready",active=True,readings=[-65,7],tags=["blue",""]).SerializeToString()==open("event.bin","rb").read()
PY
echo 'syntax="proto3"; message Unsupported { map<string,string> labels = 1; }' > invalid.proto
if python3 -m grpc_tools.protoc -I. --plugin=protoc-gen-clyth="$w/plugin" --clyth_out=. invalid.proto 2>error; then exit 1; fi
grep -q 'map' error
python3 -m grpc_tools.protoc -I. --plugin=protoc-gen-clyth="$w/plugin" --clyth_out=. --python_out=. all.proto
cat >> all.clyth <<'EOF'
int32 main() {
    Vector<uint8> input=new Vector<uint8>();
    if (readBytes("all.bin",input)<0) { return 1; }
    PbAll m=decodePbAll(string_from_bytes(input));
    if (m.p_a!=-123 || m.p_c!=4294967295 || m.p_i!=-9 || m.p_j!=-1000 || m.p_p.size()!=3 || m.p_p[1]) { return 2; }
    if (writeFile("again.bin",m.encode())<0) { return 3; }
    return 0;
}
EOF
python3 - <<'PY'
from all_pb2 import All
open('all.bin','wb').write(All(a=-123,b=-2**63,c=2**32-1,d=2**64-1,e=-10,f=-2**63,g=101,h=202,i=-9,j=-1000,k=True,l=b'\0\xff',m='test',n=[2,4],o=[999],p=[True,False,True],q=[-1,5],r=[-9,2**63-1]).SerializeToString())
PY
clythc build all.clyth --no-packages --module clyth-protobuf=pb.cmod -o allcheck
./allcheck
cmp all.bin again.bin
echo "all schema types passed"
cat events.clyth > payload.clyth
cat >>payload.clyth <<'EOF'
int32 main() {
    Vector<uint8> input=new Vector<uint8>();
    if (readBytes("payload.bin",input)<0) { return 1; }
    PbEvent m=decodePbEvent(string_from_bytes(input));
    if (writeFile("encoded.bin",m.encode())<0) { return 2; }
    return 0;
}
EOF
for mode in copy share; do
    { echo "module-semantics: $mode-by-default"; cat payload.clyth; } > "$mode.clyth"
    clythc build "$mode.clyth" --no-packages --module clyth-protobuf=pb.cmod -o "$mode-payload"
done
python3 - <<'PY'
from events_pb2 import Event
import subprocess
from pathlib import Path
for n in (0,1,63,64,127,128,129,256,4096,65536):
    data=Event(id=150,label='ready',active=True,readings=[-65,7],payload=bytes(i%256 for i in range(n)),tags=['blue','']).SerializeToString()
    Path('payload.bin').write_bytes(data)
    for mode in ('copy','share'):
        Path('encoded.bin').unlink(missing_ok=True)
        subprocess.run(['./'+mode+'-payload'],check=True)
        assert Path('encoded.bin').read_bytes()==data,(mode,n)
print('10 generated payload boundaries matched in both modes')
PY
# The first byte of the next field must not complete a truncated packed value.
cat events.clyth > limits.clyth
cat >>limits.clyth <<'EOF'
int32 main() {
    Vector<uint8> cut=[26,1,128,32,1];
    bool caught=false;
    try { PbEvent bad=decodePbEvent(string_from_bytes(cut)); }
    catch (ProtoError.Truncated e) { caught=true; }
    if (!caught) { return 1; }
    Vector<uint8> mixed=[26,0,24,2,26,2,3,4,32,1,24,8,26,0];
    PbEvent m=decodePbEvent(string_from_bytes(mixed));
    if (!m.p_active || m.p_readings.size()!=4) { return 2; }
    if (m.p_readings[0]!=1 || m.p_readings[1]!=-2 || m.p_readings[2]!=2 || m.p_readings[3]!=4) { return 3; }
    return 0;
}
EOF
clyth-memcheck limits.clyth --module clyth-protobuf=pb.cmod --no-packages
echo "packed field bounds and mixed wire forms passed"
# Exercise single-byte length backpatching and the full size pass on either side of each cutoff.
cat > batch.proto <<'EOF'
syntax = "proto3";
message Batch {
  repeated sint32 delta = 1;
  repeated int32 signed_value = 2;
  repeated uint64 magnitude = 3;
  repeated sint64 wide_delta = 4;
  repeated fixed32 words = 5;
  repeated bytes blobs = 6;
  repeated string labels = 536870911;
}
EOF
python3 -m grpc_tools.protoc -I. --plugin=protoc-gen-clyth="$w/plugin" --clyth_out=. --python_out=. batch.proto
cat >>batch.clyth <<'EOF'
int32 main() {
    Vector<uint8> input=new Vector<uint8>();
    if (readBytes("batch.bin",input)<0) { return 1; }
    PbBatch m=decodePbBatch(string_from_bytes(input));
    if (writeFile("out.bin",m.encode())<0) { return 2; }
    return 0;
}
EOF
for mode in copy share; do
    { echo "module-semantics: $mode-by-default"; cat batch.clyth; } > "$mode.clyth"
    clythc build "$mode.clyth" --no-packages --module clyth-protobuf=pb.cmod -o "$mode-batch"
done
python3 - <<'PY'
from batch_pb2 import Batch
from pathlib import Path
import subprocess
for n in (0,1,12,13,25,26,127,128,256):
    for v in (0,1,2**31-1):
        data=Batch(delta=[-v-1]*n,signed_value=[-v-1]*n,magnitude=[2**64-1]*n,
                   wide_delta=[-2**63]*n, words=[v]*n, blobs=[b'',b'\0\xff'], labels=['','café']).SerializeToString()
        Path('batch.bin').write_bytes(data)
        for mode in ('copy','share'):
            Path('out.bin').unlink(missing_ok=True)
            subprocess.run(['./'+mode+'-batch'],check=True)
            assert Path('out.bin').read_bytes()==data,(mode,n,v)
print('27 packed and high-tag cases matched in both modes')
PY
