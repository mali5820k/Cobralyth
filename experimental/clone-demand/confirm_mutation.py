# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Attribute mutable-path changes against both the grouped release and prior compact candidate."""
from panel import OUT, BASE
import compare
if __name__=='__main__':
    compare.CASES=('upper32','stride256','mixed-growth')
    compare.OUT=OUT
    compare.measure(['production',BASE,'demand-production'],'replacement-confirm',15,73247)
