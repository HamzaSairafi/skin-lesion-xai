"""Windows system, private process and NVIDIA memory sampling for Gate U."""

import ctypes as c
from ctypes import wintypes as w
import os
import subprocess
from threading import Event, Thread
from time import monotonic


class Performance(c.Structure):
    _fields_ = [("cb", w.DWORD)] + [(name, c.c_size_t) for name in (
        "commit", "limit", "commitPeak", "physical", "available", "cache",
        "kernel", "paged", "nonpaged", "page",
    )] + [(name, w.DWORD) for name in ("handles", "processes", "threads")]


class ProcessMemory(c.Structure):
    _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [(name, c.c_size_t) for name in (
        "peakWorkingSet", "workingSet", "peakPagedPool", "pagedPool", "peakNonpagedPool",
        "nonpagedPool", "pagefile", "peakPagefile", "privateCommit", "privateWorkingSet",
    )] + [("sharedCommit", c.c_uint64)]


class ProcessEntry(c.Structure):
    _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD),
                ("heap", c.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD),
                ("executable", w.WCHAR * 260)]


class WindowsMemory:
    def __init__(self):
        self.kernel = c.WinDLL("kernel32", use_last_error=True)
        self.psapi = c.WinDLL("psapi", use_last_error=True)
        self.kernel.OpenProcess.argtypes = (w.DWORD, w.BOOL, w.DWORD)
        self.kernel.OpenProcess.restype = w.HANDLE
        self.kernel.CloseHandle.argtypes = (w.HANDLE,)
        self.kernel.GetProcessTimes.argtypes = (w.HANDLE,) + (c.POINTER(w.FILETIME),) * 4
        self.kernel.CreateToolhelp32Snapshot.argtypes = (w.DWORD, w.DWORD)
        self.kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
        for f in (self.kernel.Process32FirstW, self.kernel.Process32NextW):
            f.argtypes = (w.HANDLE, c.POINTER(ProcessEntry))
        self.psapi.GetPerformanceInfo.argtypes = (c.POINTER(Performance), w.DWORD)
        self.psapi.GetProcessMemoryInfo.argtypes = (w.HANDLE, c.POINTER(ProcessMemory), w.DWORD)

    def system(self):
        info = Performance()
        info.cb = c.sizeof(info)
        if not self.psapi.GetPerformanceInfo(c.byref(info), info.cb):
            raise c.WinError(c.get_last_error())
        return {name: getattr(info, name) * info.page for name in ("physical", "available", "commit", "limit")}

    def process(self, pid):
        handle = self.kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            info = ProcessMemory()
            info.cb = c.sizeof(info)
            if not self.psapi.GetProcessMemoryInfo(handle, c.byref(info), info.cb):
                return None
            clock = [w.FILETIME() for _ in range(4)]
            if not self.kernel.GetProcessTimes(handle, *(c.byref(tick) for tick in clock)):
                return None
            created = (clock[0].dwHighDateTime << 32) | clock[0].dwLowDateTime
            return {"created": created, **{name: getattr(info, name) for name in (
                "workingSet", "peakWorkingSet", "privateWorkingSet", "privateCommit", "peakPagefile",
            )}}
        finally:
            self.kernel.CloseHandle(handle)

    def tree(self, root):
        handle = self.kernel.CreateToolhelp32Snapshot(2, 0)
        if handle == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        try:
            entry = ProcessEntry()
            entry.size = c.sizeof(entry)
            children = {}
            running = self.kernel.Process32FirstW(handle, c.byref(entry))
            while running:
                children.setdefault(entry.parent, []).append(entry.pid)
                running = self.kernel.Process32NextW(handle, c.byref(entry))
            pids = {root}
            pending = [root]
            while pending:
                new = set(children.get(pending.pop(), ())) - pids
                pending.extend(new)
                pids.update(new)
            samples = {pid: self.process(pid) for pid in sorted(pids)}
            floor = samples[root]["created"] if samples[root] else 0
            available = {pid: row for pid, row in samples.items() if row is not None and row["created"] >= floor}
            return {
                "pids": sorted(available),
                "unreadablePids": [pid for pid, row in samples.items() if row is None],
                **{key: sum(row[key] for row in available.values()) for key in ("privateWorkingSet", "privateCommit")},
            }
        finally:
            self.kernel.CloseHandle(handle)


class Sampler:
    def __init__(self, state, directory, interval):
        self.state = state
        self.memory = WindowsMemory()
        self.interval = interval
        self.rows = []
        self.failure = None
        self.stop = Event()
        self.started = monotonic()
        self.gpu_log = (directory / "gpu.csv").open("x", encoding="utf-8")
        self.gpu = subprocess.Popen(
            ["nvidia-smi", "--query-gpu=timestamp,memory.used,memory.free,memory.total,utilization.gpu",
             "--format=csv,noheader,nounits", "-lms", "200"],
            stdout=self.gpu_log, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.thread = Thread(target=self.run, daemon=True)
        self.thread.start()

    def sample(self, phase=None):
        browser = self.state.get("browserPid")
        self.rows.append({"seconds": monotonic() - self.started, **self.state,
                          **({"backendPhase": phase} if phase else {}),
                          "system": self.memory.system(), "backend": self.memory.process(os.getpid()),
                          "browser": self.memory.tree(browser) if browser else None})

    def run(self):
        try:
            while not self.stop.is_set():
                self.sample()
                self.stop.wait(self.interval)
        except Exception as error:
            self.failure = str(error)

    def close(self):
        self.stop.set()
        self.thread.join()
        if self.gpu.poll() is None:
            self.gpu.terminate()
        self.gpu.wait()
        self.gpu_log.close()
