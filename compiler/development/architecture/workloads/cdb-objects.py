#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Validate live object metadata, replay isolation and desktop attachment."""
import sys,os,select,struct,subprocess as sp,time,tempfile,json
from pathlib import Path
sdk=Path(sys.argv[1]).resolve()/'bin'
tmp=tempfile.TemporaryDirectory(dir=Path.cwd())
os.chdir(tmp.name)
Path('live.clyth').write_text('''struct Order {
    private int64 balance;
    private string label;
    constructor(int64 amount) {
        this.balance = amount;
        this.label = "ready";
    }
    int64 total() {
        return this.balance;
    }
}
int32 main() {
    Order order = new Order(1299);
    int64 value = order.total();
    int32 count = 0;
    while (count < 900000000) {
        count = count + 1;
    }
    return 0;
}
''')
Path('inspect.clyth').write_text('''struct Price {
    int32 cents;
    string name;
}
struct Cart {
    int32 count;
    Vector<Price> prices;
    Vector<int32> ids;
    Price selected;
}
int32 main() {
    Cart order = new Cart();
    Price item = new Price();
    item.cents = 123;
    item.name = "pear";
    order.selected = item.transfer();
    order;
    order.count = 1;
    return 0;
}
''')
Path('vec.clyth').write_text('''struct Price {
    int32 cents;
    string name;
}
int32 main() {
    Vector<Price> items = new Vector<Price>();
    Price item = new Price();
    item.cents = 123;
    item.name = "pear";
    items.push(item.transfer());
    items.size();
    Vector<string> labels = ["xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxtail"];
    labels.size();
    return 0;
}
''')
Path('large.clyth').write_text('''int32 main() {
    Vector<int32> values = new Vector<int32>();
    int32 i = 0;
    while (i < 2048) {
        values.push(i);
        i = i + 1;
    }
    view<Vector<int32>> other = values;
    other[2047] = 98765;
    return 0;
}
''')
Path('tables.clyth').write_text('''int32 main() {
    Map<int32,int32> table = new Map<int32,int32>();
    table.put(12, 471);
    Set<int32> ids = new Set<int32>();
    ids.add(123);
    List<int32> nums = new List<int32>();
    nums.append(56);
    nums.append(67);
    nums;
    ids;
    table;
    table.size();
    ids.size();
    return 0;
}
''')
Path('generic.clyth').write_text('''struct Box<T> {
    T value;
    constructor(T input) { this.value = input; }
}
struct Pair<A, B> {
    A left;
    B right;
    constructor(A a, B b) { this.left = a; this.right = b; }
}
int32 main() {
    Box<int32> box = new Box<int32>(42);
    Pair<int64, string> pair = new Pair<int64, string>(123, "ok");
    int32 x = box.value;
    box = new Box<int32>(7);
    x = x + box.value;
    return x - 49;
}
''')
Path('linear.clyth').write_text('''struct Job {
    private int32 value;
    constructor(int32 n) { this.value = n; }
    int32 read() { return this.value; }
}
Job build(int32 n) {
    return new Job(n);
}
int32 main() {
    Job job = new Job(1);
    view<Job> alias = job;
    job;
    alias;
    int32 before = alias.read();
    job = build(12);
    job;
    int32 result = job.read();
    job;
    return result + job.read() - 24;
}
''')
Path('nested.clyth').write_text('''struct Pocket<T> {
    T value;
}
struct Cell<T> {
    T value;
}
int32 main() {
    Pocket<Cell<int32>> item = new Pocket<Cell<int32>>();
    item.value = new Cell<int32>();
    item.value.value = 58;
    Vector<Cell<int32>> cells = new Vector<Cell<int32>>();
    Cell<int32> one = new Cell<int32>();
    one.value = 29;
    cells.push(one);
    return item.value.value - 58;
}
''')
Path('alias.clyth').write_text('''struct Box<T> {
    private T value;
    constructor(T n) { this.value = n; }
    T get() { return this.value; }
}
int32 main() {
    Box<int32> a = new Box<int32>(1);
    Box<int32> b = new Box<int32>(5);
    view<Box<int32>> selected = a;
    int32 first = selected.get();
    selected = b;
    int32 second = selected.get();
    a = new Box<int32>(7);
    return first + second + selected.get() + a.get() - 18;
}
''')
Path('copy.clyth').write_text('''int32 main() {
    Vector<int32> source = [3];
    Vector<int32> duplicate = source;
    source = [7];
    return duplicate[0] + source[0] - 10;
}
''')
Path('compound.clyth').write_text('''struct Crate<T> {
    T contents;
}
int32 main() {
    Crate<Vector<int32>> crate = new Crate<Vector<int32>>();
    crate.contents.push(91);
    Crate<Map<int32,int32>> lookup = new Crate<Map<int32,int32>>();
    lookup.contents.put(7,41);
    return crate.contents[0] - 91;
}
''')
Path('branch.clyth').write_text('''struct Job {
    private int32 value;
    constructor(int32 n) { this.value = n; }
    int32 read() { return this.value; }
}
Job build(int32 n) {
    return new Job(n);
}
int32 main() {
    Job job = new Job(1);
    view<Job> alias = job;
    job;
    alias;
    int32 before = alias.read();
    job = build(12);
    job;
    int32 result = job.read();
    if (before == 1) {
        job = build(33);
    }
    job;
    return result + job.read() - 45;
}
''')
Path('choose.clyth').write_text('''struct Box<T> {
    private T value;
    constructor(T n) { this.value = n; }
    T get() { return this.value; }
}
int32 main() {
    Box<int32> a = new Box<int32>(1);
    Box<int32> b = new Box<int32>(5);
    view<Box<int32>> selected = a;
    int32 first = selected.get();
    if (first == 1) {
        selected = b;
    }
    int32 second = selected.get();
    return first + second + selected.get() - 11;
}
''')
Path('shelves.clyth').write_text('''struct Row : Protocols(Copyable<Row>) {
    int32 number;
    string text;
    Row deepCopy() { Row dup=new Row(); dup.number=this.number; dup.text=this.text; return dup; }
}
int32 main() {
    Map<int32,Row> map=new Map<int32,Row>();
    Row row=new Row();
    row.number=34;
    row.text="pear";
    map.putCopy(7,row);
    Map<int32,Row> duplicate=map.deepCopy();
    map.putCopy(8,row);
    row.number=99;
    Map<string,string> headers=new Map<string,string>();
    headers.put("color","amber");
    Set<string> names=new Set<string>();
    names.add("Kim");
    List<string> labels=new List<string>();
    labels.append("first");
    return row.number - 99;
}
''')
Path('layout.clyth').write_text('''struct Token : Protocols(Copyable<Token>) {
    int32 code;
    Token deepCopy() { Token out=new Token(); out.code=this.code; return out; }
}
struct Bag : Protocols(Copyable<Bag>) {
    Vector<int32> fields;
    Bag deepCopy() { Bag out=new Bag(); out.fields=this.fields.deepCopy(); return out; }
}
int32 main() {
    Token token=new Token();
    token.code=73;
    List<Token> tokens=new List<Token>();
    tokens.appendCopy(token);
    Map<int32,Token> small=new Map<int32,Token>();
    small.putCopy(1,token);
    Bag bag=new Bag();
    bag.fields.push(83);
    Map<int32,Bag> bags=new Map<int32,Bag>();
    bags.putCopy(7,bag);
    token.code=0;
    bag.fields[0]=0;
    return 0;
}
''')
Path('replace.clyth').write_text(Path('branch.clyth').read_text().replace('build(33)','new Job(33)'))
Path('directories.clyth').write_text('''int32 main() {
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
''')
Path('keys.clyth').write_text('''int32 calls=0;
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
''')
Path('fixed.clyth').write_text('''int32 main() {
    int32[] values = [11,22,33];
    array<int32> more = new array<int32>(4);
    more[1] = 213;
    int32 answer = values[2] + more[1];
    return answer-246;
}
''')
def build(name):
 sp.run([sdk/'clyth','build','--debug',name+'.clyth','-o','t'+name],check=True,timeout=200)
 assert json.loads(Path('t'+name+'.cdb.json').read_text())['liveTypes']
 assert b'.clyth.types' in sp.check_output(['readelf','-SW','t'+name])
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=2) as pool:
 list(pool.map(build,['live','inspect','vec','large','tables','generic','linear','nested','alias','copy','compound','branch','replace','choose','shelves','layout','fixed','directories','keys']))
def check(name,stop,commands,expect,action='resume'):
 line=next(i for i,row in enumerate(Path(name+'.clyth').read_text().splitlines(),1) if row.strip()==stop)
 out=sp.check_output([sdk/'cdb','--record',name+'.rec','run','./t'+name],input=f'breakpoint add {name}.clyth:{line}\nstart\n'+commands+'\n'+action+'\n',text=True,timeout=15)
 print(out)
 assert all(x in out for x in expect),expect
 if action=='resume':assert 'Program exit status 0' in out
check('inspect','return 0;','inspect order',['order.selected.cents = 123','order.prices.size = 0','order.selected.name = "pear"'])
check('live','return this.balance;','inspect this',['this.label = "ready"','this.balance = 1299'],'exit')
check('vec','return 0;','show items[0].name\ninspect labels[0]',['items[0].name = "pear"','x'*80+'tail'])
check('layout','return 0;','inspect tokens\ninspect small\ninspect bags',['tokens[0].code = 73','small[0].value.code = 73','bags[0].value.fields[0] = 83'])
check('directories','return 0;','inspect rows\ninspect lists\ninspect sets\ninspect index\ninspect values',
      ['rows[0].value[1] = 13','lists[0].value[0] = 31','sets[0].value[0] = 42',
       'index[0].value[0].value[1] = 13','values[1] = 7'])
# The custom keys deliberately collide. Inspecting them must not invoke hash()
# in the paused program. The return value checks its invocation count.
check('keys','return calls-count;','inspect projected\ninspect ids\ninspect animals\ninspect keys',
      ['projected[0].key.id = 89','projected[0].value = 23','ids[0].id = 89',
       'animals[0].key.id = 41','animals[0].key.label = "cat"','animals[0].value = "tiger"',
       'animals[1].key.id = 19','animals[1].value = "pug"','keys[1].label = "dog"'])
check('fixed','return answer-246;','inspect values\ninspect more',['values.size = 3','values[2] = 33','more[1] = 213','more[3] = 0'])
check('tables','return 0;','inspect table\nshow ids\ninspect nums',['table[0].key = 12','table[0].value = 471','ids[0] = 123','nums[0] = 56','nums[1] = 67'])
check('large','return 0;','show values[2047]\ninspect other[2047]\ninspect other[2048]\nstep backward\ninspect values',['values[2047] = 98765','other[2047] = 98765','unavailable live path','inspect needs the live reporting thread'],'exit')
assert b'98765' not in Path('large.rec').read_bytes().split(b'\nR ')[-1]
check('compound','return crate.contents[0] - 91;','inspect crate\ninspect lookup',['crate.contents[0] = 91','lookup.contents[0].key = 7','lookup.contents[0].value = 41'])
check('nested','return item.value.value - 58;','inspect item\ninspect cells',['item.value.value = 58','cells[0].value = 29'])
check('copy','return duplicate[0] + source[0] - 10;','inspect duplicate\ninspect source',['duplicate[0] = 3','source[0] = 7'])
def follow(name, steps):
    # Each stop must report the current root. A value seen at a different
    # breakpoint must never satisfy this stop's assertion.
    commands=''.join(f'breakpoint add {name}.clyth:{line}\n' for line,_,_ in steps)+'start\n'
    commands+=''.join(cmd+'\nresume\n' for _,cmd,_ in steps)
    out=sp.check_output([sdk/'cdb','run','./t'+name],input=commands,text=True,timeout=15)
    print(out)
    chunks=out.split('  main  Thread 1')[1:]
    assert len(chunks)==len(steps) and 'Program exit status 0' in out
    for chunk,(_,_,expected) in zip(chunks,steps):
        assert all(v in chunk for v in expected),chunk
follow('generic',[(13,'inspect box\ninspect pair',['box.value = 42','pair.left = 123','pair.right = "ok"']),
                  (15,'inspect box',['box.value = 7'])])
follow('linear',[(14,'inspect job\ninspect alias',['job.value = 1','alias.value = 1']),
                 (17,'inspect job\ninspect alias',['job.value = 12','unavailable live path'])])
follow('alias',[(10,'inspect selected',['selected.value = 1']),
                (12,'inspect selected',['selected.value = 5']),
                (14,'inspect selected\ninspect a',['selected.value = 5','a.value = 7'])])
# A private field cannot be injected into the application's source.
# It is readable at the current live stop only, never retroactively.
cmd='breakpoint add alias.clyth:10\nbreakpoint add alias.clyth:12\nvariable add chosen selected.value\nstart\nvariables\nresume\nvariables\nstep backward\nvariables\nlive\nvariables\nresume\n'
out=sp.check_output([sdk/'cdb','--record','private.rec','run','./talias'],input=cmd,text=True,timeout=15)
print(out)
assert out.count('chosen   live   selected.value = 1')==2
assert out.count('chosen   live   selected.value = 5')==4
assert out.count('chosen   <unavailable at this stop>')==2
assert 'Program exit status 0' in out
out=sp.check_output([sdk/'cdb','replay','private.rec'],input='variable add chosen selected.value\nstart\nvariables\nexit\n',text=True,timeout=15)
print(out)
assert 'chosen   live' not in out and 'chosen   <unavailable at this stop>' in out
cmd='breakpoint add linear.clyth:14\nbreakpoint add linear.clyth:17\nvariable add latest job.value\nvariable add old alias.value\nstart\nresume\nresume\n'
out=sp.check_output([sdk/'cdb','run','./tlinear'],input=cmd,text=True,timeout=15)
print(out)
assert 'latest   live   job.value = 1\n' in out and 'latest   live   job.value = 12\n' in out
assert 'old   live   alias.value = 1' in out and 'old   <unavailable at this stop>' in out
assert 'Program exit status 0' in out
for file in ['tlive.cdb.json','live.clyth']: Path(file).unlink()
def frame(i=0):
 if i:
    q.stdin.write(struct.pack('<7i',1,i,0,0,0,1160,760));q.stdin.flush()
 assert select.select([q.stdout],[],[],8)[0]
 n=q.stdout.read(4)
 assert len(n)==4,n
 data=q.stdout.read(int.from_bytes(n,'little'))
 assert b'Detach' in data and b'Restart' not in data and b'Attached / paused' in data,data[:300]
 assert b'order.balance = 1299' in data and b'order.label = "ready"' in data, data[-1150:]
 print('Private balance 1299, label ready, attached controls verified')
 return data
p=sp.Popen(['./tlive'],env=dict(os.environ,CLYTH_CDB_ATTACH='1'))
try:
 time.sleep(.08)
 for repeat in range(2):
    with sp.Popen([sdk/'cdb-record','--attach-desktop',str(p.pid)],stdin=sp.PIPE,stdout=sp.PIPE) as q:
        try:
            assert b'live.clyth' in frame()
            frame(81)
            frame(82)
            q.stdin.write(struct.pack('<7i',1,36,0,0,0,1160,760));q.stdin.flush()
            assert q.wait(timeout=6)==0
        finally:
            if q.poll() is None:q.kill()
    time.sleep(.03)
    assert p.poll() is None
 print('Two successful desktop attachments and clean detachments.')
finally:
 p.terminate();p.wait()

for case in ['branch','replace']:
    follow(case,[(19,'inspect job',['job.value = 12']),(21,'inspect job',['job.value = 33'])])
follow('choose',[(12,'inspect selected',['selected.value = 1']),(14,'inspect selected',['selected.value = 5'])])
check('shelves','return row.number - 99;','inspect map\ninspect duplicate\ninspect headers\ninspect names\ninspect labels',
      ['map.size = 2','duplicate.size = 1','duplicate[0].key = 7','duplicate[0].value.number = 34','duplicate[0].value.text = "pear"',
       'headers[0].key = "color"','headers[0].value = "amber"','names[0] = "Kim"','labels[0] = "first"'])
