#!/bin/sh
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# PID 1 of a disposable Alpine guest with the extracted SDK under /opt.
export PATH=/opt/clyth-1.1.0/bin:/usr/lib/llvm20/bin:/bin:/usr/bin:/sbin:/usr/sbin
busybox mount -t devtmpfs devtmpfs /dev
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
exec </dev/console >/dev/console 2>&1
trap 'echo "Guest finished with status $?"; busybox poweroff -f' EXIT
set -ex
# Minimal initramfs images do not run udev or enter the distro init.
# Restore the links Bash uses for process substitution and Clyth streams.
busybox ln -s /proc/self/fd /dev/fd
busybox ln -s /proc/self/fd/0 /dev/stdin
busybox ln -s /proc/self/fd/1 /dev/stdout
busybox ln -s /proc/self/fd/2 /dev/stderr
mkdir -p /lab/tmp /lab/home /dev/pts
busybox mount -t devpts devpts /dev/pts
cd /lab
export HOME=/lab/home TMPDIR=/lab/tmp CLYTH_TOOLCHAIN_CACHE=/lab/cache
uname -m
file /opt/clyth-1.1.0/bin/clyth | grep ELF
bash /opt/clyth-1.1.0/lib/clyth/releases/*/libexec/audit_no_gnu_abi.sh /opt/clyth-1.1.0/bin/clyth
llvm-as --version
opt --version
llvm-objcopy --version
clyth --version
clythp --version
python3 -B - <<'PY'
import json,subprocess
def packet(method,**extra):
    body=json.dumps(dict(jsonrpc='2.0',method=method,**extra)).encode()
    return b'Content-Length: %d\r\n\r\n'%len(body)+body
wire=packet('initialize',id=1,params={'capabilities':{}})+packet('initialized',params={})
wire+=packet('shutdown',id=2)+packet('exit')
raw=subprocess.check_output(['clyth-lsp'],input=wire,timeout=60)
responses={}
while raw:
    header,raw=raw.split(b'\r\n\r\n',1)
    size=int(header.split(b':',1)[1].splitlines()[0])
    reply=json.loads(raw[:size])
    raw=raw[size:]
    if 'id' in reply:responses[reply['id']]=reply['result']
assert 'completionProvider' in responses[1]['capabilities'] and 2 in responses
print('ARM PASS editor handshake')
PY
clyth new hello
cd hello
grep copy-by-default project.json
clyth build
test "$(./app)" = 'Hello, world!'
echo 'ARM PASS project'
cat >main.clyth <<'CLY'
import clyth-parsers
import clyth-logging

int32 main() {
    TomlDocument app = new TomlDocument("name = 'Orbit'");
    Vector<int32> sizes = [1];
    Vector<int32> same = sizes;
    same[0] = 9;
    emitNumber(sizes[0]);
    stdout.println(app.value("name"));
    return 0;
}
CLY
clyth build
test "$(./app)" = 1Orbit
echo 'ARM PASS independent copy'
sed -i 's/copy-by-default/share-by-default/' project.json
clyth build
test "$(./app)" = 9Orbit
echo 'ARM PASS SDK imports and sharing'
clyth build /opt/clyth-1.1.0/share/clyth/stdlib/modules/clyth-math/examples/calculus.clyth -o maths
./maths
echo 'ARM PASS maths'
cat >check.clyth <<'CLY'
int32 main() {
    int32[] values = [11,22,33];
    array<int32> more = new array<int32>(4);
    more[1] = 213;
    int32 answer = values[2] + more[1];
    return answer-246;
}
CLY
# Leave enough evidence to distinguish code generation, linking and a
# blocked process on slow emulated hosts. Never sample application data.
(
    while sleep 90
    do
        echo 'ARM build progress'
        busybox ps -o pid,ppid,stat,comm || true
    done
) &
progress=$!
clyth build --debug check.clyth -o check
kill "$progress" || true
printf 'breakpoint add check.clyth:6\nstart\ninspect values\ninspect more\nresume\n' | cdb run ./check >debug.log 2>&1
cat debug.log
grep -F 'values[2] = 33' debug.log
grep -F 'more[1] = 213' debug.log
grep -F 'Program exit status 0' debug.log
echo 'ARM PASS debugger'
cat >nested.clyth <<'CLY'
int32 main() {
    Vector<int32> values = [4,13];
    Map<int32,Vector<int32>> rows=new Map<int32,Vector<int32>>();
    rows.putCopy(3,values);
    List<int32> nums = new List<int32>();
    nums.append(31);
    Map<int32,List<int32>> lists = new Map<int32,List<int32>>();
    lists.putCopy(4,nums);
    Set<int32> ids = new Set<int32>();
    ids.add(42);
    Map<int32,Set<int32>> sets = new Map<int32,Set<int32>>();
    sets.putCopy(5,ids);
    Map<int32,Map<int32,Vector<int32>>> index = new Map<int32,Map<int32,Vector<int32>>>();
    index.putCopy(6,rows);
    values[1]=7;
    return 0;
}
CLY
clyth build --debug nested.clyth -o nested
printf 'breakpoint add nested.clyth:16\nstart\ninspect index\ninspect lists\ninspect sets\ninspect values\nresume\n' | cdb run ./nested >nested.log 2>&1
cat nested.log
grep -F 'index[0].value[0].value[1] = 13' nested.log
grep -F 'lists[0].value[0] = 31' nested.log
grep -F 'sets[0].value[0] = 42' nested.log
grep -F 'values[1] = 7' nested.log
grep -F 'Program exit status 0' nested.log
echo 'ARM PASS nested collections'
cat >keys.clyth <<'CLY'
int32 calls=0;
struct Key : Protocols(Hashable,Equalable,Copyable<Key>) {
    int32 id;
    uintptr hash() { return hash_value(this.id); }
    bool equals(auto other) { return this.id==other.id; }
    Key deepCopy() { Key k=new Key(); k.id=this.id; return k; }
}
struct Custom : Protocols(Hashable,Equalable,Copyable<Custom>) {
    int32 id;
    string label;
    uintptr hash() { calls=calls+1; return cast<uintptr>(0); }
    bool equals(auto other) { return this.id==other.id; }
    Custom deepCopy() { Custom k=new Custom(); k.id=this.id; k.label=this.label; return k; }
}
int32 main() {
    Key key=new Key();
    key.id=89;
    Map<Key,int32> projected=new Map<Key,int32>();
    projected.put(key,23);
    Set<Key> ids=new Set<Key>();
    ids.add(key);
    Custom c=new Custom();
    c.id=41;
    c.label="cat";
    Map<Custom,string> animals=new Map<Custom,string>();
    animals.put(c,"tiger");
    Set<Custom> keys=new Set<Custom>();
    keys.add(c);
    c.id=19;
    c.label="dog";
    animals.put(c,"pug");
    keys.add(c);
    int32 count=calls;
    return calls-count;
}
CLY
clyth build --debug keys.clyth -o keys
printf 'breakpoint add keys.clyth:34\nstart\ninspect projected\ninspect ids\ninspect animals\ninspect keys\nresume\n' | cdb run ./keys >keys.log 2>&1
cat keys.log
grep -F 'projected[0].key.id = 89' keys.log
grep -F 'ids[0].id = 89' keys.log
grep -F 'animals[0].key.id = 41' keys.log
grep -F 'animals[1].value = "pug"' keys.log
grep -F 'keys[1].label = "dog"' keys.log
grep -F 'Program exit status 0' keys.log
echo 'ARM PASS record keys'
echo 'ARM SDK FINAL PASS'
