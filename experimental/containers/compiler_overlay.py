# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Private compiler changes, applied only while materializing experimental source."""
from pathlib import Path

FILES = Path(__file__).resolve().parent / "compiler"


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("compiler overlay context changed: " + old)
    return text.replace(old, new)


def apply(name, text):
    if name == "native_nodes.clyth":
        marker = "if (kinds[token+2]==123)"
        return once(text, marker, 'if (kinds[token+2]==58) { return named(token+3,"Protocols"); }\n    '+marker)
    if name == "native_spans.clyth":
        marker = "int32 spanOp(int32 n) {"
        ops = ["InlineWords","ByteLoad","ByteWrite","CountEqual","CopyCounted"]
        lines = [f'    if (named(n,"intrinsic_{op}")) {{ return {code}; }}' for code,op in enumerate(ops,34)]
        text = once(text,marker,marker+"\n"+"\n".join(lines))
        return once(text,"    bool width=op==26;",(FILES/"inline_words.clyth").read_text()+"    bool width=op==26;")
    # Public lexical string placement now lives in the self-hosted sources.
    return text
