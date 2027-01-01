# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Checked Linux x86-64 CDB symbol and native stop transport."""
import hashlib
import re
from contextlib import nullcontext
import json
import os
from pathlib import Path
import signal
import socket
import sys
import struct
import subprocess
import time


def image(path):
    raw = path.read_bytes()
    if raw[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', raw, 18)[0] != 62:
        raise ValueError('expected little-endian ELF64 x86-64')
    start, = struct.unpack_from('<Q', raw, 40)
    size, count = struct.unpack_from('<HH', raw, 58)
    if size != 64 or not count or start + count * size > len(raw):
        raise ValueError('missing section inventory')
    sections = []
    for i in range(count):
        _, kind, flags, addr, offset, length = struct.unpack_from('<II4Q', raw, start + size*i)
        if flags & 2:
            if kind != 8 and offset + length > len(raw):
                raise ValueError('truncated section')
            sections.append((addr, length, flags, kind, None if kind == 8 else
                             hashlib.sha256(raw[offset:offset+length]).digest()))
    if not any(s[2] & 4 for s in sections):
        raise ValueError('no executable section')
    return raw[24:32], sorted(sections)


def resolve(exe, address=None):
    exe = Path(exe).resolve(strict=True)
    record = json.loads(Path(str(exe)+'.cdb.json').read_bytes())
    symbols = Path(str(exe)+'.debug')
    if record.get('backend') != 'external-dwarf':
        raise ValueError('use a --symbols build for address lookup')
    for path, key in [(exe, 'debugElfSha256'), (symbols, 'symbolsSha256')]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != record[key]:
            raise ValueError(f'executable and symbol receipt disagree: {path}')
    if address is None:
        import re
        text = subprocess.check_output(['readelf','--debug-dump=decodedline','--wide',symbols], text=True)
        name = Path(record['source']).name
        rows = re.findall(r'^'+re.escape(name)+r'\s+(\d+)\s+(0x[0-9a-f]+)\b', text, re.M)
        for line in record['lines']:
            pcs = sorted({int(addr,16) for n,addr in rows if int(n)==line})
            print(f'{name}:{line}  '+(' '.join(map(hex,pcs)) or 'unavailable after optimization'))
        return
    pc = int(address, 0)
    if not any(flags & 4 and base <= pc < base+size for base, size, flags, *_ in image(exe)[1]):
        raise ValueError('address outside executable code')
    listing = subprocess.check_output(['llvm-addr2line', '-f', '-i', '-e', symbols, hex(pc)], text=True)
    print(listing.rstrip())
    from cdb_symbols import describe
    describe(symbols, pc, record)


def prompt(tid, stacks, source, lines, site, names, words, stops):
    print(f'Thread {tid}  {source.name}:{site}  {stacks[tid][-1]}')
    print('   ', lines[site-1].strip())
    while True:
        try:
            cmd = input('(cdb) ').strip().split()
        except EOFError:
            cmd = ['quit']
        if not cmd:
            continue
        if cmd[0] in ('s', 'step', 'c', 'continue', 'q', 'quit', 'n', 'next', 'out'):
            return cmd[0]
        if cmd[0] in ('b', 'break', 'delete') and len(cmd)==2 and cmd[1].isdigit():
            n = int(cmd[1])
            if n not in names:
                print('No stop here. Rebuild with --line', n)
            elif cmd[0] == 'delete':
                stops.discard(n)
            else:
                stops.add(n)
            continue
        if cmd[0] in ('locals', 'p', 'print'):
            shown = False
            for name, value in zip(names[site], words):
                if len(cmd)==1 or cmd[1]==name:
                    print(f'  {name} = {value}  ({value:#x})')
                    shown = True
            if not shown:
                print('No matching watch at this stop.')
        elif cmd[0] in ('stack', 'bt'):
            for i, fn in enumerate(reversed(stacks[tid])):
                print(f'  #{i} {fn}')
        elif cmd[0]=='threads':
            for worker, stack in stacks.items():
                if stack:
                    print('  *' if worker==tid else '   ', worker, stack[-1])
        elif cmd[0]=='stops':
            print('  Enabled lines', *sorted(stops))
        else:
            print('  step / next / out / continue / break LINE / delete LINE / stops')
            print('  locals / print NAME / stack / threads / quit')


def attached_session(pid, folder, frontend):
    """Read the source and typed stop map from the *running* image only."""
    if not re.fullmatch(r'[1-9][0-9]{0,9}',pid) or int(pid)>2147483647:
        raise ValueError('expected a positive process ID')
    exe=Path('/proc',pid,'exe')
    with exe.open('rb') as image_file:
        # Read the ELF file directly. Never resolve the path on disk, which
        # can point at a replacement after a rebuild.
        header=image_file.read(64)
        if len(header)!=64 or header[:6]!=b'\x7fELF\x02\x01' or header[18:20]!=b'\x3e\0':
            raise ValueError('attach requires a Linux x86-64 debug program')
        start,=struct.unpack_from('<Q',header,40)
        size,count,names=struct.unpack_from('<HHH',header,58)
        if size!=64 or names>=count:raise ValueError('missing section table')
        image_file.seek(start)
        table=image_file.read(size*count)
        if len(table)!=size*count:raise ValueError('truncated section table')
        def section(index,limit):
            offset,length=struct.unpack_from('<QQ',table,index*64+24)
            if length>limit:raise ValueError('oversized debug section')
            image_file.seek(offset)
            data=image_file.read(length)
            if len(data)!=length:raise ValueError('truncated section')
            return data
        names=section(names,1048576)
        sections={}
        for i in range(count):
            key,=struct.unpack_from('<I',table,i*64)
            if names.startswith((b'.clyth.cdb\0',b'.clyth.types\0'),key):
                sections[names[key:names.index(b'\0',key)]]=section(i,8388608)
        if b'.clyth.cdb' not in sections:raise ValueError('build with clyth build --debug')
        rows=iter(sections[b'.clyth.cdb'].decode().split('\n'))
        def line():
            value=next(rows,None)
            if value is None or len(value)>65535:raise ValueError('invalid source map')
            return value
        def count_lines():
            n=int(line())
            if not 0<=n<=100000:raise ValueError('invalid source extent')
            return n
        if line()!='CDBR2':raise ValueError('unsupported debug map')
        first=line()
        listing=[line() for _ in range(count_lines())]
        if not listing:raise ValueError('desktop attachment needs embedded sources')
        files=[]; controls=[]
        for _ in range(count_lines()):
            item=line()
            if item.startswith('@'):
                n,name=item[1:].split(' ',1)
                files.append((name,int(n)))
            elif item.startswith(('+','-')) and re.fullmatch(r'[-\w.]+',item[1:]):
                controls.append(dict(function=item[1:],action='enter' if item[0]=='+' else 'leave'))
            else:raise ValueError('invalid activation map')
        docs=[]; pos=0
        for name,n in files or [(first,len(listing))]:
            if not re.fullmatch(r'[\w.-]{1,240}\.clyth',name,re.ASCII) or n<1 or pos+n>len(listing):
                raise ValueError('invalid source name or extent')
            doc=folder/str(pos)
            doc.write_text('\n'.join(listing[pos:pos+n])+'\n')
            docs.append((name,doc,n));pos+=n
        if pos!=len(listing):raise ValueError('incomplete source map')
        source=folder/'source'
        source.write_text('\n'.join(listing)+'\n')
        functions={}; watches={}; types={}; locations=[]
        for _ in range(count_lines()):
            site,fn,*fields=line().split()
            n=int(site)
            if not 1<=n<=pos or (locations and locations[-1]>=n) or len(fields)>512:
                raise ValueError('invalid stop map')
            locations.append(n);functions[site]=fn
            types[site]={};watches[site]=[]
            for field in fields:
                key,kind=field.split(':')
                watches[site].append(key); types[site][key]=kind
        receipt=dict(activationSites=controls,lines=locations,watches=watches,lineFunctions=functions)
        session=dict(documents=docs,types=types,attached=True,inspect=b'.clyth.types' in sections)
        def request(rows,stops,site):
            if site in stops:session['play']=False
            return frontend('gui',rows,source,{int(k):v for k,v in watches.items()},
                [(None,c['function'],c['action']) for c in controls],
                {int(k):v for k,v in functions.items()},stops,session)
        with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as channel:
            channel.settimeout(5)
            try:
                channel.connect('\0clyth.cdb.'+pid)
                peer,uid,_=struct.unpack('3i',channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if peer!=int(pid) or uid!=os.geteuid() or channel.recv(2)!=b'A' or not os.path.samestat(
                        os.fstat(image_file.fileno()),exe.stat()):
                    raise ValueError('attachment refused or executable changed')
            except OSError as e:
                raise ValueError('start this debug program with CLYTH_CDB_ATTACH=1 and allow it to reach a statement') from e
            observe(exe,[],source,receipt,set(),16384,3600,True,request,channel,session)


def observe(exe, args, source, receipt, selected, limit, timeout, interactive, frontend=None,
            attached=None, session=None):
    lines = source.read_text().splitlines()
    names = {n: receipt['watches'].get(str(n), []) for n in receipt['lines']}
    controls = receipt['activationSites']
    if attached is None:
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        env = dict(os.environ, CLYTH_CDB_CHANNEL=str(child.fileno()))
    else:
        parent, child = attached, None
    stacks, rows = {}, []
    hits = transitions = total = 0
    mode, last_worker, depth = 'continue', 0, 0
    stops = set(selected)
    with parent, child or nullcontext(), nullcontext() if attached is not None else subprocess.Popen([exe,*args], pass_fds=(child.fileno(),), env=env,
            stdin=subprocess.DEVNULL, stdout=None if interactive and not frontend else subprocess.DEVNULL,
            stderr=None if interactive else subprocess.DEVNULL) as proc:
        if child:child.close()
        try:
            deadline = time.monotonic()+timeout
            while True:
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('native execution time expired')
                parent.settimeout(remaining)
                packet = parent.recv(4105)
                if not packet:
                    break
                if len(packet)<8 or len(packet)>4104 or len(packet)%8:
                    raise ValueError('invalid native stop packet')
                tid, site = struct.unpack_from('<Ii', packet)
                if not tid:
                    raise ValueError('missing worker identity')
                stack = stacks.setdefault(tid, [])
                if site<0:
                    index = -site-1
                    transitions += 1
                    if transitions>262144 or index>=len(controls) or len(packet)!=8:
                        raise ValueError('invalid activation or transition limit reached')
                    info = controls[index]
                    if info['action']=='enter':
                        stack.append(info['function'])
                    elif not stack or stack.pop()!=info['function']:
                        raise ValueError('unbalanced native function exit')
                    rows.append(f'CDB_ACT {tid} {index}')
                else:
                    total += 1
                    if total>262144 or site not in names or len(packet)!=8+8*len(names[site]):
                        raise ValueError('unexpected native site or observation limit exceeded')
                    if not stack or stack[-1]!=receipt['lineFunctions'][str(site)]:
                        raise ValueError('source stop outside current activation')
                    words = struct.unpack_from('<'+'Q'*len(names[site]),packet,8)
                    if site in selected or frontend:
                        hits += 1
                        if hits>limit:
                            raise ValueError('native recording stop limit exceeded')
                        rows.append(f'CDB_STOP {tid} {site}')
                        rows.extend(f'#{i} {fn}' for i, fn in enumerate(reversed(stack[-16:])))
                        rows.extend(f'CDB_WORD {i} {v:#x}' for i,v in enumerate(words))
                        rows.append('CDB_END')
                    step = mode.startswith('s') or (tid==last_worker and (
                        (mode.startswith('n') and len(stack)<=depth) or (mode=='out' and len(stack)<depth)))
                    if interactive and (site in stops or step or (frontend and not selected and total==1)):
                        start = time.monotonic()
                        if session and session.get('inspect'):
                            parent.sendall(b'i')
                            expanded=bytearray()
                            while True:
                                chunk=parent.recv(16385)
                                if chunk in (b'\0',b'!'):break
                                if not chunk or len(chunk)>16384 or len(expanded)+len(chunk)>16777216:
                                    raise ValueError('invalid object stream')
                                expanded.extend(chunk)
                            fields={}
                            for row in expanded.decode('ascii').splitlines():
                                key,sep,value=row.partition(' = ')
                                if sep and re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9.\[\]]{0,2047}',key) and value.isprintable():
                                    fields[key]=value[:65535]
                                if len(fields)>=8192:break
                            if chunk==b'!' or len(fields)>=8192:
                                fields['[objects]']='Partial preview. Use inspect PATH in CDB.'
                            session['fields']=fields
                        if proc is not None:
                            proc.send_signal(signal.SIGSTOP)
                            status = os.waitid(os.P_PID,proc.pid,os.WSTOPPED|os.WEXITED|os.WNOWAIT)
                            if status.si_code != os.CLD_STOPPED:
                                raise ValueError("debugged process exited during pause")
                            os.waitid(os.P_PID,proc.pid,os.WSTOPPED)
                        if frontend:
                            mode = frontend(rows,stops,site)
                        else:
                            mode = prompt(tid,stacks,source,lines,site,names,words,stops)
                        deadline += time.monotonic()-start
                        if mode=='restart' and attached is not None:raise ValueError('cannot restart an attached program')
                        if mode=='restart':
                            return False
                        if mode.startswith('q'):
                            print('Debug session ended.', file=sys.stderr if frontend else sys.stdout)
                            return None
                        if proc is not None:proc.send_signal(signal.SIGCONT)
                        last_worker, depth = tid, len(stack)
                parent.sendall(b'c')
            if proc is None:return None
            status = proc.wait(timeout=max(.01,deadline-time.monotonic()))
            if not transitions:
                raise ValueError("no CDB activation received; check the private session channel and executable")
            if status<0 or any(stacks.values()):
                raise ValueError(f'incomplete debug run (status {status})')
            if interactive:
                print('Program exit status',status,file=sys.stderr if frontend else sys.stdout)
            rows.append(f'CDB_EXIT {status}')
            return '\n'.join(rows)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()


def match_unwind(reference, symbols):
    """Use ordinary unwind records in the *scratch* DWARF link only.

    LLVM emits extra FDEs for leaf functions when locations are present.
    Even with identical instructions, that would move .text. Only handle
    one code section with simple PC-relative relocations to that section.
    image() separately verifies the complete loadable layout after linking.
    """
    def sections(raw):
        if raw[:6] != b'\x7fELF\x02\x01' or raw[16:20]!=b'\x01\x00\x3e\x00':
            raise ValueError('expected an ELF64 x86-64 object')
        start, = struct.unpack_from('<Q',raw,40)
        width, count, strings = struct.unpack_from('<HHH',raw,58)
        if width!=64 or not strings<count or start+width*count>len(raw):
            raise ValueError('invalid section inventory')
        base, = struct.unpack_from('<Q',raw,start+width*strings+24)
        result={}
        for i in range(count):
            pos=start+width*i
            n,kind,flags,_,offset,length=struct.unpack_from('<II4Q',raw,pos)
            name=bytes(raw[base+n:raw.index(0,base+n)])
            if flags&4 and name!=b'.text':
                raise ValueError('optimized mapping requires one code section')
            if name in (b'.text',b'.eh_frame',b'.rela.eh_frame',b'.symtab'):
                if name in result or offset+length>len(raw):
                    raise ValueError('inconsistent object sections')
                result[name]=(pos,offset,length,i)
        return result

    a,b = reference.read_bytes(),bytearray(symbols.read_bytes())
    left,right = sections(a),sections(b)
    def contents(raw,table,key):
        _,offset,length,_=table[key]
        return raw[offset:offset+length]
    if contents(a,left,b'.text')!=contents(b,right,b'.text'):
        raise ValueError('optimized instructions differ with debug locations')
    for key in (b'.eh_frame',b'.rela.eh_frame'):
        if key not in right and key not in left:
            continue
        if key not in right:
            raise ValueError('missing unwind section')
        data=contents(a,left,key) if key in left else b''
        pos,offset,room,_=right[key]
        if len(data)>room:
            raise ValueError('unwind layout exceeds scratch object')
        if key==b'.rela.eh_frame':
            for _,info,_ in struct.iter_unpack('<QQq',data):
                if info & 0xffffffff != 2:
                    raise ValueError('unsupported unwind relocation')
                for raw,table in [(a,left),(b,right)]:
                    sym=contents(raw,table,b'.symtab')
                    _,typ,_,section,value,_=struct.unpack_from('<IBBHQQ',sym,24*(info>>32))
                    if typ!=3 or section!=table[b'.text'][3] or value:
                        raise ValueError('unwind relocation is not relative to the code section')
        b[offset:offset+len(data)]=data
        struct.pack_into('<Q',b,pos+32,len(data))
    symbols.write_bytes(b)


def unstripped_link(log):
    import shlex
    commands = [shlex.split(row) for row in log.splitlines() if row.startswith('ld.lld ') and ' -o stripped ' in row and ' symbols.o ' in row]
    if len(commands)!=1:
        raise ValueError('could not identify the SDK link command')
    cmd = commands[0]
    if cmd.count('-s')!=1 or cmd.count('-o')!=1 or cmd[cmd.index('-o')+1]!='stripped' or 'symbols.o' not in cmd:
        raise ValueError('unexpected optimized link inputs')
    cmd.remove('-s')
    cmd[cmd.index('-o')+1]='with-symbols'
    return cmd
