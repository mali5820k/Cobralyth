# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Simultaneous userspace PMU counts on a Linux server's warmed threads."""
from contextlib import ExitStack
import ctypes
from pathlib import Path
import os
import struct


EVENTS = {"instructions": 1, "cycles": 0, "branches": 4, "branch_misses": 5, "cache_misses": 3}


class ServerCounters:
    def __init__(self, pid):
        self.tasks = Path("/proc") / str(pid) / "task"
        self.group = {}
        self.fds = ExitStack()

    def threads(self):
        return {int(thread.name) for thread in self.tasks.iterdir()}

    def __enter__(self):
        # PERF_ATTR_SIZE_VER0. Only fields defined by the original kernel ABI
        # are needed. Each group schedules all five events on one server thread.
        machine = os.uname().machine
        syscall = {"x86_64": 298, "aarch64": 241}.get(machine)
        if syscall is None:
            raise OSError(f"perf_event_open syscall number unavailable on {machine}")
        libc = ctypes.CDLL(None, use_errno=True)
        try:
            for tid in sorted(self.threads()):
                leader = -1
                for event in EVENTS.values():
                    attr = ctypes.create_string_buffer(64)
                    struct.pack_into("=IIQQQQQ", attr, 0, 0, 64, event, 0, 0, 11, (1<<5) | (1<<6))
                    fd = libc.syscall(syscall, ctypes.byref(attr), tid, -1, leader, 8)
                    if fd < 0:
                        err = ctypes.get_errno()
                        raise OSError(err, f"perf_event_open tid={tid}: {os.strerror(err)}")
                    self.fds.callback(os.close, fd)
                    if leader < 0:
                        leader = fd
                self.group[tid] = leader
            return self
        except BaseException:
            self.fds.close()
            raise

    def __exit__(self, *_):
        self.fds.close()

    def snapshot(self):
        if self.threads() != self.group.keys():
            raise RuntimeError("server thread set changed during PMU sampling")
        rows = {}
        layout = struct.Struct("=" + "Q"*(len(EVENTS)+3))
        for tid, fd in self.group.items():
            n, enabled, running, *values = layout.unpack(os.read(fd, layout.size))
            if n != len(EVENTS):
                raise RuntimeError("incomplete PMU group")
            rows[tid] = [enabled, running, *values]
        return rows

    def interval(self, before):
        after = self.snapshot()
        total = dict.fromkeys(EVENTS, 0)
        times = {}
        for tid, final in after.items():
            enabled, running, *values = [end-start for start, end in zip(before[tid], final)]
            if running < enabled * .98:
                raise RuntimeError(f"PMU group multiplexed for thread {tid}")
            for name, value in zip(EVENTS, values):
                total[name] += value
            times[str(tid)] = {"enabled": enabled, "running": running}
        if not total["instructions"]:
            raise RuntimeError("no server instructions counted")
        return {"counts": total, "thread_times_ns": times}
