# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Line candidates and statement regions for checked CDB split symbols."""
import re


def candidates(source):
    """Conservative subset. Kite and the stripped-IR equivalence check decide."""
    depth = 0
    inside = 0
    record = False
    result = []
    for n, raw in enumerate(source.splitlines(), 1):
        text = re.sub(rb'"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27', b'_', raw)
        text = text.split(b'//', 1)[0].strip()
        if not text:
            continue
        if depth == 0:
            record = bool(re.match(rb'struct\s+\w+\s*\{', text))
            inside = int(bool(re.match(rb'(?:[\w<>.,]+\s+)+\w+\s*\(.*\).*\{$', text)))
        elif record and depth == 1:
            inside = 2 if re.match(rb'(?:[\w<>.,]+\s+)+\w+\s*\(.*\).*\{$', text) else 0
        elif inside and depth >= inside and not text.startswith((b'}', b'else', b'catch', b'//', b'/*')):
            if (text.endswith(b';') and text.count(b';') == 1 and b'{' not in text
                    and raw.strip().endswith(b';')) or re.match(rb'^(if|while)\s*\(', text):
                result.append(n)
        depth += text.count(b'{') - text.count(b'}')
    if not result:
        raise ValueError('no complete statements recognized. Select --line explicitly')
    return result


def region(lines, start, end):
    """Instructions between two proven markers on paths reaching the end.

    A launch, checked call or join may cross blocks emitted out of order.
    Follow only local direct edges. Reject a block with a predecessor from
    outside the statement rather than attributing unrelated work to it.
    """
    first = start
    while first >= 0 and not lines[first].startswith('define '):
        first -= 1
    last = lines.index('}', start)
    if first < 0 or not start < end < last:
        raise ValueError('statement markers must stay in the same function')
    labels = {lines[i][:-1]: i for i in range(first+1, last) if lines[i].endswith(':')}
    edges = {}
    incoming = {}
    for i in range(first+1, last):
        line = lines[i].lstrip()
        if line.startswith('br '):
            succ = [labels[name] for name in re.findall(r'label %([-\w.]+)', line)]
        elif line.startswith(('ret ', 'unreachable', 'resume ')):
            succ = []
        else:
            succ = [i+1]
        edges[i] = succ
        for j in succ:
            incoming.setdefault(j, []).append(i)
    def reach(edges, initial, stop):
        seen = set()
        todo = [initial]
        while todo:
            i = todo.pop()
            if i != stop and i not in seen:
                seen.add(i)
                todo.extend(edges.get(i, ()))
        return seen
    body = reach(edges, start, end) & reach(incoming, end, start)
    if not body or any(j != start and j not in body for i in body for j in incoming.get(i, ())):
        raise ValueError('cannot isolate normal continuation of selected statement')
    return sorted(i for i in body if lines[i].startswith('  ') and not lines[i].lstrip().startswith(';'))


def describe(symbols, pc, receipt):
    """Report only the location at the given program counter, never a guessed value."""
    import subprocess
    def dwarf(*args):
        return subprocess.check_output(['llvm-dwarfdump', *args, symbols], text=True)

    found = dwarf('--lookup='+hex(pc))
    line = re.search(r"Line info: file .*, line (\d+),", found)
    if not line or line[1] == '0':
        print('No confirmed statement at this address.')
        return
    requested = receipt['watches'].get(line[1], [])
    if not requested:
        return
    scopes = re.findall(r'^(0x[0-9a-f]+):\s+DW_TAG_lexical_block$', found, re.M)
    result = {}
    if scopes:
        block = dwarf('--debug-info='+scopes[-1], '--show-children', '--recurse-depth=1')
        for tag, item in re.findall(r'^0x[0-9a-f]+:\s+(DW_TAG_\w+)(.*?)(?=^0x|\Z)', block, re.S | re.M):
            if tag != 'DW_TAG_variable':
                continue
            name = re.search(r'DW_AT_(?:name|abstract_origin)\s+\((?:0x[0-9a-f]+ )?"(\w+)"\)', item)
            if not name or name[1] not in requested:
                continue
            constant = re.search(r'DW_AT_const_value\s+\(([-0-9]+|0x[0-9a-f]+)\)', item)
            loc = re.search(r'DW_AT_location\s+\((DW_OP_[^\n()]+)\)', item)
            if constant:
                result[name[1]] = 'constant ' + constant[1]
            elif loc:
                result[name[1]] = 'location ' + loc[1]
            else:
                for lo, hi, expr in re.findall(r'\[(0x[0-9a-f]+), (0x[0-9a-f]+)\): (DW_OP_[^\n)]+)', item):
                    if int(lo,16) <= pc < int(hi,16):
                        result[name[1]] = 'location ' + expr
    for name in requested:
        print(f'  {name}: {result.get(name, "unavailable here")}')
