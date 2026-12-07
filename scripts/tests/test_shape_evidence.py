# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Synthetic LLVM checks only: never invokes a compiler or generated binary."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('og_language',ROOT/'og/scripts/validate_language.py')
language=importlib.util.module_from_spec(spec);spec.loader.exec_module(language)

class ShapeEvidenceTests(unittest.TestCase):
    def check(self, body, expected=1):
        with tempfile.TemporaryDirectory(dir=ROOT/'.build',prefix='shape-evidence-') as directory:
            ir=Path(directory)/'fixture.ll'
            ir.write_text('define i64 @work() {\n'+body+'\n}\n')
            return language.symbolic_loop_evidence(ir,{'work':expected})
    def test_real_loop_shape(self):
        body='''  ; OG_SHAPE_LOOP prefix-suffix successor=next
  br label %while.cond.1
while.cond.1:
  br i1 %condition, label %while.body.2, label %while.end.3
while.body.2:
  br label %while.cond.1
while.end.3:
  ret i64 0'''
        self.assertEqual(self.check(body)['work']['backedgeHeaders'],1)
    def test_marker_alone_fails(self):
        with self.assertRaises(AssertionError):self.check('  ; OG_SHAPE_LOOP prefix-suffix successor=next\n ret i64 0')
    def test_entry_without_backedge_fails(self):
        with self.assertRaises(AssertionError):self.check('  ; OG_SHAPE_LOOP prefix-suffix successor=next\n br label %while.cond.1\nwhile.cond.1:\n ret i64 0')
    def test_unmarked_loop_fails(self):
        with self.assertRaises(AssertionError):self.check(' br label %while.cond.1\nwhile.cond.1:\n br label %while.cond.1')
if __name__=='__main__':unittest.main()
