# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set pagination off
set trace-commands on
set confirm off
set print thread-events on
break native.clyth:19
break native.clyth:11
break native.clyth:6
break native.clyth:13
break native.clyth:21
run
echo \nMain thread before starting the quote:\n
info locals
continue
echo \nWorker before calling lineTotal:\n
info locals
step
echo \nInside lineTotal:\n
info locals
backtrace 5
continue
echo \nWorker before returning the invoice total:\n
info locals
info threads
continue
echo \nMain thread after join:\n
info locals
continue
quit
