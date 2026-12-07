# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Read effective Linux placement and resource controls without changing the host."""
import os,resource
from pathlib import Path

def envelope(cpus):
    def read(p):
        try:return Path(p).read_text().strip()
        except OSError:return None
    cpu={}
    for c in cpus:
        root=Path(f'/sys/devices/system/cpu/cpu{c}')
        cpu[str(c)]={name:read(root/path) for name,path in [('core','topology/core_id'),('socket','topology/physical_package_id'),('siblings','topology/thread_siblings_list'),
            ('policy','cpufreq/scaling_governor'),('scaling_driver','cpufreq/scaling_driver'),('max_khz','cpufreq/scaling_max_freq')]}
    cgroup=read('/proc/self/cgroup') or '';cgbase=Path('/sys/fs/cgroup');ancestors={}
    for line in cgroup.splitlines():
        if line.startswith('0::'):
            target=cgbase/line[3:].lstrip('/')
            for p in (target,*target.parents):
                if p==cgbase.parent:break
                fields={key:read(p/key) for key in ('cpu.max','memory.max','cpuset.cpus.effective','memory.swap.max')}
                if any(v is not None for v in fields.values()):ancestors[str(p)]=fields
    return dict(cpus=cpu,cgroup=cgroup,cgroup_limits=ancestors,scope='Visible cgroup v2 ancestors; missing values are unavailable',
        rlimit_as=resource.getrlimit(resource.RLIMIT_AS),rlimit_cpu=resource.getrlimit(resource.RLIMIT_CPU),rlimit_nofile=resource.getrlimit(resource.RLIMIT_NOFILE),
        inherited_affinity=sorted(os.sched_getaffinity(0)),smt_active=read('/sys/devices/system/cpu/smt/active'),
        turbo_disabled=read('/sys/devices/system/cpu/intel_pstate/no_turbo'),kernel_command_line=read('/proc/cmdline'),
        runtime_knobs={k:os.environ[k] for k in ('GOGC','GOMEMLIMIT','JAVA_TOOL_OPTIONS','DOTNET_GCHeapHardLimit','DOTNET_gcServer','NODE_OPTIONS') if k in os.environ})
