# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Render native frontend byte-offset diagnostics as UTF-16 LSP ranges."""
import hashlib
import json
import os
import unicodedata
from urllib.parse import unquote, urlparse
from pathlib import Path
import re
import sys


def position(source, byte):
    prefix = source[:byte]
    column = prefix.rsplit(b'\n', 1)[-1].decode('utf-8', errors='replace')
    return {'line': prefix.count(b'\n'), 'character': len(column.encode('utf-16-le')) // 2}


def source_segments(work, archives, files):
    segments = []
    for i, archive in enumerate(archives):
        segments.append(('clyth-module:'+Path(archive).as_uri()+'!/interface.clyth', (work / f'bound.{i}.source').read_bytes()))
    for i, file in enumerate(files):
        editor = work / f'editor.{i}'
        if len(files) == 1 and (work / 'editor.clyth').is_file():
            editor = work / 'editor.clyth'
        source = editor if editor.is_file() else Path(file)
        segments.append((Path(file).as_uri(), source.read_bytes()))

    return segments


def report(work, status, segments):
    result = {'schemaVersion': 1, 'diagnostics': []}

    def locate(start, end):
        for uri, data in segments:
            if 0 <= start <= len(data):
                return {'uri': uri, 'range': {'start': position(data, start),
                        'end': position(data, min(end, len(data)))}}
            start -= len(data) + 1
            end -= len(data) + 1
        return None

    witnesses = {}
    sources = dict(segments)
    options, hidden, owners = {}, {}, {}
    types = expected_token = None
    with (work / 'program.ll').open('rb') as stream:
        for line in stream:
            if line.startswith(b';!clyth-types '):
                types = line[13:].strip().decode().split('|')
                continue
            if line.startswith(b';!clyth-expected '):
                expected_token = int(line.split()[-1])
                continue
            match = re.fullmatch(rb';!clyth-diagnostic (borrow|destruction|use|shadow-origin|shadow|exception-parent|exception-use|loan-handle|loan-access|catch-first|catch-shadow|unused-local|lookup-fusion|local-layout|unmatched-close|unclosed-open|missing-hash|missing-equality|name-option|unimported|origin-owner|owner-for-borrow|specialization|narrow-literal|stack-placement|bounds-elided|copy-elided|token) (\d+) (\d+)\n', line)
            if match:
                point = locate(int(match[2]), int(match[3]))
                if point:
                    role = match[1].decode()
                    if role in ('name-option', 'unimported'):
                        word = excerpt(point, sources)
                        (options if role == 'name-option' else hidden)[word] = point
                    elif role == 'owner-for-borrow':
                        if 'origin-owner' in witnesses:
                            owners[location_key(point)] = witnesses.pop('origin-owner')
                    elif role in ('unmatched-close', 'unclosed-open'):
                        msg = ('Closing delimiter has no matching opener.' if role == 'unmatched-close'
                               else 'Opening delimiter has no matching closer.')
                        result['diagnostics'].append(dict(point, code='CLY1003', severity=1, source='clythc', message=msg))
                    elif role in ('lookup-fusion', 'local-layout', 'unused-local', 'stack-placement', 'bounds-elided', 'copy-elided', 'narrow-literal', 'specialization'):
                        code, severity, message = {
                            'lookup-fusion': ('KITE4001', 3, 'Reused a validated associative lookup on this path.'),
                            'local-layout': ('KITE4002', 3, 'Selected locality-aware storage for this independent copy.'),
                            'specialization': ('KITE4006', 3, 'Selected the concrete generic instance for these type arguments.'),
                            'stack-placement': ('KITE4003', 3, 'Placed the object descriptor in the stack frame. It needs no separate heap allocation.'),
                            'bounds-elided': ('KITE4004', 3, 'Omitted this index check on the loop path covered by a verified bound.'),
                            'copy-elided': ('KITE4005', 3, 'Read the existing string for this call. Its backing stays valid while the argument is used.'),
                            'narrow-literal': ('CLY3103', 2, 'This explicit conversion discards bits of the integer literal.'),
                            'unused-local': ('CLY3102', 2, 'This local binding is never referenced. Its initializer still executes.'),
                        }[role]
                        result['diagnostics'].append(dict(point, code=code, severity=severity, source='clythc', message=message))
                    elif role == 'shadow':
                        previous = witnesses.pop('shadow-origin', None)
                        if previous:
                            result['diagnostics'].append(dict(point, severity=2, code='CLY3101', source='clythc',
                                message='This local shadows an enclosing binding.',
                                relatedInformation=[{'location': previous, 'message': 'Outer binding declared here.'}]))
                    elif role == 'catch-shadow':
                        previous = witnesses.pop('catch-first', None)
                        if previous:
                            result['diagnostics'].append(dict(point, severity=2, code='CLY3301', source='clythc',
                                message='An earlier catch already handles this exception category.',
                                relatedInformation=[{'location': previous, 'message': 'This handler matches first.'}],
                                data={'hints': ['Place the specific category before its parent to select specialized recovery.']}))
                    else:
                        witnesses[role] = point
    if not status:
        return result
    stderr = (work / 'frontend.err').read_text(errors='replace').strip()
    match = re.search(r'^byte (\d+): (.+)$', stderr, re.M)
    diagnostic = {'severity': 1, 'source': 'clythc', 'code': 'CLY1000',
                  'message': match[2] if match else stderr or f'frontend exited {status}'}
    if match:
        at = int(match[1])
        diagnostic.update(locate(at, at + 1) or {})
    if 'token' in witnesses:
        diagnostic.update(witnesses['token'])
    reason = diagnostic['message']
    if reason == 'unbalanced delimiters' and any(d['code'] == 'CLY1003' for d in result['diagnostics']):
        return result
    rules = {
        'type mismatch': ('CLY1101', 'Check the declared parameter, result, and operand types.'),
        'expected iterable binding or factory': ('CLY2401', 'Use a sequence or a value whose values() method returns a sequence.'),
        'iteration requires a sequence or values method': ('CLY2401', 'Select keys(), values(), or entries() when the collection offers them.'),
        'membership requires a contains method': ('CLY2402', 'The receiver must support a compatible membership query.'),
        'membership must observe its operand': ('CLY2402', 'Declare a borrowing query parameter for a managed key.'),
        'worker reaches shared state or an unverified native effect': ('CLY2202', 'Pass independent state to the worker or use an explicitly verified native synchronization contract.'),
        'routine handle already joined': ('CLY2203', 'Keep the value returned by the first join.'),
        'import has no explicit module binding': ('CLY1201', 'Build the module and bind its archive with --module NAME=PATH.'),
    }
    if reason in rules:
        code, hint = rules[reason]
        diagnostic.update(code=code, data={'hints':[hint]})
    families = [
        ('CLY1001', ('unterminated string', 'unterminated character literal', 'invalid character escape', 'hex byte escape requires two digits'), 'Check the closing quote and the spelling of byte escapes.'),
        ('CLY1002', ('unexpected token', 'unterminated method', 'expected a struct name', 'expected function'), 'Check the surrounding declaration, delimiters, and statement terminator.'),
        ('CLY1102', ('unknown binding', 'unknown function', 'unknown record field', 'unknown record method'), 'Check the spelling, declaration scope, and imported module bindings.'),
        ('CLY1103', ('private method is inaccessible',), 'Call a public method of the type.'),
        ('CLY1301', ('invalid generic type argument', 'missing generic type argument', 'expected generic type argument', 'unterminated generic argument list'), 'Supply the declared type parameters in order inside angle brackets.'),
        ('CLY1401', ('incomplete Copyable protocol', 'Copyable requires an independent copy method', 'Copyable method must be public', 'record does not implement requested Copyable method'), 'Check the public copy method signature and independent ownership of the result.'),
        ('CLY2102', ('cannot consume a borrowed element',), 'Pass an owner, or explicitly create an independent copy if the type supports it. Copying can allocate and changes object identity.'),
        ('CLY2204', ('routine result contains a borrow or thread-affine resource', 'routine argument needs a concurrent lifetime and access contract'), 'Pass independent owned state or use a borrowing contract that remains valid until the worker joins.'),
        ('CLY2102', ('copy or transfer needs an owner', 'transfer requires a local owner in this scope', 'cannot consume a projected view without copying or transferring', 'constructor transfers an owner twice'), 'Transfer a live owner once. To keep two independent values, use the type’s copy operation.'),
        ('CLY1402', ('expected Hashable.hash', 'expected Equalable.equals', 'Equalable.equals takes one borrowed value'), 'Provide the declared hash and equality methods. Equal keys must produce the same hash.'),
        ('CLY1403', ('expected Indexable reader', 'expected Indexable writer'), 'Check the index, result, and assigned value types against the indexing protocol.'),
        ('CLY1502', ('duplicate local', 'duplicate record method', 'duplicate generic declaration', 'duplicate generic parameter'), 'Choose a distinct name in this scope or remove the duplicate declaration.'),
        ('CLY1002', ('expected type',), 'Provide a declared type here, such as int32 or the name of a visible record.'),
        ('CLY1103', ('private field is inaccessible',), 'Use a public method of the record to read or change this field.'),
        ('CLY1104', ('integer literal outside declared range',), 'Choose a representable value or a wider destination type. Changing the type can change arithmetic and ABI behavior.'),
        ('CLY1401', ('resource does not implement Copyable',), 'Keep a view when only access is needed, or transfer the owner if the original binding can be consumed.'),
        ('CLY1402', ('record lacks the required Hashable or Equalable contract',), 'Implement both key operations. Keys that compare equal must produce the same hash.'),
        ('CLY2102', ('constructor cannot consume an owner twice',), 'Give each owned field its own allocation, or make a field a view with a verified lifetime.'),
        ('CLY2103', ('returned view outlives local backing', 'returned directory needs an element backing contract', 'view field has no verified initialization', 'view requires an initialized referent', 'container holds an expired view', 'use after transfer or destruction'), 'Use a live owner for the full duration of each access. Return an independent owned value if the caller must keep it longer.'),
        ('CLY2104', ('managed construction requires new', 'new constructs a managed owner and requires an owning destination'), 'Construct the object into an owning binding with new T(...), then create a view if needed.'),
        ('CLY2203', ('join requires a local owning handle', 'join requires a local owning handle in this scope'), 'Join through the binding that still owns the worker handle. A view cannot consume the join.'),
        ('CLY2204', ('routine loan owner changed during argument evaluation',), 'Evaluate arguments that can change the owner first, then establish the borrow for the worker.'),
        ('CLY2205', ('run requires a declared clythroutine', 'run as requires a routine execution context'), 'Launch a declared clythroutine with run. Use terminal run as only within an executing routine.'),
        ('CLY2403', ('fixed array length cannot change',), 'Update an element in place or choose a Vector when the length must change.'),
        ('CLY2502', ('compiler-owned type name', 'compiler-reserved text range operation', 'compiler-reserved native storage operation', 'unknown compiler-reserved native storage operation', 'compiler-private specialization'), 'Use the public type or method. Compiler-owned storage operations are reserved for verified implementations.'),
        ('CLY2501', ('native storage requires an intrinsic_struct method', 'expected C ABI'), 'Keep native memory access inside a trusted intrinsic and declare the foreign ABI explicitly.'),
    ]
    for code, messages, hint in families:
        if reason in messages:
            diagnostic.update(code=code, data={'hints': [hint]})
            break
    if reason == 'unreachable statement':
        diagnostic.update(code='CLY1501', data={'hints': ['Move the statement to a reachable path or remove it.']})
    token = excerpt(diagnostic, sources) if 'range' in diagnostic else ''
    if reason in ('unknown binding', 'unknown function') and token:
        noun = 'function' if reason == 'unknown function' else 'variable'
        diagnostic['message'] = f"Unknown {noun} '{token}'."
        # An unresolved use can itself explain why an in-scope binding has
        # no references. Do not report that dependent warning as a second issue.
        in_scope = {location_key(loc) for loc in options.values()}
        result['diagnostics'] = [d for d in result['diagnostics']
                                 if d['code'] != 'CLY3102' or location_key(d) not in in_scope]
        possible = [w for w in options if len(w) >= 2 and one_edit(token, w)]
        if token in hidden:
            loc = hidden[token]
            index = next(i for i, (uri, _) in enumerate(segments) if uri == loc['uri'])
            binding = (work / f'bound.{index}.bind').read_text().splitlines()[0].split()[2]
            diagnostic['relatedInformation'] = [{'location': loc, 'message': f"'{token}' is declared in module '{binding}'."}]
            diagnostic['data'] = {'hints': [f"Add 'import {binding}' to use its declarations."]}
        elif len(possible) == 1:
            word = possible[0]
            diagnostic['relatedInformation'] = [{'location': options[word], 'message': f"'{word}' is in scope here."}]
            diagnostic['data'] = {'suggestions': [dict(uri=diagnostic['uri'], range=diagnostic['range'],
                title=f"Did you mean '{word}'?", expectedText=token, newText=word, changesSemantics=True)]}
    for role, requirement in (('missing-hash', 'Hashable.hash'), ('missing-equality', 'Equalable.equals')):
        if role in witnesses:
            declaration = witnesses[role]
            name = excerpt(declaration, sources)
            diagnostic.update(code='CLY1402', message=f"'{name}' needs {requirement} for this operation.")
            if 'token' not in witnesses:
                diagnostic.update(declaration)
            else:
                diagnostic['relatedInformation'] = [{'location': declaration, 'message': 'Key type declared here.'}]
    if reason == 'type mismatch' and types and len(types) == 2:
        diagnostic.update(message=f"Expected {types[1]}, but this expression has type {types[0]}.",
                          data={'hints': ['Use a value of the required type. For integers, check the destination range before requesting a conversion.']})
    if reason == 'unexpected token' and expected_token is not None:
        item = {1: 'an identifier', 2: 'an integer literal', 3: 'a string literal'}.get(expected_token)
        if item is None and 32 <= expected_token < 127:
            item = repr(chr(expected_token))
        if item:
            diagnostic['message'] = f"Expected {item} before " + (repr(token) if token else 'the end of input') + '.'
            if expected_token in (41, 44, 59) and token in (';', '}', '{') and chr(expected_token) != token:
                pos = diagnostic['range']['start']
                diagnostic['data']['suggestions'] = [dict(uri=diagnostic['uri'], range={'start': pos, 'end': pos},
                    expectedText='', newText=chr(expected_token), title=f"Insert {item} before {token!r}.",
                    changesSemantics=False)]
    if reason == 'import has no explicit module binding' and token:
        diagnostic['message'] = f"Module '{token}' has no binding in this compilation."
        diagnostic['data'] = {'hints': [f"Build the module locally, then pass --module {token}=PATH to its archive."]}
    if 'exception-use' in witnesses:
        diagnostic.update(witnesses['exception-use'], code='CLY2301',
            data={'hints': ['Use a declared exception path. Raise a leaf and catch its leaf or an enclosing category.']})
        if 'exception-parent' in witnesses:
            diagnostic['relatedInformation'] = [
                {'location': witnesses['exception-parent'], 'message': 'Exception category declared here.'}]
    elif 'loan-access' in witnesses:
        diagnostic.update(witnesses['loan-access'], code='CLY2201',
            relatedInformation=[{'location': witnesses['loan-handle'], 'message': 'This joinable worker holds the concurrent borrow.'}],
            data={'hints': ['Join the worker before accessing shared backing. Moving the join earlier serializes this part of the program.']})
    elif {'borrow', 'destruction', 'use'} <= witnesses.keys():
        diagnostic.update(witnesses['use'], code='CLY2101',
            message=f"'{excerpt(witnesses['use'], sources)}' refers to an object that no longer exists.",
            relatedInformation=[{'location': witnesses['borrow'], 'message': 'View bound here.'},
                                {'location': witnesses['destruction'], 'message': 'Backing lifetime ended here.'}],
            data={'hints': ['Keep the owner alive through this access.',
                            'An independent copy would keep its own value and mutations would no longer affect the original.']})
        origin = witnesses['borrow']
        owner = owners.get(location_key(origin))
        if owner:
            diagnostic['relatedInformation'].insert(0, {'location': owner,
                'message': f"'{excerpt(owner, sources)}' owned the collection when this view was created."})
        data = sources[origin['uri']]
        pos = origin['range']['start']
        row = data.split(b'\n')[pos['line']]
        before = row.decode(errors='replace').encode('utf-16-le')[:2 * pos['character']].decode('utf-16-le')
        match = re.search(r'\bview[ \t]*<[ \t]*([A-Za-z_]\w*)[ \t]*>(?=[ \t]*$)', before, re.ASCII)
        if match:
            def column(i):
                return {'line': pos['line'], 'character': len(before[:i].encode('utf-16-le')) // 2}
            diagnostic['data']['suggestions'] = [{
                'title': 'Create an independent copy (mutations affect the copy)',
                'changesSemantics': True, 'uri': origin['uri'],
                'range': {'start': column(match.start()), 'end': column(match.end())},
                'expectedText': match.group(), 'newText': match[1]}]
    result['diagnostics'].append(diagnostic)
    return result


def one_edit(a, b):
    """One insertion, deletion, substitution, or adjacent transposition."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if len(a) != len(b):
        short, long = (a, b) if len(a) < len(b) else (b, a)
        return short[i:] == long[i+1:]
    return a[i+1:] == b[i+1:] or (a[i:i+2] == b[i:i+2][::-1] and a[i+2:] == b[i+2:])


def location_key(point):
    start = point['range']['start']
    return point['uri'], start['line'], start['character']


def line_parts(point, sources):
    start, end = point['range']['start'], point['range']['end']
    row = sources[point['uri']].split(b'\n')[start['line']].rstrip(b'\r').decode(errors='replace')
    raw = row.encode('utf-16-le')
    a = start['character'] * 2
    b = end['character'] * 2 if end['line'] == start['line'] else len(raw)
    return tuple(part.decode('utf-16-le', errors='replace') for part in (raw[:a],raw[a:b],raw[b:]))


def excerpt(point, sources):
    return line_parts(point, sources)[1]


def display(line):
    out = []
    width = 0
    for c in line:
        if c == '\t':
            n = 4 - width % 4
            out.append(' ' * n)
            width += n
        elif not c.isprintable():
            escaped = ascii(c)[1:-1]
            out.append(escaped)
            width += len(escaped)
        else:
            out.append(c)
            if not unicodedata.combining(c):
                width += 2 if unicodedata.east_asian_width(c) in ('W','F') else 1
    return ''.join(out), width


def paint(kind, value):
    colors = {'error': 31, 'warning': 33, 'note': 36, 'hint': 36, 'suggestion': 32, 'remark': 36}
    if sys.stdout.isatty() and 'NO_COLOR' not in os.environ and os.environ.get('TERM') != 'dumb':
        return f'\x1b[{colors[kind]}m{value}\x1b[0m'
    return value


def annotated(point, sources, kind, context=False, indent="  "):
    if 'range' not in point:
        return
    uri, row, _ = location_key(point)
    path = os.path.relpath(unquote(urlparse(uri).path)) if uri.startswith('file:') else uri
    before, token, after = line_parts(point, sources)
    n = len(str(row + 1))
    print(f"{indent}→ {path}:{row + 1}:{len(before) + 1}")
    if context and row:
        previous = sources[uri].split(b'\n')[row-1].decode(errors='replace').rstrip('\r')
        print(f"{indent}  {row:>{n}} │ {display(previous)[0]}")
    print(f"{indent}  {row+1:>{n}} │ {display(before + token + after)[0]}")
    offset = display(before)[1]
    length = max(1, display(before + token)[1] - offset)
    print(indent + '  ' + ' ' * n + ' │ ' + ' ' * offset + paint(kind, '^' * length))


def terminal(value, segments):
    sources = dict(segments)
    items = value['diagnostics']
    for item in items:
        kind = {1:'error', 2:'warning', 3:'remark', 4:'hint'}[item['severity']]
        print(paint(kind, f"{kind}[{item['code']}]") + ': ' + item['message'])
        annotated(item, sources, kind, context=True)
        for related in item.get('relatedInformation', []):
            print('  ' + paint('note', 'note:') + ' ' + related['message'])
            annotated(related['location'], sources, 'note', indent='    ')
        for hint in item.get('data', {}).get('hints', []):
            print('  ' + paint('hint', 'hint:') + ' ' + hint)
        for fix in item.get('data', {}).get('suggestions', []):
            print('  ' + paint('suggestion', 'suggestion:') + ' ' + fix['title'])
            before, old, after = line_parts(fix, sources)
            if old == fix['expectedText']:
                print('      │ ' + display(before + fix['newText'] + after)[0])
        print()
    errors = sum(item['severity'] == 1 for item in items)
    if errors:
        print(f"Compilation failed: {errors} error" + ('.' if errors == 1 else 's.'))


if __name__ == '__main__':
    if sys.argv[1] == '--stage-buffers':
        overlays = json.load(sys.stdin)
        files = sys.argv[3:]
        members = set(files)
        if not isinstance(overlays, dict) or any(name not in members or not isinstance(text,str)
                                                 for name,text in overlays.items()):
            sys.exit("editor overlays must belong to the checked source manifest")
        for i,name in enumerate(files):
            if name in overlays:
                (Path(sys.argv[2])/f'editor.{i}').write_bytes(overlays[name].encode())
        sys.exit(0)
    if sys.argv[1] == '--metadata':
        prefix = Path(sys.argv[2])
        value = {'schemaVersion': 1, 'languageVersion': '1.0.0', 'release': prefix.name,
                 'diagnosticsSchemaVersion': 1, 'builtInModules': ['json'], 'positionEncoding': 'utf-16',
                 'languageCapabilities': {'nominalExceptions': True, 'routineExceptionTransport': True,
                                          'diagnosticFormats': ['json', 'text'], 'warningCodes': ['CLY3101','CLY3102','CLY3103','CLY3301'],
                                          'optimizationRemarks': ['KITE4001','KITE4002','KITE4003','KITE4004','KITE4005','KITE4006'],
                                          'membership': True, 'foreach': True, 'threadBackend':'pthread'},
                 'frontendSha256': hashlib.sha256((prefix/'libexec/frontend').read_bytes()).hexdigest()}
    else:
        work = Path(sys.argv[1])
        status, fmt, strict, disabled, remarks, count = sys.argv[2:8]
        count = int(count)
        segments = source_segments(work, sys.argv[8:8+count], sys.argv[8+count:])
        value = report(work, int(status), segments)
        suppressed = set(disabled.split(','))
        value['diagnostics'] = [d for d in value['diagnostics']
                                if (d['severity'] != 2 or d['code'] not in suppressed)
                                and (d['severity'] != 3 or remarks == '1')]
        unique = {}
        for d in value['diagnostics']:
            key = json.dumps(d, sort_keys=True)
            unique.setdefault(key, d)
        value['diagnostics'] = sorted(unique.values(), key=lambda d: d['severity'])
        if strict == '1':
            for d in value['diagnostics']:
                if d['severity'] == 2:
                    d['severity'] = 1
        if fmt == 'text':
            terminal(value, segments)
        else:
            print(json.dumps(value, ensure_ascii=False))
        sys.exit(1 if any(d['severity'] == 1 for d in value['diagnostics']) else 0)
    print(json.dumps(value, ensure_ascii=False))
