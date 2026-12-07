# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
MODES = {'kite-ipn':1, 'kite-drift':2, 'kite-stable':3, 'kite-glide':4, 'adaptive-i32':5, 'natural':6, 'ordinal-ipn':7}
def mode(name):
    return MODES.get(name,0)
def extra(area,kind):
    names = ['kite-ipn','kite-drift','kite-glide']
    names += ['kite-stable','natural','ordinal-ipn'] if kind else ['adaptive-i32']
    return [(name,[area/'ports']) for name in names]
