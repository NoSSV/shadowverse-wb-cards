"""Cross-platform lock/capacity and disk guard for isolated scalar lab."""
import os,ctypes,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
def capacity():
    if os.name=='nt':
        class Memory(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),('total',ctypes.c_ulonglong),('avail',ctypes.c_ulonglong),('total_page',ctypes.c_ulonglong),('avail_page',ctypes.c_ulonglong),('total_virtual',ctypes.c_ulonglong),('avail_virtual',ctypes.c_ulonglong),('avail_extended',ctypes.c_ulonglong)]
        m=Memory();m.length=ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):return 1
        return max(1,min(3,max(1,(os.cpu_count() or 1)-4),max(1,(m.avail-4*1024**3)//(768*1024**2))))
    n=len(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else (os.cpu_count() or 1)
    avail=1024**3
    try:
        q,p=Path('/sys/fs/cgroup/cpu.max').read_text().split();n=min(n,max(1,int(q)//int(p))) if q!='max' else n
    except (OSError,ValueError):pass
    try:
        avail=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
        lim=Path('/sys/fs/cgroup/memory.max').read_text().strip();used=int(Path('/sys/fs/cgroup/memory.current').read_text());avail=min(avail,max(0,int(lim)-used)) if lim!='max' else avail
    except (OSError,ValueError):pass
    return max(1,min(4,max(1,n-1),max(1,(avail-1024**3)//(768*1024**2))))
def acquire_lock(f):
    if os.name=='nt':
        import msvcrt
        f.seek(0,os.SEEK_END)
        if f.tell()==0:f.write('0');f.flush()
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
def disk_ok(extra=0):
    d=shutil.disk_usage(HERE)
    return d.free-extra>=int(2.5*1024**3) and (d.used+extra)/d.total<.90
