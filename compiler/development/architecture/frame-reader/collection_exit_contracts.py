# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check callbacks against the public Set and Map interfaces and actual accessor bodies."""
import hashlib

from borrow_probes import native_text

ENTRY = """struct Entry : Protocols(Hashable,Equalable,Copyable<Entry>) {
    int32 id;
    uintptr hash(){return hash_value(this.id);}
    bool equals(auto key){return key.id==this.id;}
    Entry deepCopy(){Entry out=new Entry();out.id=this.id;return out;}
}
struct Counter { int32 value; int32 count(){return this.value;} }
struct Misleading { Vector<int32> data; int32 count(){this.data.clear();return 0;} }
"""
VISITS = """import entries
void inspect(view<Set<Entry>> keys,view<Map<Entry,Entry>> rows,
    void(view<Set<Entry>>,view<Map<Entry,Entry>>) cb){cb(keys,rows);}
void observe(view<Set<Entry>> keys,view<Map<Entry,Entry>> rows){keys.size();rows.size();}
void inspectCounter(view<Counter> count,void(view<Counter>) preserves_backing cb){cb(count);}
void bump(view<Counter> count){count.value=13;}
void inspectOther(view<Misleading> data,void(view<Misleading>) cb){cb(data);}
void unsafeReader(view<Misleading> data){data.count();}
void unexpectedMutation(view<Set<Entry>> keys,view<Map<Entry,Entry>> rows){keys.clear();}
"""
BODY = """module-semantics: MODE-by-default
import entries
import inspection
int32 main(){
    Set<Entry> keys=new Set<Entry>(); Map<Entry,Entry> table=new Map<Entry,Entry>();
    Entry key=new Entry();key.id=17; Entry val=new Entry();val.id=23;
    keys.add(key);table.putCopy(key,val);
    KEYS alias=INIT keys; MAP rows=INIT table;
    Vector<Entry> snapshot=keys.values(); ITEM item=INIT snapshot[0];
    Entry copy=table.get(key);
    BODY
    return 0;
}
"""
CASES = {
    "snapshot-survives": ("""inspect(alias,rows,observe); alias.clear(); rows.clear();
        copy.id=42;item.id=9;
        if(keys.size()!=0 || table.size()!=0 || key.id!=17 || val.id!=23 ||
           snapshot[0].id!=9 || copy.id!=42){return 1;}""", None),
    "owned-get": ("""copy.id=18; Entry fresh=rows.get(key);
        if(fresh.id!=23 || copy.id!=18 || item.id!=17){return 2;}""", None),
    "snapshot-cleared": ("inspect(alias,rows,observe);snapshot.clear();item.id=3;", "CLY2101"),
    "false-table-reader": ("inspect(alias,rows,unexpectedMutation);","read-only"),
    "verified-scalar": ("Counter value=new Counter();inspectCounter(value,bump);if(value.value!=13){return 3;}",None),
    "false-accessor": ("Misleading value=new Misleading();inspectOther(value,unsafeReader);","read-only"),
}

def qualify_collections(run, compiler, work, styles):
    work.mkdir(exist_ok=True)
    args=[]
    for name,source in (("entries",ENTRY),("inspection",VISITS)):
        path=work/(name+".clyth");path.write_text(source);unit=path.with_suffix(".cmod")
        run(compiler,"build-module",path,"--name",name,*args,"-o",unit)
        args.extend(("--module",name+"="+str(unit)))
    results={};texts={}
    for style,mode,_,prefix in styles:
        source=BODY.replace("MODE",mode).replace("INIT ",prefix)
        for marker,kind in (("KEYS","Set<Entry>"),("MAP","Map<Entry,Entry>"),("ITEM","Entry")):
            source=source.replace(marker,"view<"+kind+">" if style=="full" else kind)
        for case,(body,error) in CASES.items():
            path=work/(case+"-"+style+".clyth");path.write_text(source.replace("BODY",body))
            exe=path.with_suffix("");result=run(compiler,"build",path,*args,"-o",exe,reject=error)
            if error:
                path.with_suffix(".log").write_text(result.stderr)
            else:
                run(exe);digest=hashlib.sha256(native_text(exe)).hexdigest()
                assert texts.setdefault(case,digest)==digest
            results[case+"/"+style]=error or 0
    return {"cases":results,"native_text":texts}

def qualify_hook_readers(run, compiler, work, styles):
    """Editing a live scalar never enters the element's user destructor."""
    work.mkdir(exist_ok=True)
    module=work/'hooks.clyth'
    module.write_text("""int32 releases=0;
struct Leaf {
    int32 value; Vector<int32> samples;
    constructor(Vector<int32> data){this.samples=data.transfer();}
    void on_free(){releases=releases+1;}
}
void mark(view<Vector<Leaf>> rows){rows[0].value=15;}
void visitLeaf(view<Vector<Leaf>> rows,void(view<Vector<Leaf>>) preserves_backing cb){cb(rows);}
int32 releaseCount(){return releases;}
""")
    unit=module.with_suffix('.cmod');run(compiler,'build-module',module,'--name','hooks','-o',unit)
    bindings=['--module','hooks='+str(unit)];tests={};text={}
    for style,mode,_,prefix in styles:
        ty='view<Leaf>' if style=='full' else 'Leaf'
        template=f'''module-semantics: {mode}-by-default
import hooks
void dispatch(view<Vector<Leaf>> values,void(view<Vector<Leaf>>) preserves_backing cb){{visitLeaf(values,cb);}}
int32 decode(){{
    Vector<Leaf> rows=new Vector<Leaf>();rows.push(new Leaf([2,3]));
    {ty} old={prefix}rows[0];dispatch(rows,mark);ACTION
    return old.value+old.samples[1];
}}
int32 main(){{int32 value=decode();if(releaseCount()!=1){{return 1;}}return value-18;}}
'''
        for label,action,error in [('write','',None),('clear','rows.clear();','CLY2101')]:
            source=work/(label+'-'+style+'.clyth');source.write_text(template.replace('ACTION',action))
            app=source.with_suffix('');res=run(compiler,'build',source,*bindings,'-o',app,reject=error)
            if error:source.with_suffix('.log').write_text(res.stderr)
            else:
                run(app);h=hashlib.sha256(native_text(app)).hexdigest();assert text.setdefault(label,h)==h
            tests[label+'/'+style]=error or 18
    # Arbitrary destructor side effects cannot be certified by the visitor grammar.
    source=work/'unverified-destructor.clyth'
    source.write_text('import hooks\nvoid remove(view<Vector<Leaf>> values){values.clear();}')
    bad=run(compiler,'build-module',source,'--name','unchecked',*bindings,'-o',source.with_suffix('.cmod'),reject='verified cleanup effects')
    source.with_suffix('.log').write_text(bad.stderr)
    return {'cases':tests,'native_text':text,'unverified_destructor_rejected':True}


def qualify_table_key_borrows(run, compiler, work, styles):
    """Map and Set borrow keys at their API and own independent stored keys."""
    work.mkdir(exist_ok=True)
    dependencies=[]
    for name,src in (("keys",ENTRY),("membership","import keys\n"+'bool lookup(view<Entry> key,view<Map<Entry,Entry>> rows,view<Set<Entry>> names){\n    return rows.contains_key(key) && names.contains(key);\n}')):
        path=work/(name+".clyth")
        unit=path.with_suffix(".cmod")
        path.write_text(src)
        run(compiler,"build-module",path,"--name",name,*dependencies,"-o",unit)
        dependencies.extend(("--module",name+"="+str(unit)))
    cases={}
    native=None
    for style,mode,_,pref in styles:
        v="view<Entry>" if style=="full" else "Entry"
        source=f"""module-semantics: {mode}-by-default
import keys
import membership
int32 main(){{
 Map<Entry,Entry> rows=new Map<Entry,Entry>();Set<Entry> names=new Set<Entry>();
 Vector<Entry> inputs=new Vector<Entry>();inputs.push(new Entry());{v} key={pref}inputs[0];
 key.id=35;Entry value=new Entry();value.id=61;rows.putCopy(key,value);names.add(key);
 if(!lookup(key,rows,names)){{return 1;}}
 key.id=36;value.id=62;Entry original=new Entry();original.id=35;
 if(lookup(key,rows,names) || !lookup(original,rows,names)){{return 2;}}
 Entry fromTable=rows.get(original);if(fromTable.id!=61){{return 3;}}
 rows.remove(original);names.remove(original);if(key.id!=36 || original.id!=35){{return 4;}}
 ACTION
 return 0;
}}
"""
        for name,action,expected in (
            ("preserved","",None),
            ("expired","inputs.clear();if(lookup(key,rows,names)){return 5;}","CLY2101"),
        ):
            path=work/(name+"-"+style+".clyth")
            path.write_text(source.replace("ACTION",action))
            app=path.with_suffix("")
            result=run(compiler,"build",path,*dependencies,"-o",app,reject=expected)
            if expected:
                assert "'key'" in result.stderr and "Backing lifetime ended here" in result.stderr
                path.with_suffix(".log").write_text(result.stderr)
            else:
                run(app)
                digest=hashlib.sha256(native_text(app)).hexdigest()
                assert native is None or native==digest
                native=digest
            cases[name+"/"+style]=expected or 0
    return {"cases":cases,"native_text":native}
