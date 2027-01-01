# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Prepare CDB source maps. The compiler and IR comparison validate every probe."""
import re
import subprocess

IDENT = r'[a-zA-Z_][a-zA-Z_0-9]*'
SCALAR = r'(int32|int16|int8|uint8|uint16|int64|uint32|uint64|float32|float64|bool|string)'
PARAM = re.compile(r'\b'+SCALAR+r'\s+('+IDENT+r')\s*$')
LOCAL = re.compile(r'^'+SCALAR+r'\s+('+IDENT+r')\s*=')


def sources(project):
    """Global statement coordinates are internal. The UI uses per-file lines."""
    if not project.is_dir():
        if project.suffix != '.clyth':
            raise ValueError('select a .clyth file or a sources.txt project')
        return project.read_bytes(), []
    rows = []
    parts = []
    seen = set()
    total = 0
    for entry in (project/'sources.txt').read_text().splitlines():
        if not entry.strip() or entry.lstrip().startswith('#'):
            continue
        file = (project/entry.strip()).resolve(strict=True)
        if not file.is_relative_to(project) or not re.fullmatch(r'[\w.-]{1,240}\.clyth',file.name,re.ASCII):
            raise ValueError('expected a project-local .clyth file with a simple name')
        if file.name in seen:
            raise ValueError('CDB needs distinct source basenames')
        seen.add(file.name)
        data = file.read_bytes()
        count = len(data.splitlines())
        if not count:
            continue
        rows.append((file.name,count))
        parts.append(data if data.endswith(b'\n') else data+b'\n')
        total += count
    if not rows or total > 100000:
        raise ValueError('expected 1 to 100000 project lines')
    return b''.join(parts),rows


# Canonicalize type spellings only in the debug description. The probe
# compiler still reads the original unit and chooses each storage location.
TYPE = IDENT + r'(?:<[\w,<>]+>)?'


def split_types(text):
    parts, first, depth = [], 0, 0
    for i, c in enumerate(text):
        if c == '<':
            depth += 1
        elif c == '>':
            depth -= 1
        elif c == ',' and depth == 0:
            parts.append(text[first:i].strip())
            first = i+1
    parts.append(text[first:].strip())
    return parts


def ir_type(kind):
    """Match printSpecialization in selfhost/specialize.clyth."""
    if '<' not in kind:
        return kind
    name, tail = kind.split('<',1)
    args = split_types(tail[:-1])
    if any(not arg for arg in args):
        return ''
    # A user specialization is a tagged token. Built-in type constructors
    # retain their angle brackets and commas as separate punctuation keys.
    # For example Crate<Vector<int32>> includes .1_.60. and .1_.62.
    def key(arg):
        base, sep, nested = arg.partition('<')
        symbol=str(len(base))+'_'+base
        if not sep:
            return symbol
        if base not in ('Vector','view'):
            return str(len(base))+'_'+ir_type(arg)
        children=split_types(nested[:-1])
        return symbol+'.1_.60..'+'.1_.44..'.join(map(key,children))+'.1_.62.'
    return name+'.G.'+'.1_.44..'.join(map(key,args))+'.E'



def type_uses(text):
    # A stack also finds nested instantiations such as Vector<Pair<K,V>>.
    stack = []
    for part in re.finditer(IDENT+r'\s*<|[>;{}]',text):
        if part[0].endswith('<'):
            stack.append(part.start())
        elif part[0] == '>' and stack:
            start = stack.pop()
            if len(stack)<64 and part.end()-start <= 2048:
                yield re.sub(r'\s+', '', text[start:part.end()])
        else:
            stack.clear()


def record_layouts(source, complete=False):
    """Only simple named fields. Never inject a property or method call."""
    layout, templates = {}, {}
    text = re.sub(r'"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27|//[^\n]*', ' ', source.decode())
    for match in re.finditer(r'\bstruct\s+('+IDENT+r')\s*(?:<([\w,\s]+)>)?\s*(?::\s*Protocols\s*\([^{}]*\)\s*)?\{', text):
        depth=1
        begin=match.end()
        entries={}
        for token in re.finditer(r'[{};]',text[begin:]):
            at=match.end()+token.start()
            if token[0]=='{':
                depth+=1
            elif token[0]=='}':
                depth-=1
                if depth==0:break
                if depth==1:begin=at+1
            elif depth==1:
                spelling=text[begin:at].strip()
                if complete:
                    spelling=re.sub(r'^(private|public)\s+', '', spelling)
                    spelling=re.sub(r'\s*([<,])\s*',r'\1',spelling).replace(' >','>')
                field=re.fullmatch(r'('+IDENT+(r'(?:<[\w,<>]+>)?' if complete else '')+r')\s+('+IDENT+r')',spelling)
                if complete and not field:
                    entries['?']='unsupported'
                if field:entries[field[2]]=field[1]
                begin=at+1
        if match[2]:
            templates[match[1]]=(split_types(match[2]),entries)
        elif entries:
            layout[match[1]]=entries
    # Only generate concrete records reachable from written type names.
    # A recursively expanding template must never create an unbounded queue.
    work = [(k,0) for k in sorted(set(type_uses(text))) if k.split('<')[0] in templates]
    seen = set()
    while work and len(seen)<8192:
        kind, level = work.pop()
        base, _, tail = kind.partition('<')
        if kind in seen or base not in templates or level>=32 or len(kind)>2048:
            continue
        seen.add(kind)
        params, fields = templates[base]
        args = split_types(tail[:-1])
        if len(args)!=len(params) or not all(re.fullmatch(TYPE,t) for t in args):
            continue
        subs = dict(zip(params,args))
        if any(k==v for k,v in subs.items()):
            continue
        actual = {k:re.sub(IDENT,lambda m:subs.get(m[0],m[0]),v) for k,v in fields.items()}
        if any(len(t)>2048 or t.count('<')>64 for t in actual.values()):
            continue
        layout[kind]=actual
        for t in actual.values():
            work.extend((child,level+1) for child in type_uses(t))
    return layout


def bindings(source, selected, manual=False, inspection=None, mode=None):
    """Discover candidates only. Kite and the normalized IR comparison decide."""
    # Exclude multiline comments before discovering typed declarations.
    source = re.sub(rb'/\*.*?\*/',lambda m:b' '+b'\n'*m[0].count(b'\n'),source,flags=re.S)
    layout = record_layouts(source)
    full = record_layouts(source, True)
    complete={k:v for k,v in full.items() if '?' not in v}
    for k in complete:layout.setdefault(k,{})
    # Only the compiler receipt can distinguish an implicit loan from an
    # independent copy in a project with an inherited default.
    def loan(text):
        return mode!='copy-by-default' or text.startswith('view<') or bool(re.search(r'=\s*view\s+',text))
    pending = set()
    record = False
    depth = 0
    live, owners, vectors = {}, {}, {}
    # An ordinary record constructs its owned child records before the
    # binding becomes visible. Follow only named fields, never getters,
    # raw pointers, private fields or recursive edges. Each selected path
    # is checked again against Kite and the complete uninstrumented IR.
    def expand(name, kind, level, ancestors=()):
        if kind in ancestors or (not manual and len(live)>512):
            return
        for field, child in layout.get(kind,{}).items():
            path=name+'.'+field
            if re.fullmatch(SCALAR,child):
                live[path]=(level,child)
            elif child in layout:
                expand(path,child,level,ancestors+(kind,))
    def bind(name,kind,level,origin=None):
        owners[name]=(level,kind,origin or frozenset([name]))
        expand(name,kind,level)
    def rebound(old,src):
        # Conditional reassignment can select either slot. Discard observation
        # if either possible owner subsequently expires. A rebind at the
        # declaration level overwrites the previous selection unconditionally.
        if src and (old[2]!=frozenset([target]) or loan(text)):
            return src[2] | old[2] if depth>old[0] else src[2]
        return frozenset([target])
    result = {}
    for n, row in enumerate(source.decode().splitlines(), 1):
        text = re.sub(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""", '_', row).split('//', 1)[0].strip()
        # Normalize generic commas and brackets for declaration matching.
        text=re.sub(r'\s*([<,])\s*',r'\1',text)
        text=re.sub(r'\s+>', '>', text)
        if depth == 0:
            record_name=re.match(r'struct\s+(\w+)\s*\{',text)
            record = bool(re.match(r'struct\s+\w+',text))
        opening = depth == 0 or (depth == 1 and record)
        if opening:
            live, owners, vectors = {}, {}, {}
            pending = set()
            match = re.match(r'^[^{};]*?\(([^()]*)\)[^{}]*\{\s*$', text)
            if match:
                if record and depth==1 and record_name and record_name[1] in complete and not re.match(r'(constructor|destructor|static)\b',text):
                    owners['this']=(depth+1,record_name[1],frozenset(['this']))
                for arg in split_types(match[1]):
                    item = PARAM.search(arg)
                    if item:
                        live[item[2]] = (depth+1, item[1])
                    param=re.fullmatch(r'(?:view\s*<\s*('+TYPE+r')\s*>|('+TYPE+r'))\s+('+IDENT+r')',arg.strip())
                    if param and (param[1] or param[2]) in layout:
                        bind(param[3],param[1] or param[2],depth+1)
        if opening:
            if n in selected:
                result[n]={}
                if inspection is not None:inspection[n]={}
            depth+=text.count('{')-text.count('}')
            continue
        if n in selected:
            if inspection is not None:
                roots={} if pending else {k:v[1] for k,v in owners.items() if v[1] in complete}
                if not pending:
                    roots.update({k:(v[3] if len(v)>3 else 'Vector')+'<'+v[1]+'>' for k,v in vectors.items()})
                roots.update({k:'string' for k,(_,kind) in live.items() if '.' not in k and kind=='string'})
                inspection[n]=roots
            row_types = {key: kind for key, (_, kind) in live.items()}
            if pending:
                row_types = {k:v for k,v in row_types.items() if '.' not in k}
            # Text uses a length and eight packed words. Never expose the
            # runtime pointer to the debugger. Leave spill space for each.
            used=sum(9 if k=='string' else 1 for k in row_types.values())
            if not manual and used>512:
                # The compact replay row is a preview. The live tree stays complete.
                used=0
                for key,kind in list(row_types.items()):
                    width=9 if kind=='string' else 1
                    if used+width<=512:used+=width
                    else:del row_types[key]
            # Existing locals take priority. Record lengths first, then use
            # spare event slots for elements across vectors in round-robin order.
            for name in (() if pending else vectors):
                if manual or used<512:
                    used+=1
                    row_types[name+'.size']='length32'
            for index in range(1 if manual else 64):
                for name in (() if pending else vectors):
                    if (manual or used<512) and row_types.get(name+'.size')=='length32':
                        used+=1
                        kind=vectors[name][1]
                        if kind in complete or kind in ('string','bool'):
                            used-=1
                            continue
                        row_types[f'{name}[{index}]']='preview32' if kind=='int32' else 'element_'+kind
            result[n] = row_types
        # Seeing an address leave a known local, including a transfer,
        # ends automatic expansion. Never cache a pointer across stops.
        # While a worker may hold a loan, observe direct scalar locals only.
        # Kite independently validates every size and field expression.
        launch = re.fullmatch(r'Routine\s*<[^;]+>\s+('+IDENT+r')\s*=\s*run\s+'+IDENT+r'\s*\(\s*('+IDENT+r')\s*\)\s*;',text)
        if launch:
            pending.add(launch[1])
        elif re.search(r'\brun\s+'+IDENT,text):
            pending.add(None)
        joined = re.fullmatch(r'('+IDENT+r')\s*\.\s*join\s*\(\s*\)\s*;',text)
        if joined:
            pending.discard(joined[1])
        # Preserve the lexical slot's type, never the previous address.
        # Re-read the slot through the same checked expression at the next
        # site. Forget dependent aliases before adding the replacement.
        write=re.fullmatch(r'('+IDENT+r')\s*=\s*([^;]+);',text)
        target=write[1] if write else None
        prior=owners.get(target)
        previous_vector=vectors.get(target)
        rhs=write[2].strip() if write else ''
        source_name=re.sub(r'^view\s+', '',rhs)
        incoming=owners.get(source_name)
        incoming_vector=vectors.get(source_name)
        creates=bool(re.fullmatch(r'(?:new\s+)?'+TYPE+r'(?:\.'+IDENT+r')?\s*\(.*\)|\[.*\]',rhs))
        vector_alias=re.fullmatch(r'(?:view\s*<\s*)?Vector\s*<\s*('+TYPE+r')\s*>\s*>?\s+('+IDENT+r')\s*=\s*(?:view\s+)?('+IDENT+r')\s*;',text)
        if vector_alias and vector_alias[3] in vectors and vector_alias[1]==vectors[vector_alias[3]][1]:
            vectors[vector_alias[2]]=(depth,vector_alias[1],vectors[vector_alias[3]][2] if loan(text) else frozenset([vector_alias[2]]))
        else:vector_alias=None
        # The public Map.putCopy and List.appendCopy take a view of the
        # value. Keep that source root when the receiver and argument are
        # known and the rest of the call cannot perform a second effect.
        # An identically named user method is not evidence of a borrow.
        copied=None
        call=re.fullmatch(r'('+IDENT+r')\s*\.\s*(putCopy|appendCopy)\s*\(([^();]*)\)\s*;',text)
        if call and call[1] in owners:
            receiver=owners[call[1]][1]
            args=[v.strip() for v in call[3].split(',')]
            if ((call[2]=='putCopy' and receiver.startswith('Map<') and len(args)==2
                 and re.fullmatch(r'-?\d+|'+IDENT,args[0])) or
                (call[2]=='appendCopy' and receiver.startswith('List<') and len(args)==1)):
                if re.fullmatch(IDENT,args[-1]) and args[-1]!=call[1]:
                    copied=args[-1]
        lost=set()
        for name in list(vectors):
            if name==copied:continue
            if previous_vector and incoming_vector and name==source_name and name!=target:continue
            if vector_alias and name in (vector_alias[2],vector_alias[3]):continue
            if launch and name == launch[2]:
                continue
            if re.search(r'\b'+re.escape(name)+r'\b(?!\s*(?:\[|\.\s*(?:push|pop|size|clear|resize|reserve)\s*\())',text):
                lost.add(name)
        vectors={name:info for name,info in vectors.items() if name not in lost and info[2].isdisjoint(lost)}
        alias=re.fullmatch(r'(?:view\s*<\s*('+TYPE+r')\s*>|('+TYPE+r'))\s+('+IDENT+r')\s*=\s*(?:view\s+)?('+IDENT+r')\s*;',text)
        if not alias:
            alias=re.fullmatch(r'(?:view\s*<\s*((?:Map|Set|List)<[\w, ]+>)\s*>|((?:Map|Set|List)<[\w, ]+>))\s+('+IDENT+r')\s*=\s*(?:view\s+)?('+IDENT+r')\s*;',text)
        if alias and (alias[4] not in owners or owners[alias[4]][1]!=(alias[1] or alias[2])):
            alias=None
        # A direct transfer changes the path to an already initialized child.
        # Snapshot only paths witnessed before consumption, never a pointer.
        move=re.fullmatch(r'('+IDENT+r')\s*\.\s*('+IDENT+r')\s*=\s*('+IDENT+r')\s*\.\s*transfer\s*\(\s*\)\s*;', text)
        moved={}
        if move and move[1] in owners and move[3] in owners and move[1]!=move[3]:
            if layout[owners[move[1]][1]].get(move[2])==owners[move[3]][1]:
                moved={move[1]+'.'+move[2]+k[len(move[3]):]:(depth,v[1])
                       for k,v in live.items() if k.startswith(move[3]+'.')}
        expired=set()
        for name in list(owners):
            if name==copied:continue
            if re.fullmatch(re.escape(name)+r'\s*;',text):continue
            if incoming and prior and name==source_name and name!=target:continue
            if alias and name==alias[4]:
                continue
            if re.search(r'\b'+re.escape(name)+r'\b(?!\s*\.)|\b'+re.escape(name)+r'\s*\.\s*transfer\b',text):
                expired.add(name)
        # A debugger observation must never extend the lifetime of a loan.
        # Keep the original owner through alias chains, even if the middle
        # name went out of scope. Omit unproved paths after handoff.
        for name in list(owners):
            if name in expired or not owners[name][2].isdisjoint(expired):
                del owners[name]
                live={k:v for k,v in live.items() if not k.startswith(name+'.')}
        for key in list(live):
            if key.count('.')>=2:
                # A method may replace any descendant. Drop nested candidates
                # on a receiver call or a changed prefix.
                fields=key.split('.')
                root=r'\b'+re.escape(fields[0])
                for field in fields[1:-1]:
                    child=root+r'\s*\.\s*'+re.escape(field)
                    if (re.search(root+r'\s*\.\s*'+IDENT+r'\s*\(',text)
                            or re.search(child+r'\b(?!\s*\.\s*'+IDENT+r'\b(?!\s*\())',text)):
                        del live[key]
                        break
                    root=child
        live.update(moved)
        if prior and (creates or (incoming and incoming[1]==prior[1])):
            bind(target,prior[1],prior[0],rebound(prior,incoming))
        if previous_vector and (creates or (incoming_vector and incoming_vector[1]==previous_vector[1])):
            vectors[target]=(previous_vector[0],previous_vector[1],rebound(previous_vector,incoming_vector),*previous_vector[3:])
        match = LOCAL.match(text)
        if match and text.endswith(';') and depth>0:
            live[match[2]] = (depth, match[1])
        obj = re.fullmatch(r'('+TYPE+r')\s+('+IDENT+r')\s*=\s*new\s+\1\s*\([^;]*\)\s*;', text)
        generic=re.fullmatch(r'((?:List|Set|Map)\s*<[\w, <>]+>)\s+('+IDENT+r')\s*=\s*new\s+\1\s*\([^;]*\)\s*;',text)
        if not generic:
            generic=re.fullmatch(r'((?:List|Set|Map)\s*<[\w, <>]+>)\s+('+IDENT+r')\s*=\s*('+IDENT+r')\s*\.\s*deepCopy\s*\(\s*\)\s*;',text)
            if generic and (generic[3] not in owners or owners[generic[3]][1]!=generic[1].replace(' ','')):
                generic=None
        if generic and depth>0:
            kind=generic[1].replace(' ','')
            complete[kind]={}
            layout[kind]={}
            bind(generic[2],kind,depth)
        if not obj:
            obj=re.fullmatch(r'('+TYPE+r')\s+('+IDENT+r')\s*=\s*'+IDENT+r'\s*\([^;]*\)\s*;',text)
        if obj and depth>0 and obj[1] in layout:
            bind(obj[2],obj[1],depth)
        if alias and depth>0:
            bind(alias[3],alias[1] or alias[2],depth,owners[alias[4]][2] if loan(text) else None)
        child = re.fullmatch(r'('+IDENT+r')\s*\.\s*('+IDENT+r')\s*=\s*new\s+('+IDENT+r')\s*\([^;]*\)\s*;',text)
        if child and child[1] in owners and layout[owners[child[1]][1]].get(child[2])==child[3]:
            expand(child[1]+'.'+child[2],child[3],depth)
        # Fixed local arrays have the same verified dense descriptor as a
        # vector, even when Kite moves the payload into an activation slot.
        array=re.fullmatch(r'(?:array\s*<\s*'+SCALAR+r'\s*>|'+SCALAR+r'\s*\[\s*\])\s+('+IDENT+r')\s*=\s*(?:\[[^;]*\]|new\s+(?:array\s*<\s*\w+\s*>\s*\([^;]*\)|\w+\s*\[[^;]*\]))\s*;',text)
        if array and depth>0:
            vectors[array[3]]=(depth,array[1] or array[2],frozenset([array[3]]),'array')
        vector = re.fullmatch(r'Vector\s*<\s*'+SCALAR+r'\s*>\s+('+IDENT+r')\s*=\s*(?:\[[^;]*\]|new\s+Vector\s*<\s*\1\s*>\s*\(\s*\))\s*;',text)
        if not vector:
            candidate=re.fullmatch(r'Vector\s*<\s*('+TYPE+r')\s*>\s+('+IDENT+r')\s*=\s*new\s+Vector\s*<\s*\1\s*>\s*\(\s*\)\s*;',text)
            if candidate and candidate[1] in complete:vector=candidate
        if vector and depth>0:
            vectors[vector[2]]=(depth,vector[1],frozenset([vector[2]]))
        low = depth
        for char in text:
            depth += (char == '{') - (char == '}')
            low = min(low, depth)
        if not opening:
            live = {k: v for k, v in live.items() if v[0] <= low}
            owners = {k: v for k, v in owners.items() if v[0] <= low}
            vectors = {k: v for k, v in vectors.items() if v[0] <= low}
    return result


# Only a verified dense scalar descriptor can reach this helper. The
# length is read anew at each stop. Never load a missing element.
def preview_ir(width):
    # Absent elements are suppressed using the preceding length. Preserve
    # the old 32-bit sentinel for compatibility with prior recordings.
    extend=f'%wide = zext i{width} %x to i64' if width<64 else '%wide = add i64 %x, 0'
    return f"""define internal i64 @__clyth_cdb_preview{width}(ptr %v, i32 %i) {{
entry:
  %n = call i32 @dir.size(ptr %v)
  %present = icmp slt i32 %i, %n
  br i1 %present, label %read, label %absent
read:
  %base = load ptr, ptr %v
  %address = getelementptr i{width}, ptr %base, i32 %i
  %x = load i{width}, ptr %address
  {extend}
  ret i64 %wide
absent:
  ret i64 4294967296
}}"""


PREVIEW_IR="\n".join(preview_ir(width) for width in (8,16,32,64))


# Take the count and bytes from the verified text ABI. Return zero for
# an empty slot. The length guard also protects the last partial word.
TEXT_IR="""define internal i64 @__clyth_cdb_text(ptr %slot, i32 %offset) {
entry:
  %s = load ptr, ptr %slot
  %empty = icmp eq ptr %s, null
  br i1 %empty, label %zero, label %size
zero:
  ret i64 0
size:
  %len = call i64 @text.length(ptr %s)
  %count = icmp eq i32 %offset, -1
  br i1 %count, label %length, label %chunk
length:
  ret i64 %len
chunk:
  %p = call ptr @text.bytes(ptr %s)
  %start = zext i32 %offset to i64
  br label %next
next:
  %n = phi i64 [0,%chunk],[%after,%read]
  %result = phi i64 [0,%chunk],[%merged,%read]
  %index = add i64 %start,%n
  %exists = icmp ult i64 %index,%len
  %fit = icmp ult i64 %n,8
  %go = and i1 %exists,%fit
  br i1 %go, label %read, label %done
read:
  %address = getelementptr i8, ptr %p, i64 %index
  %byte = load i8, ptr %address
  %wide = zext i8 %byte to i64
  %shift = mul i64 %n,8
  %packed = shl i64 %wide,%shift
  %merged = or i64 %result,%packed
  %after = add i64 %n,1
  br label %next
done:
  ret i64 %result
}"""


def vector_witness(lines, last, name, number, descriptors, ignored):
    root = name.split('.')[0]
    size = re.fullmatch(r'  %r\d+ = call i32 @dir.size\(ptr (%o\d+)\)',lines[last])
    if not size or size[1] not in descriptors:
        raise ValueError(f'unverified vector descriptor {root} at line {number}')
    ignored.add(last)
    return size[1]


def member_witness(lines,last,name,number,expected=None):
    # Accept only the contiguous projection produced by Kite. The nested
    # object is a pointer field, followed by a zero-offset alias and a
    # scalar projection. Strip these from the equivalence comparison.
    for _ in range(name.count('.')-1):
        path=re.fullmatch(r'  (%r\d+) = getelementptr %T\.[\w.]+, ptr (%\w+), i32 0, i32 \d+',lines[last])
        child=re.fullmatch(r'  (%r\d+) = load ptr, ptr (%r\d+)(?:, !tbaa !\d+)?',lines[last+1])
        address=re.fullmatch(r'  (%o\d+) = getelementptr i8, ptr (%r\d+), i64 0',lines[last+2])
        if not path or not child or not address or (expected and path[2]!=expected) or path[1]!=child[2] or address[2]!=child[1]:
            raise ValueError(f'unverified child {name} at line {number}')
        expected=address[1]
        last+=3
    field=re.fullmatch(r'  (%r\d+) = getelementptr %T\.[\w.]+, ptr (%\w+), i32 0, i32 \d+',lines[last])
    alias=re.fullmatch(r'  (%o\d+) = getelementptr i8, ptr (%r\d+), i64 0',lines[last+1])
    load=re.fullmatch(r'  %r\d+ = load (i1|i8|i16|i32|i64|float|double|ptr),\s*ptr (%\w+)(?:, !tbaa !\d+)?',lines[last+2])
    if not field or not alias or not load or field[1]!=alias[2] or alias[1]!=load[2] or (expected and field[2]!=expected):
        raise ValueError(f'unverified field projection {name} at line {number}')
    return load,last+2


def embed(folder, source, data, selected, controls, functions, watches, types, no_source, files=(), metadata=None):
    if not files and not re.fullmatch(r'[\w.-]+', source.name, re.ASCII):
        raise ValueError('use a simple source filename for embedded CDB locations')
    listing = [] if no_source else data.decode().splitlines()
    if any(len(row.encode()) > 65535 or '\0' in row for row in listing):
        raise ValueError('unsupported NUL or overlong source line')
    header = ['CDBR2', files[0][0] if files else source.name, str(len(listing)), *listing, str(len(controls)+len(files))]
    header.extend('@'+str(n)+' '+name for name,n in files)
    for event in controls:
        header.append(('+' if event['action']=='enter' else '-') + event['function'])
    header.append(str(len(selected)))
    for n in selected:
        row = [str(n), functions[n]]
        for name in watches.get(n, []):
            kind=types.get(n, {}).get(name, 'raw')
            row.append(name+':'+('int32' if kind=='length32' else kind))
        if len(' '.join(row).encode())>65535: raise ValueError('stop map row exceeds recording format')
        header.append(' '.join(row))
    payload = ('\n'.join(header)+'\n').encode()
    if len(payload) > 8*1024*1024 or max(len(listing),len(controls)+len(files),len(selected))>100000:
        raise ValueError('embedded source map exceeds CDB limits')
    (folder/'map').write_bytes(payload)
    extra=[]
    if metadata:
        import json
        description=json.dumps(metadata,sort_keys=True,separators=(',',':')).encode()
        if len(description)>8388608:raise ValueError('live type inventory too large')
        (folder/'types').write_bytes(description)
        extra=['--add-section','.clyth.types=types','--set-section-flags','.clyth.types=readonly,debug']
    subprocess.run(['llvm-objcopy', *extra,'--add-section', '.clyth.cdb=map',
                    '--set-section-flags', '.clyth.cdb=readonly,debug', 'debug'], cwd=folder, check=True)

class LiveTypes:
    """Lower the checked debug unit's field order to real target offsets.

    A root is a zero-offset reference witnessed in the marked module, a
    verified directory, or a text slot. Offsets are LLVM constant GEPs, never
    host guesses. Unknown layouts and non-owning links are opaque leaves.
    """
    def __init__(self, source, ir):
        scrubbed=re.sub(rb'/\*.*?\*/',b' ',source,flags=re.S)
        self.layout=record_layouts(scrubbed,True)
        self.ir={m[1]:[f.strip() for f in m[2].split(',') if f.strip()]
                 for m in re.finditer(r'^%T\.([\w.]+) = type \{(.*)\}$',ir,re.M)}
        # The compiler makes this decision per specialization. In particular
        # an eight-byte slot is not proof of either inline or pointer storage.
        self.map_storage={m[1]:int(m[2]) for m in re.finditer(
            r'^; clyth\.map\.value ([\w.]+) (\d+)$',ir,re.M)}
        self.key_storage={m[1]:(int(m[2]),m[3]) for m in re.finditer(
            r'^; clyth\.map\.key ([\w.]+) (\d+) (inline|indirect)$',ir,re.M)}
        self.lines=['%cdb.field = type {ptr, i64, ptr}', '%cdb.type = type {i32, i32, ptr}',
                    '%cdb.root = type {ptr, ptr, ptr}',
                    'declare void @__clyth_cdb_live(i32, i32, ptr, i32, ptr)']
        self.ids={}
        self.strings={}
        self.manifest={'layouts':{}, 'sites':{}}

    def string(self,name):
        if not re.fullmatch(IDENT,name):raise ValueError('invalid debug name')
        if name not in self.strings:
            label='@__cdb.name.'+str(len(self.strings))
            self.strings[name]=label
            self.lines.append(f'{label} = private constant [{len(name)+1} x i8] c"{name}\\00"')
        return self.strings[name]

    def describe(self, kind):
        if kind in self.ids:return self.ids[kind]
        symbol='@__cdb.type.'+str(len(self.ids))
        self.ids[kind]=symbol
        primitives=['bool','int8','uint8','int16','uint16','int32','uint32','int64','uint64','float32','float64','string']
        tag=0; count=0; data='null'
        if kind in primitives:
            tag=primitives.index(kind)+1
        elif (match:=re.fullmatch(r'(Vector|List|array)<('+TYPE+r')>',kind)):
            # Both directory entries and List nodes store owned payloads
            # indirectly. The shape of the payload is resolved independently.
            elem=match[2]
            if elem in primitives or elem in self.layout or elem.startswith(('Vector<','List<','Set<','Map<')):
                tag=15 if match[1]=='List' else 13
                data=self.describe(elem)
        elif (generic:=re.fullmatch(r'(Map|Set)<([\w,<>]+)>',kind)):
            args=split_types(generic[2])
            is_set=generic[1]=='Set'
            if len(args)==(1 if is_set else 2):
                key=args[0]
                val='uint8' if is_set else args[1]
                lookup=key if key in primitives else 'view<'+key+'>'
                marker='intrinsic_KeyOnly' if is_set else 'bool'
                bucket=ir_type(f'intrinsic_Buckets<{key},{lookup},{val},{marker}>')
                grouped=self.ir.get(bucket)==['i64','i64','i32','i32','i32','i32']
                key_type=None
                if key in primitives:
                    key_type=self.describe(key)
                elif grouped and key in self.layout and ir_type(key) in self.key_storage:
                    width,mode=self.key_storage[ir_type(key)]
                    desc=self.describe(key)
                    if (key in self.manifest['layouts'] and width>0 and width%8==0
                        and (mode=='inline' or width in (8,16))):
                        # The wrapper belongs to this bucket specialization.
                        # The record can also occur in an ordinary object slot.
                        key_type=symbol+'.key'
                        storage_tag=18 if mode=='inline' else 19
                        self.lines.append(f'{key_type} = private constant %cdb.type {{i32 {storage_tag}, i32 {width}, ptr {desc}}}')
                        self.manifest.setdefault('mapKeys',{})[kind]={'bytes':width,'storage':mode}
                known=val in primitives
                if not known and grouped:
                    # Vector is a built-in directory. Library records require
                    # the exact per-specialization storage decision.
                    width=0 if val.startswith('Vector<') else self.map_storage.get(ir_type(val))
                    if width is not None:
                        self.describe(val)
                        owned_directory=val.startswith(('Vector<','List<','Map<','Set<')) and width==0
                        if owned_directory or val in self.manifest['layouts']:
                            count=width
                            known=True
                            self.manifest.setdefault('mapValues',{})[kind]={'inlineBytes':width,'indirect':width==0}
                if key_type and known:
                    if is_set:
                        tag=16;data=key_type
                    else:
                        tag=17;data=symbol+'.pair'
                        self.lines.append(f'{data} = private constant [2 x ptr] [ptr {key_type}, ptr {self.describe(val)}]')
        elif kind in self.layout and ir_type(kind) in self.ir:
            concrete=ir_type(kind)
            fields=self.layout[kind]
            if '?' not in fields and len(fields)==len(self.ir[concrete]):
                entries=[]
                for i,(name,t) in enumerate(fields.items()):
                    expected={'bool':'i1','float32':'float','float64':'double'}.get(t,
                              'i'+re.sub(r'\D','',t) if re.fullmatch(r'u?int(8|16|32|64)',t) else 'ptr')
                    if self.ir[concrete][i]!=expected:break
                    offset=f'ptrtoint (ptr getelementptr (%T.{concrete}, ptr null, i32 0, i32 {i}) to i64)'
                    entries.append(f'%cdb.field {{ptr {self.string(name)}, i64 {offset}, ptr {self.describe(t)}}}')
                else:
                    tag=14;count=len(entries);data=symbol+'.fields'
                    self.lines.append(f'{data} = private constant [{count} x %cdb.field] ['+', '.join(entries)+']')
                    self.manifest['layouts'][kind]=list(fields.items())
                    self.manifest.setdefault('llvmTypes',{})[kind]='%T.'+concrete
        self.lines.append(f'{symbol} = private constant %cdb.type {{i32 {tag}, i32 {count}, ptr {data}}}')
        return symbol

    def emit(self,site,roots,code):
        self.manifest['sites'][str(site)]={name:t for name,t,_ in roots}
        for j,(name,t,address) in enumerate(roots):
            for k,item in enumerate((self.string(name),self.describe(t),address)):
                var=f'%cdb_live_{site}_{j}_{k}'
                code.append(f'  {var} = getelementptr %cdb.root, ptr %cdb_roots, i32 {j}, i32 {k}')
                code.append(f'  store ptr {item}, ptr {var}')
