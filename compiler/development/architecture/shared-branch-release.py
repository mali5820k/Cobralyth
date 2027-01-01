#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check both incoming paths independently, including destructor identity and order."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import subprocess
import sys

compiler = Path(sys.argv[1]).resolve()
work = Path(sys.argv[2]).resolve()
work.mkdir(exist_ok=True, parents=True)

header="""module-semantics: share-by-default
int32 drops=0;
int32 frees=0;
struct Meter {
    int32 value;
    void on_free(){ drops=drops*10+this.value; frees=frees+1; }
}
exception Stop;
Meter make() { return new Meter(); }
view<Meter> identity(view<Meter> source) { return source; }
"""
pair="""Meter a=new Meter(); a.value=1;
    Meter b=new Meter(); b.value=2;
    ALIAS selected=FROM a;
"""
choose=pair+"""    if (flag) { selected=b; }
    a=null;
"""
nested="""Meter a=new Meter(); a.value=1;
    if (flag) {
        ALIAS inner=FROM a;
        ALIAS next=FROM inner;
        a=null;
        inner=null;
        next.value=4;
        if (drops!=0) { return 99; }
        END
    }
    TAIL"""

# The expected pair for each input is (return value, decimal drop trace).
# Each destructor appends one digit. The counter independently checks zero
# values and repeated destruction. None means a Stop must reach the caller.
def run(body, yes, no, ny=2, nn=2):
    def arm(expected, flag):
        value, trace = expected
        call = f'exercise({str(flag).lower()})'
        if value is None:
            test = f'try {{ return {call}+99; }} catch (Stop e) {{ }}'
        else:
            test = f'if ({call}!={value}) {{ return 1; }}'
        return test + f' if (drops!={trace} || frees!={ny if flag else nn}) {{ return 2; }}'

    return ('int32 exercise(bool flag) {\n    ' + body + '\n}\nint32 main() {\n    '
            + arm(yes, True) + '\n    drops=0; frees=0;\n    ' + arm(no, False)
            + '\n    return 0;\n}')


cases = {}


def pos(name, *args):
    cases[name] = (run(*args), None)


def neg(name, body, error='CLY2101'):
    cases[name] = (run(body, (1, 1), (1, 1)), error)


read="""    int32 before=drops;
    selected.value=selected.value+3;
    return before*10+selected.value;"""
pos('choose',choose+read,(15,15),(4,24))
pos('two-arms',choose.replace('selected=b; }','selected=b; } else { selected=a; }')+read,(15,15),(4,24))
pos('end-selected',choose+'selected.value=3; selected=null; return drops;',(1,13),(3,32))
pos('both-cleared',choose+'b=null; selected.value=3; return drops;',(1,13),(2,23))
pos('rebind',choose+'selected=b; return drops*10+selected.value;',(12,12),(12,12))
# Clearing an unaliased owner frees 1 immediately and reuses the first slot.
# With an alias, the replacement gets a fresh slot after b.
pos('reinitialize',choose+'a=new Meter(); a.value=3; return selected.value;',(2,123),(1,321),3,3)
pos('throw',choose+'selected.value=4; raise Stop("unwind");',(None,14),(None,24))
pos('nested',nested.replace('END','return next.value;').replace('TAIL','return a.value;'),(4,4),(1,1),1,1)
pos('nested-end',nested.replace('END','next=null; return drops;').replace('TAIL','return a.value;'),(4,4),(1,1),1,1)
pos('nested-through',nested.replace('END','').replace('TAIL','return drops;'),(4,4),(0,1),1,1)
pos('nested-throw',nested.replace('END','raise Stop("unwind");').replace('TAIL','return a.value;'),(None,4),(1,1),1,1)
pos('outer-alias',nested.replace('if (flag)', 'ALIAS kept=FROM a; if (flag)').replace('END','').replace('TAIL','return kept.value;'),(4,4),(1,1),1,1)
pos('nested-choice',pair+'''if (flag) { selected=b; ALIAS local=FROM selected; b=null; local.value=5; }
    else { ALIAS other=FROM a; a=null; other.value=4; }
    return selected.value;''',(5,51),(4,24))
pos('replace-selected',choose+'b=new Meter(); b.value=3; return selected.value;', (2,132), (1,231), 3,3)
pos('replaced-one-arm',pair+'if (flag) { selected=b; } a=new Meter(); a.value=3; b=null; return selected.value;', (2,123), (1,231), 3,3)
neg('cleared-name',choose+'return a.value;', 'CLY2103')
neg('nested-ended',nested.replace('END','next=null; return next.value;').replace('TAIL','return 1;'),'CLY2103')
neg('nested-stale',nested.replace('END','').replace('TAIL','return a.value;'),'CLY2103')
neg('scope-exit',nested.replace('END','').replace('TAIL','return next.value;'),'CLY1102')
cases['escape']=('view<Meter> outside(bool flag) { '+choose+'return selected; } int32 main(){ return 0; }','outlives')
cases['nested-escape']=('view<Meter> outside(bool flag) { Meter a=new Meter(); if (flag) { ALIAS x=FROM a; a=null; return x; } return a; } int32 main(){ return 0; }','outlives')
pos('nested-reinit',nested.replace('END','a=new Meter(); a.value=7;').replace('TAIL','return a.value;'),(7,47),(1,1),2,1)
pos('nested-terminal',pair+'''if (flag) {
    if (a.value==1) { ALIAS local=FROM b; b=null; local.value=5; return local.value; }
}
return selected.value;''',(5,51),(1,21))
pos('conditional-end',pair+'if(flag){a=null;} selected=null;return drops;',(1,12),(0,21))
pos('returned-alias',choose+'ALIAS saved=FROM identity(selected); selected=null; saved.value=6; return drops;', (1,16),(0,26))
pos('factory',choose+'a=make(); a.value=3; return selected.value;',(2,123),(1,321),3,3)
neg('unreachable',pair+'if(flag){ALIAS inner=FROM b;b=null;return inner.value;}else{return 2;}return 3;', 'CLY1501')
cases['vector']=('''int32 select(bool flag){
    Vector<int32> a=[1]; Vector<int32> b=[2]; VEC x=FROM a;
    if(flag){ x=b; }
    a=null;
    x[0]=x[0]+5;
    return x[0];
}
int32 main(){ if(select(true)!=7 || select(false)!=6){return 1;} return 0; }''',None)
guarded=pair+'''if (flag) { ALIAS inner=FROM a; a=null; inner.value=3; }
    int32 constant=1;
    if (flag) { return selected.value; }
    return a.value;'''
pos('same-guard',guarded,(3,23),(1,21))
pos('opposite-guard',guarded.replace('if (flag) { return selected.value; }\n    return a.value;', 'if (!flag) { return a.value; } return selected.value;'),(3,23),(1,21))
neg('changed-guard',guarded.replace('int32 constant=1;', 'flag=!flag;'),'CLY2103')
neg('wrong-guard',guarded.replace('if (flag) { return selected.value;', 'if (!flag) { return selected.value;'),'CLY2103')

# A branch can reuse an owner slot when its prior object has no live
# alias. A surviving whole alias can require a separate cleanup position.
recycle = pair + """if (flag) { selected=b; a=new Meter(); a.value=3; }
    else { selected=a; b=new Meter(); b.value=4; }
    return selected.value;"""
pos('recycle', recycle, (2, 123), (1, 241), 3, 3)
pos('inherited', recycle.replace('selected=a; b=new', 'b=new'), (2, 123), (1, 241), 3, 3)
pos('mirror', recycle.replace('ALIAS selected=FROM a;', 'ALIAS selected=FROM b;')
    .replace('selected=b; a=new', 'a=new'), (2, 123), (1, 241), 3, 3)
# One side drops A before reusing its slot. The other still owes the
# original at exit. Give all objects a nonzero digit to catch wrong order.
renew_one = recycle.replace('selected=a; b=new Meter(); b.value=4;', 'a=new Meter(); a.value=5; b.value=4;')
pos('inherited-retained', renew_one, (2,123), (1,541), 3,3)
pos('inherited-reverse', renew_one.replace('if (flag)', 'if (!flag)'), (1,541), (2,123), 3,3)
pos('inherited-throw', renew_one.replace('return selected.value;', 'int32 read=selected.value; raise Stop("after");'),
    (None,123), (None,541), 3,3)
pos('inherited-mirror', renew_one.replace('selected=b; a=new Meter(); a.value=3;', 'a=new Meter(); a.value=5; b.value=4;')
    .replace('else { a=new Meter(); a.value=5; b.value=4;', 'else { selected=b; a=new Meter(); a.value=3;'),
    (1,541), (2,123), 3,3)
pos('selected-retained', recycle.replace('selected=b; a=new Meter(); a.value=3;', 'selected=b; b=new Meter(); b.value=5; a.value=3;'), (2,523), (1,241), 3,3)


# A common tail is emitted once, independent of its length. The bytes
# exercise a real fallible operation. Both arms run on every invocation.
emissions = {'small-tail': 12, 'long-tail': 200}
for key, length in emissions.items():
    pos(key, choose + '    emitByte(88);\n' * length + read, (15,15), (4,24))

# The arithmetic work makes each tail substantially longer than the old
# budget, including paths that must reject a stale use at the very end.
workload = 'int32 total=0;\n' + 'total=total+1;\n' * 96 + 'if(total!=96){return 90;}\n'
pos('delayed', pair + 'if(flag){ selected=b; }' + workload + 'a=null;' + read, (15,15), (4,24))
pos('delayed-end', pair + 'if(flag){a=null;}' + workload + 'selected=null;return drops;', (1,12), (0,21))
pos('delayed-rebind', pair + 'if(flag){a=null;}' + workload + 'selected=b;return drops;', (1,12), (0,21))
pos('two-drops', pair + 'selected=null; if(flag){a=null;b=null;}' + workload + 'return drops;', (12,12), (0,21))
pos('delayed-init', choose + workload + 'a=make(); a.value=3; return selected.value;', (2,123), (1,321), 3,3)
pos('delayed-throw', choose + workload + 'selected.value=4; raise Stop("stop");', (None,14), (None,24))
pos('delayed-alias', choose + 'ALIAS saved=FROM identity(selected); selected=null;' + workload +
    'saved.value=6;return drops;', (1,16), (0,26))
pos('delayed-nested', nested.replace('END','').replace('TAIL',workload+'return drops;'), (4,4), (0,1),1,1)
pos('delayed-guard', guarded.replace('return a.value;',workload+'return a.value;'), (3,23),(1,21))
pos('selected-loop', choose + 'int32 i=0;while(i<5){ selected.value=selected.value+1; i=i+1; } return selected.value;',
    (7,17),(6,26))
pos('guard-changed-after-choice',choose+'flag=!flag; selected.value=4; return drops;', (1,14),(0,24))
pos('delayed-retained',choose+workload+'b=new Meter();b.value=3;return selected.value;', (2,132), (1,231), 3,3)
neg('delayed-dropped',choose+workload+'return a.value;', 'CLY2103')
# Clearing detaches only the name. On the other edge a direct replacement
# invalidates the old borrow. Check the read, the destructor values, and
# the cleanup order independently on the two paths.
partial=pair+'if(flag){a=null;}'
commit=partial+'a=new Meter(); a.value=3; '
pos('promoted-overwrite',partial+workload+'a=new Meter();a.value=3;return selected.value;',(1,321),(1,321),3,3)
pos('partial-fresh',commit+'ALIAS fresh=FROM a; fresh.value=4; return drops*10+a.value;', (4,421),(14,124),3,3)
pos('partial-late',partial+workload+'a=make();a.value=3;return drops*10+a.value;', (3,321),(13,123),3,3)
pos('partial-end',commit+'selected=null; return drops;', (1,132),(1,123),3,3)
pos('partial-rebind',commit+'selected=a; selected.value=4; return drops*10+a.value;', (14,142),(14,124),3,3)
pos('partial-rebind-before',partial+'selected=b; a=new Meter();a.value=3;return drops*10+selected.value;', (12,132),(12,123),3,3)
pos('partial-mirror',commit.replace('if(flag){a=null;}','if(flag){b.value=6;}else{a=null;}')+'return drops;', (1,163),(0,321),3,3)
pos('partial-double',commit+'a=new Meter();a.value=4;return drops;', (3,3421),(13,1324),4,4)
pos('partial-exit',commit+'raise Stop("after");',(None,321),(None,123),3,3)
pos('partial-guard',commit+'if(flag){return selected.value;}return a.value;', (1,321),(3,321),3,3)
pos('partial-negated',commit+'if(!flag){return a.value;}return selected.value;', (1,321),(3,321),3,3)
pos('partial-guard-retained',commit+'if(!flag){return selected.value;}return a.value;',(3,321),(1,321),3,3)
pos('partial-guard-changed',commit+'flag=!flag;if(flag){return selected.value;}return a.value;',(3,321),(1,321),3,3)
pos('partial-selected-other',pair+'if(flag){a=null;}else{selected=b;}a=new Meter();a.value=3;return selected.value;', (1,321),(2,123),3,3)
pos('partial-selected-retained',pair+'if(flag){selected=b;a=null;}a=new Meter();a.value=3;return selected.value;', (2,132),(1,321),3,3)
pos('partial-unrelated',pair+'if(flag){b=null;}b=new Meter();b.value=3;return drops*10+selected.value;', (21,231),(21,231),3,3)
pos('partial-two-aliases',pair+'ALIAS second=FROM selected; if(flag){a=null;} a=new Meter();a.value=3; selected=null; int32 before=drops; second=null; return before*10+drops;', (1,132),(11,123),3,3)
pos('kept-plus-replacement', pair + 'if(flag){ALIAS x=FROM a; a=null; a=new Meter(); a.value=7; x.value=4;}' +
    workload+'return selected.value*10+a.value;', (47,724), (11,21), 3,2)
pos('kept-plus-mirror', pair + 'if(flag){selected.value=3;}else{ALIAS x=FROM a; a=null;a=new Meter();a.value=7;x.value=4;}' +
    workload+'return selected.value*10+a.value;', (33,23), (47,724), 2,3)

# Own a dynamically allocated buffer as well. Sibling blocks can reuse
# a local index, but must not inherit a previous declaration's cleanup.
plain_cases = set(cases)
buffer_header = header.replace(
    '    int32 value;',
    """    int32 value;
    Vector<int32> data;
    constructor() { this.data.push(3); }"""
) + 'int32 fail(view<Meter> item) { raise Stop("fail"); }\n'
pos('inner-plus-outer',pair+"""if (flag) {
        ALIAS inner=FROM a;
        a=null;
        selected=b;
        inner.value=6;
        if (drops!=0) { return 3; }
    }
    return drops*10+selected.value;""",(62,62),(1,21))
pos('through-call',choose+"""selected.value=4;
    if (selected.data[0]!=3) { return 9; }
    return fail(selected);""",(None,14),(None,24))
pos('two-clears',pair+"""if (flag) {
        ALIAS local=FROM a;
        a=null;
        selected=b;
        b=null;
        local.value=6;
        selected.value=5;
    }
    return drops*10+selected.value;""",(65,65),(1,21))
pos('reinit-end',pair+"""if (flag) {
        ALIAS local=FROM b;
        b=null;
        b=new Meter(); b.value=7;
        local.value=6;
        local=null;
    }
    return drops*10+b.value;""",(67,671),(2,21),3,2)
pos('sibling-blocks',pair+"""if(flag) { ALIAS local=FROM a; a=null; local.value=6; }
    else { ALIAS local=FROM b; b=null; local.value=7; }
    return drops*10+selected.value;""",(6,26),(71,71))

# An alias copied out of a branch cannot keep a branch-local owner alive.
neg('escape-via-outer-name', pair + """if (flag) {
        Meter temp=new Meter(); ALIAS inner=FROM temp;
        selected=inner; a=null;
    }
    return selected.value;""")
neg('escape-cleared-inner', pair + """if (flag) {
        Meter temp=new Meter(); selected=temp; temp=null; a=null;
    }
    return selected.value;""")
pos('replaced-field-read', choose + """b=new Meter(); b.value=3; b.data[0]=9; return selected.data[0];""", (3,132), (3,231), 3,3)
pos('selected-field', choose + """selected.data[0]=7;
    if (flag) { return b.data[0]; }
    return selected.data[0];""", (7,12), (7,21))

# A nested vector owns real heap storage. A throw from the initializer
# must leave the prior cleanup in force until the failure exits the frame.
pos('partial-child',commit+'a.data[0]=8;return drops*10+a.data[0];',(8,321),(18,123),3,3)
neg('partial-child-stale',partial+'view<Vector<int32>> data=selected.data; a=new Meter(); return data[0];')
pos('partial-child-failure',partial+'a=broken();return 9;', (None,421),(None,421),3,3)
pos('partial-child-late-failure',commit+'return fail(a);',(None,321),(None,123),3,3)
pos('partial-early',partial+'if(flag){return selected.value;}a=make();a.value=3;return a.value;', (1,21),(3,123),2,3)
neg('partial-explicit-end',pair+'ALIAS y=FROM selected; if(flag){a=null;}a=new Meter();selected=null;if(flag){return selected.value;}return y.value;', 'CLY2103')
neg('partial-ended-guard',pair+'ALIAS y=FROM selected; if(flag){a=null;}a=new Meter();selected=null;if(flag){return selected.value;}return a.value;', 'CLY2103')
pos('partial-restore',partial+'a=selected;a.value=5;return selected.value;',(5,25),(5,25))
pos('partial-other-name',partial+'a=b;a.value=7;return drops*10+b.value;', (7,71),(17,17),2,2)
pos('partial-later-null',partial+'a=null;selected.value=6;return selected.value;',(6,26),(6,26))
pos('partial-new-null',commit+'a=null;return drops;', (3,321),(13,132),3,3)
pos('partial-new-borrow',commit+'a=b; a.value=5;return drops*10+b.value;', (35,351),(135,135),3,3)
pos('partial-repeated',commit+'ALIAS after=FROM a; a=null;after.value=5;return drops*10+after.value;', (5,521),(15,125),3,3)
pos('partial-still-alias',partial+'selected.value=5; a=new Meter();a.value=3; return drops;', (0,325),(5,523),3,3)
pos('partial-restore-again',partial+'a=selected;a.value=5; a=null; return selected.value;', (5,25),(5,25))
pos('partial-clear-later',partial+'int32 n=6;a=null;selected.value=n;return selected.value;', (6,26),(6,26))
pos('partial-alias-reuse',partial+'a=selected; a=new Meter(); a.value=3;return drops;', (1,123),(1,123),3,3)
pos('partial-restored-retained',partial+'a=selected;a=new Meter();a.value=3;return selected.value;',(1,321),(1,321),3,3)
pos('partial-renamed',partial+'a=b;selected=null;return drops;', (1,12),(1,12),2,2)
pos('partial-drop-again',partial+'int32 n=4;selected=null;a=null; a=new Meter();a.value=n;return drops;',(1,142),(1,124),3,3)
pos('partial-end-replace',commit+'selected=null; a=new Meter(); a.value=4;return drops;', (13,1342),(13,1324),4,4)
pos('partial-other-unwind',partial+'a=b; a.value=4; raise Stop("failure");', (None,41),(None,14),2,2)
pos('partial-other-ended',partial+'a=b;b=null; a.value=4;return a.value;', (4,41),(4,14),2,2)
pos('partial-stable-selected',pair+'if(flag){a=null;}else{selected=b;} a=new Meter();a.value=3;selected.value=7;return selected.value;', (7,327),(7,173),3,3)
pos('partial-retained-after-guard',commit+'if(flag){return a.value;}return selected.value;',(3,321),(1,321),3,3)
pos('partial-plain', 'Meter a=new Meter(); a.value=1;Meter b=new Meter(); b.value=2; if(flag){a=null;} int32 already=drops; a=new Meter(); a.value=3;return already*10+drops;', (11,123),(1,123),3,3)
pos('partial-selected-helper',pair+'if(flag){a=null;}else{selected=b;} a=new Meter();a.value=3; ALIAS other=FROM identity(selected);other.value=7;return selected.value;', (7,327),(7,173),3,3)
cases['partial-vector']=('''int32 exercise(bool flag) {
    Vector<int32> a=[3]; VEC before=FROM a;
    if(flag){a=null;}
    a=[5]; VEC after=FROM a;
    after[0]=9;
    if(flag){return before[0];}
    return a[0];
}
int32 main(){if(exercise(true)!=3 || exercise(false)!=9){return 1;}return 0;}''',None)
cases['partial-vector-stale']=(cases['partial-vector'][0].replace('if(flag){return before','if(!flag){return before'),'CLY2101')
cases['partial-vector-fresh']=(cases['partial-vector'][0].replace('if(flag){return before[0];}','').replace('!=3','!=9'),None)
pos('dead-restored',partial+'a=selected;a.value=7;return a.value;',(7,27),(7,27))
pos('dead-control',pair.split('ALIAS')[0]+'a.value=7;return a.value;',(7,27),(7,27))
pos('dead-unused',pair+'selected=b; selected=a; a.value=7;return a.value;',(7,27),(7,27))
renew=pair+'if(flag){a=null; a=new Meter(); a.value=4;} '
pos('partial-renew',renew+'a=new Meter();a.value=3;return drops;', (4,4321),(1,123),4,3)
pos('partial-renew-guard',renew+'a=new Meter();a.value=3;if(flag){return selected.value;}return a.value;', (1,4321),(3,321),4,3)
pos('partial-renew-throw',renew+'a=broken();return 9;', (None,4421),(None,421),4,3)
pos('partial-renew-unwind',renew+'a=new Meter();a.value=3;raise Stop("fail");',(None,4321),(None,123),4,3)
pos('partial-renew-retained',renew+'a=new Meter();a.value=3;return selected.value;',(1,4321),(1,321),4,3)
pos('partial-renew-borrow',renew+'ALIAS y=FROM a; a=new Meter();a.value=3;return y.value;',(4,3421),(1,321),4,3)
pos('partial-renew-reverse',renew.replace('if(flag)','if(!flag)')+'a=make();a.value=3;return drops;', (1,123),(4,4321),3,4)
pos('partial-guard-rebound',commit+'selected=a; selected=null;return drops;', (1,132),(1,123),3,3)
pos('partial-new-restored',partial+'a=selected;a=null; a=new Meter(); a.value=3;return selected.value;', (1,321),(1,321),3,3)
pos('partial-constructor',renew.replace('Meter()', 'Meter(0)')+'a=new Meter(-1);return 9;', (None,421),(None,21),3,2)
pos('partial-selected-restore',pair+'if(flag){a=null;}else{selected=b;} a=selected; a.value=7;return selected.value;', (7,27),(7,17),2,2)
pos('partial-selected-end',pair+'if(flag){a=null;}else{selected=b;} a=selected;selected=null; a.value=7;return a.value;', (7,27),(7,17),2,2)

# The branchless equivalents must recover the same owner too.
restore=pair+'a=null;a=selected;'
pos('dead-straight',restore+'a.value=7;return selected.value;', (7,27),(7,27))
pos('partial-flat-reuse',restore+'a=new Meter();a.value=3;return drops;', (1,123),(1,123),3,3)
pos('partial-flat-retained',restore+'a=new Meter();a.value=3;return selected.value;',(1,321),(1,321),3,3)
pos('partial-flat-reacquire',restore+'selected=null; a.value=5; return a.value;', (5,25),(5,25))
pos('partial-second-restore',commit+'ALIAS later=FROM a;a=null;a=later;a.value=5;return later.value;', (5,521),(5,125),3,3)


# Cross two independent conditions. Each program runs all four inputs.
# Meter owns a real vector. Each digit of drops records a specific
# destructor in execution order, and frees also catches extra zeroes.
start = """Meter a=new Meter(); a.value=1;
    Meter b=new Meter(); b.value=2;
    ALIAS x=FROM a; ALIAS y=FROM b;
"""


def joined(name, body, expected):
    key = 'join-' + name
    assert key not in cases
    lines = ['Meter broken(){Meter m=new Meter(); m.value=8;raise Stop("fail");}',
             'int32 exercise(bool p,bool q){', start + body, '}', 'int32 main(){']
    error = expected if isinstance(expected, str) else None
    if not error:
        assert len(expected) == 4
        for idx, (value, order) in enumerate(expected):
            args = ('true' if idx & 2 else 'false') + ',' + ('true' if idx & 1 else 'false')
            call = f'exercise({args})'
            lines.append('    drops=0; frees=0;')
            if value is None:
                lines.append(f'    try {{return {call}+99;}} catch(Stop e){{}}')
            else:
                lines.append(f'    if({call}!={value}){{return {10+idx};}}')
            lines.append(f'    if(drops!={order} || frees!={len(str(order))}){{return {20+idx};}}')
    lines.extend(['    return 0;', '}'])
    cases[key] = ('\n'.join(lines), error)


# A and B detach the old name and initialize its replacement. x and y
# still refer to the originals. Each expected result lists the paths
# (false,false), (false,true), (true,false), (true,true) in that order.
A='a=null;a=new Meter();a.value=3;'
B='b=null;b=new Meter();b.value=4;'
read='return a.value*10+b.value;'
def arm(yes,no='',pred='p'):
    return 'if('+pred+'){'+yes+'}'+('else{'+no+'}' if no else '')+'\n'
def nest(yes,no='',other=''):
    return arm(arm(yes,no,'q'),other)
# Expected (return value, destructor trace) for each construction order.
old=(12,21);aa=(32,321);bb=(14,421);ab=(34,4321);ba=(34,3421)
joined('two',arm(A+B)+read,[old,old,ab,ab])
joined('two-reverse',arm(B+A)+read,[old,old,ba,ba])
joined('split',arm(A,B)+read,[bb,bb,aa,aa])
joined('both',arm(A,A.replace('3','4'))+read,[(42,421)]*2+[aa]*2)
joined('opposite',arm(A+B,B+A)+read,[ba,ba,ab,ab])
joined('inner',nest(A)+read,[old,old,old,aa])
joined('nested-two',nest(A,B)+read,[old,old,bb,aa])
joined('nested-three',nest(A,B,A+B)+read,[ab,ab,bb,aa])
joined('inner-extra-alias',nest('ALIAS z=FROM a;a=null;z.value=7;')+'return x.value;',[(1,21)]*3+[(7,27)])
joined('inner-replace',nest('a=null;')+'a=new Meter();a.value=3;return drops;',[(1,123)]*3+[(0,321)])
joined('nested-empty',nest('a=null;')+'return a.value;','CLY2103')
joined('inner-other',nest(A,'return x.value;','return y.value;')+read,[(2,21),(2,21),(1,21),aa])
joined('inside',arm('ALIAS k=FROM a;'+arm(A,'','q')+'k.value=7;')+read,[old,old,(72,27),(32,327)])
joined('sequential',arm(A)+arm(B,'','q')+read,[old,bb,aa,ab])
joined('prefix',arm(A+arm(B,'','q'))+read,[old,old,aa,ab])
joined('later-throw',nest(A+B,B,A)+'raise Stop("late");',[(None,321),(None,321),(None,421),(None,4321)])
joined('inside-throw',nest(A+'b=null;b=broken();',B)+read,[old,old,bb,(None,8321)])
joined('left-returns',arm('return 1;',arm(A,B,'q'))+read,[bb,aa,(1,21),(1,21)])
joined('right-returns',arm(arm(A,B,'q'),'return 1;')+read,[(1,21),(1,21),bb,aa])
joined('inner-again',nest(A)+'a=new Meter();a.value=5;return a.value;',[(5,125)]*3+[(5,3521)])
joined('reversed-nest',nest(B+A)+read,[old]*3+[ba])
joined('inner-write',nest(A)+'a.value=7;return x.value;',[(7,27)]*3+[(1,721)])
joined('nested-survivor',nest('a=null;')+'return x.value;',[(1,21)]*4)
joined('retained-after',nest('a=null;')+'a=new Meter();a.value=5;return x.value;',[(1,521)]*4)
joined('second-cleared',arm(A)+arm('x=null;','','q')+'return x.value;','CLY2103')
joined('last-after',arm(A)+arm('x=null;','','q')+'return drops;',[(0,21),(0,21),(0,321),(1,132)])
joined('both-end',arm(A)+arm('x=null;','x=null;','q')+'return drops;',[(0,21)]*2+[(1,132)]*2)
joined('one-clear',nest('a=null;')+'x=null;return drops;',[(0,21)]*3+[(1,12)])
joined('one-clear-both',nest('a=null;','a=null;')+'x=null;return drops;',[(0,21)]*2+[(1,12)]*2)
joined('nested-ending',arm(arm(A,'','q')+'x=null;')+read,[old,old,old,(32,132)])
joined('both-replaced',arm(A+B,A+B)+read,[ab]*4)
joined('mix-order',arm(A,B+A)+read,[ba,ba,aa,aa])
joined('multi-write',nest(A,B,A+B)+'a.value=7;b.value=8;return x.value*10+y.value;',[(12,8721)]*2+[(72,827),(18,781)])
joined('throw-on-first',nest('a=null;a=broken();',A,B)+read,[bb,bb,aa,(None,821)])
joined('last-alias',nest(A)+'x=null;return drops;',[(0,21)]*3+[(1,132)])
joined('nested-unwind',arm(arm(A,'','q')+'raise Stop("late");')+read,[old,old,(None,21),(None,321)])
joined('multi-restore',nest('a=null;b=null;')+'a=x;b=y;return a.value*10+b.value;',[old]*4)
joined('multi-end',nest('a=null;b=null;')+'x=null;y=null;return drops;',[(0,21)]*3+[(12,12)])
joined('new-view-retained',nest(A)+'ALIAS z=FROM a;a=new Meter();a.value=5;return z.value;',[(1,521)]*3+[(3,5321)])
joined('counterpart',arm(arm(A,'','q'),arm('',B,'q'))+read,[bb,old,old,aa])
joined('deep',arm('int32 z=1;'+arm(arm(A,B,'z==1'),'','q'))+read,[old]*3+[aa])
joined('reorder-throw',arm(A+B,B+A)+'raise Stop("after");',[(None,3421)]*2+[(None,4321)]*2)
joined('reorder-nested',nest(A+B,B+A)+read,[old,old,ba,ab])
joined('modified',nest(A,B,A+B)+'x.value=6;y.value=5;return a.value*10+b.value;',[(34,4356)]*2+[(64,456),(35,356)])
joined('branch-selected',arm(arm('x=b;','a=null;','q')+'x.value=7;')+'return x.value*10+y.value;',[ (12,21),(12,21),(72,27),(77,71)])
joined('branch-selected-both',arm(arm('x=b;','a=null;','q')+'x.value=7;')+'a=null;b=null;return x.value*10+y.value;',[ (12,21),(12,21),(72,27),(77,17)])
joined('inner-same',nest('a=null;')+'a=x;a.value=7;return x.value;',[(7,27)]*4)
joined('local-both',arm(arm('a=null;','b=null;','q')+'x=null;y=null;')+'return drops;',[(0,21)]*2+[(2,21),(1,12)])
joined('nested-late',nest(A)+'a=broken();return 9;',[(None,821)]*3+[(None,8321)])
joined('shadow','if(p){Meter c=new Meter(); c.value=6; ALIAS z=FROM c;if(q){c=null;c=new Meter();c.value=7;} z.value=8;}return drops;',[(0,21)]*2+[(8,821),(78,7821)])
joined('reorder-again',arm(A+B,B+A)+'a=null;return 1;',[(1,3421)]*4)
joined('reorder-later',arm(A+B,B+A)+'int32 before=drops;a=null;return before;',[(0,3421)]*4)
joined('ending-then-overwrite',arm(A)+arm('x=null;','','q')+'a=new Meter();a.value=5;return drops;',[(1,125),(1,125),(3,3521),(13,1352)])
joined('ending-restored',arm('a=null;')+arm('x=null;','','q')+'a=new Meter();a.value=5;return drops;',[(1,125),(1,125),(0,521),(1,152)])
joined('deep-selected',arm(arm(arm('x=b;','a=null;','q'),'','p'))+'return x.value;',[(1,21)]*3+[(2,21)])
joined('renew-null',nest(A)+'int32 before=drops;a=null;return drops;',[(0,21)]*3+[(3,321)])
joined('nested-old',nest(A)+'ALIAS z=FROM a;x=null;return z.value;',[(1,21)]*3+[(3,132)])
joined('renew-alias',nest(A)+'ALIAS z=FROM a;a=null;return z.value;',[(1,21)]*3+[(3,321)])
joined('renew-alias-end',nest(A)+'ALIAS z=FROM a;a=null;z=null;return x.value*10+drops;',[(10,21)]*3+[(13,321)])

# Alias-only edits still need an incoming state, even when neither owner changes.
joined('just-clear',nest('x=null;')+'return a.value;',[(1,21)]*4)
joined('just-rebind',nest('x=b;')+'return x.value;',[(1,21)]*3+[(2,21)])
joined('rebind-both',nest('x=b;','y=a;')+'return x.value*10+y.value;',[(12,21)]*2+[(11,21),(22,21)])
joined('cleared-restore',nest('x=null;')+'x=b;return x.value;',[(2,21)]*4)
joined('rebind-stale',nest('x=b;')+'b=new Meter();return x.value;','CLY2101')
joined('rebind-other',nest('x=b;')+'ALIAS k=FROM a;b=new Meter();b.value=8;return k.value;',[(1,281)]*4)
joined('nested-copies',nest('ALIAS z=FROM b;x=z;')+'return x.value;',[(1,21)]*3+[(2,21)])
joined('inner-throw-borrow',nest('x=b;raise Stop("test");','y=a;')+'return y.value;',[(2,21)]*2+[(1,21),(None,21)])
joined('late-failure-both',arm(A+B,B+A)+'Meter temp=broken();return 9;',[(None,83421)]*2+[(None,84321)]*2)
joined('late-failure-mixed',nest(A,B,A+B)+'Meter temp=broken();return 9;',[(None,84321)]*2+[(None,8421),(None,8321)])
joined('inner-live-alias',arm('ALIAS inner=FROM a;'+arm('a=null;','x=b;','q')+'inner.value=7;')+'return x.value;',[(1,21)]*2+[(2,27),(7,27)])
joined('nested-cleared-alias',nest('x=null;')+'return x.value;', 'CLY2103')
joined('second-cleared-name',nest('x=null;')+'ALIAS z=FROM x;return z.value;', 'CLY2103')
joined('nested-retained-replace',nest(A)+'a=new Meter();a.value=5;return x.value;',[(1,521)]*3+[(1,3521)])
joined('scope-leak',nest('ALIAS temp=FROM a;a=null;')+'return temp.value;', 'CLY1102')
joined('two-branches-exception',arm(arm(A+'raise Stop("first");',B,'q'),B+A)+read,[ba,ba,bb,(None,321)])
joined('branch-entry-alias',arm(arm('x=b;','a=null;','q')+'return x.value;','return y.value;'),[(2,21)]*2+[(1,21),(2,21)])
joined('other-fresh',nest(A)+'ALIAS z=FROM b;a=new Meter();a.value=5;return z.value;',[(2,125)]*3+[(2,3521)])
joined('local-cannot-escape',nest('Meter t=new Meter();t.value=7;x=t;')+'return x.value;', 'CLY2101')
cases['join-local-outlive']=('view<Meter> outside(bool p,bool q) {'+start+nest('a=null;')+'return x;} int32 main(){return 0;}','outlives')
cases['join-local-return']=('view<Meter> outside(bool p,bool q) {'+start+nest(A)+'ALIAS z=FROM a;return z;} int32 main(){return 0;}','outlives')


# A direct constructor can keep a used whole alias alive. Without a
# surviving alias, replacement still drops the original at commit.
fresh_a='a=new Meter();a.value=3;'
fresh_b='b=new Meter();b.value=4;'
joined('direct-new',nest(fresh_a)+read,[old]*3+[(32,123)])
joined('direct-retained',nest(fresh_a)+'return x.value;',[(1,21)]*3+[(1,321)])
joined('direct-other',nest(fresh_a)+'return y.value;',[(2,21)]*3+[(2,123)])
joined('direct-recover',nest(fresh_a+'x=a;')+'return x.value;',[(1,21)]*3+[(3,123)])
joined('direct-write',nest(fresh_a)+'a.value=7;return a.value;',[(7,27)]*3+[(7,127)])
joined('direct-success',nest(fresh_a+fresh_b,fresh_b+fresh_a)+read,[old]*2+[(34,2143),(34,1243)])
joined('direct-select',nest(fresh_a,fresh_b)+read,[old,old,(14,241),(32,123)])
joined('direct-late-fail',nest(fresh_a+'b=broken();')+read,[old]*3+[(None,1823)])
joined('direct-factory',nest(fresh_a.replace('new Meter()', 'make()'))+read,[old]*3+[(32,123)])
joined('direct-throw',nest(fresh_a+'raise Stop("abort");')+read,[old]*3+[(None,123)])
joined('direct-mixed',nest(fresh_a+B)+read,[old]*3+[(34,1423)])
joined('direct-rebound',nest(fresh_a)+'ALIAS z=FROM a;a=new Meter();a.value=5;return z.value;',[(1,521)]*3+[(3,1523)])


# Exercise different layouts and both orders. The failure case must see
# the cleanups before the commit, even in the reversed order.
joined('reordered-replace',nest(A+B,B+A)+'a=new Meter();a.value=5;'+read,[(52,125)]*2+[(54,35421)]*2)
joined('reordered-fail',nest(A+B,B+A)+'a=broken();return 0;',[(None,821)]*2+[(None,83421),(None,84321)])
joined('reordered-unwind',nest(A+B,B+A)+'a=new Meter();a.value=5;raise Stop("after");',[(None,125)]*2+[(None,35421)]*2)
joined('opposed',arm(arm(A+B,B+A,'q'),arm(B+A,A+B,'q'))+read,[ab,ba,ba,ab])
# Both aliases survive the first two direct assignments. Keep reading
# them through a further replacement, including the skipped outer arm.
before_exit = 'if(x.value!=1 || y.value!=2){return 98;}'
both = nest(fresh_a+fresh_b, fresh_b+fresh_a)
joined('renew-twice', both+before_exit+'a=new Meter();a.value=5;'+before_exit+read,
       [(52,521)]*2+[(54,35421)]*2)
joined('renew-twice-peer',both+before_exit+'b=new Meter();b.value=5;'+before_exit+read,
       [(15,521)]*2+[(35,45321)]*2)
joined('renew-twice-unwind',both+'a=new Meter();a.value=5;'+before_exit+'raise Stop("after");',
       [(None,521)]*2+[(None,35421)]*2)
for suffix in ('reorder-nested','reordered-replace','reordered-fail','reordered-unwind','opposed',
               'renew-twice', 'renew-twice-peer', 'renew-twice-unwind'):
    peer = '''struct Pass {
    int64 padding;
    int32 value;
    Vector<int32> data;
    constructor() { this.data.push(9); }
    void on_free() { drops=drops*10+this.value; frees=frees+1; }
}
'''
    text = cases['join-'+suffix][0].replace('Meter b=new Meter()', 'Pass b=new Pass()')
    text = text.replace('b=new Meter()', 'b=new Pass()').replace('ALIAS y=FROM b;', 'PEER y=FROM b;')
    cases['mixed-'+suffix] = (peer + text, None)

# Changing which arm is nested must not change cleanup eligibility.
joined('mirror-order',arm(A+B,arm(A,B,'q'))+read,[bb,aa,ab,ab])
joined('mirror-order-b',arm(B+A,arm(A,B,'q'))+read,[bb,aa,ba,ba])
joined('mirror-order-c',arm(A+B,arm(B+A,A,'q'))+read,[aa,ba,ab,ab])
joined('mirror-order-d',arm(B+A,arm(A+B,B,'q'))+read,[bb,ab,ba,ba])
joined('mirrored',arm(arm(A+B,B+A,'q'),arm(A,B,'q'))+read,[bb,aa,ba,ab])
joined('mirrored-other',arm(arm(A,B,'q'),arm(A+B,B+A,'q'))+read,[ba,ab,bb,aa])

# Each of the four leaves can leave both bindings alone, renew one,
# or renew both in either order. Predict the return value and cleanup
# trace directly from the actions, independently of the compiled code.
# Batch 25 functions per binary to keep setup and linking costs low.
def order_matrix():
    from itertools import product

    def body(actions):
        return ''.join(A if c == 'a' else B for c in actions)

    def expected(actions):
        value = 10 * (3 if 'a' in actions else 1) + (4 if 'b' in actions else 2)
        drops = ''.join('3' if c == 'a' else '4' for c in reversed(actions)) + '21'
        return value, int(drops)

    orders = list(product(('', 'a', 'b', 'ab', 'ba'), repeat=4))
    for base in range(0, len(orders), 25):
        program = []
        calls = []
        for offset, (ff, ft, tf, tt) in enumerate(orders[base:base + 25]):
            name = f'cross{base + offset}'
            source = arm(arm(body(tt), body(tf), 'q'), arm(body(ft), body(ff), 'q')) + read
            joined(name, source, [expected(seq) for seq in (ff, ft, tf, tt)])
            src, _ = cases.pop('join-' + name)
            _, code = src.split('\n', 1)  # No failing factory is called here.
            program.append(code.replace('exercise', f'exercise{offset}').replace('main()', name + '()'))
            calls.append(f'if ({name}()!=0) {{return {offset+1};}}')
        program.append('int32 main(){' + '\n'.join(calls) + 'return 0;}')
        cases[f'orders-{base}'] = ('\n'.join(program), None)


order_matrix()

# The next probes keep no whole-object alias outside the branch.
start=start.split('ALIAS')[0]
joined('local-only',nest('ALIAS k=FROM a;a=null;k.value=7;')+'return drops;',[(0,21)]*3+[(7,72)])
joined('outer-only',arm('ALIAS k=FROM a;'+arm('a=null;','','q')+'k.value=7;')+'return drops;',[(0,21)]*2+[(0,27),(7,72)])
joined('outer-only-live',arm('ALIAS k=FROM a;'+arm(A,'','q')+'k.value=7;')+read,[old,old,(72,27),(32,732)])
joined('unaliased',nest(A)+read,[old]*3+[(32,123)])
joined('unaliased-nested',nest('a=null;')+'return a.value;','CLY2103')

styles = [('implicit', 'Meter', ''), ('short', 'Meter', 'view'), ('full', 'view<Meter>', '')]


def check(key, style, typename, op, source, error, copy_mode=False):
    name = ('copy-' if copy_mode else '') + key + '-' + style
    src = work / (name + '.clyth')
    prelude = header if key in plain_cases else buffer_header
    if key in ('partial-child-failure', 'partial-renew-throw'):
        prelude += "Meter broken(){Meter m=new Meter();m.value=4;raise Stop(\"before\");}\n"
    if key == 'partial-constructor':
        # Construction fails after obtaining the vector buffer. Only fully
        # constructed records contribute to the destructor trace.
        prelude = prelude.replace('constructor() { this.data.push(3); }',
            'constructor(int32 n) { this.data.push(n); if (n<0) { raise Stop("failed init"); } this.value=n; }'
        ).replace('new Meter()', 'new Meter(0)')
    if copy_mode:
        prelude = prelude.replace('share-by-default', 'copy-by-default')
    program = source.replace('PEER', typename.replace('Meter', 'Pass')).replace('ALIAS', typename).replace('VEC', typename.replace('Meter', 'Vector<int32>'))
    src.write_text(prelude + program.replace('FROM ', op + ' ') + '\n')
    app = work / name
    result = subprocess.run([compiler, 'build', src, '-o', app, '--emit-llvm', src.with_suffix('.ll')],
                            capture_output=True, text=True)
    src.with_suffix('.log').write_text(result.stdout + result.stderr)
    if error:
        assert result.returncode and error in result.stderr, (name, error, result.stderr)
        return None
    assert not result.returncode, (name, result.stderr)
    output = subprocess.check_output([app], timeout=10)
    if key in emissions:
        assert output == b'X' * (2 * emissions[key]), name
        llvm = src.with_suffix('.ll').read_text()
        assert llvm.count('call i32 @clyth_emitByte(') == emissions[key], name
    text = subprocess.check_output(['objcopy', '--only-section=.text', '-O', 'binary', app, '/dev/stdout'])
    assert text, name
    return hashlib.sha256(text).hexdigest()



# In copy mode the proof must come from the guard alone. In share mode
# the saved whole object can additionally survive a changed predicate.
ticket = """int32 surcharge(int32 value) { return value + 2; }
int32 price(bool expired, bool enabled) {
    Meter ticket = new Meter();
    ticket.value = 18;
    ALIAS previous = FROM ticket;
    if (expired && enabled) { ticket = new Meter(); EARLY }
    int32 fee = surcharge(3);
    CHANGE
    if (!(enabled && expired)) { READ }
    return fee;
}
int32 main() {
    if (price(true,true)!=CHARGE || price(false,true)!=23 ||
        price(true,false)!=23 || price(false,false)!=23) { return 1; }
    return 0;
}
"""
for key, early, change, expression in (
        ('computed', '', '', 'return previous.value + fee;'),
        ('via-temp', '', '', 'int32 n=previous.value; return n + fee;'),
        ('computed-exit', 'return surcharge(3);', '', 'return previous.value + fee;'),
        ('changed-test', '', 'expired=false;', 'return previous.value + fee;')):
    program = ticket.replace('EARLY',early).replace('CHANGE',change).replace('READ',expression)
    program = program.replace('CHARGE','23' if change else '5')
    cases[key] = (program, None)

verified = {}
# Each spelling writes distinct files. Wait for all three before
# advancing to the next case and comparing their machine instructions.
with ThreadPoolExecutor(max_workers=len(styles)) as pool:
    for key, (source, error) in cases.items():
        runs = [pool.submit(check, key, *style, source, error) for style in styles]
        hashes = {run.result() for run in runs}
        assert len(hashes) == 1, (key, hashes)
        if not error:
            verified[key] = hashes.pop()
        print(key, error or verified[key], flush=True)
print(f'{3*len(verified)} native runs, {3*(len(cases)-len(verified))} expected errors, '
      f'{len(verified)} matching machine-code triples.')

# The new null rule is specific to share mode. Selecting a live owner
# and replacing the other one works identically in both modes.
for key in ('computed', 'via-temp', 'computed-exit', 'changed-test', 'choose', 'both-cleared', 'recycle', 'inherited', 'mirror', 'inherited-retained', 'selected-retained', 'replace-selected', 'replaced-one-arm'):
    source, error = cases[key]
    if key in ('choose', 'both-cleared', 'inherited-retained', 'changed-test', 'selected-retained', 'replace-selected', 'replaced-one-arm'):
        error = 'CLY2101'
    for style in styles[1:]:
        result = check(key, *style, source, error, copy_mode=True)
        if not error and key not in ('computed', 'via-temp', 'computed-exit'):
            assert result == verified[key], (key, style)
    print('copy', key, error or 'matched', flush=True)

# The public name was restored to its original instance, or the unused
# binding was rebound without observing it. No extra native work is due.
for key in ('dead-restored', 'dead-unused', 'dead-straight'):
    assert verified[key] == verified['dead-control'], key
print('Dead-aliasing matches the direct owner in all three spellings.')
