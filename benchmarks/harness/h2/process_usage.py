# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Collect per-child Linux resource usage without assuming a mounted PID namespace."""
import os,time

def terminate_with_usage(proc,timeout=15):
 proc.terminate();deadline=time.monotonic()+timeout
 while True:
  try:pid,status,usage=os.wait4(proc.pid,os.WNOHANG)
  except ChildProcessError:return proc.returncode,None
  if pid:
   proc.returncode=os.waitstatus_to_exitcode(status)
   return proc.returncode,usage
  if time.monotonic()>=deadline:
   proc.kill();pid,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
   raise TimeoutError('server did not shut down before resource collection deadline')
  time.sleep(.001)
