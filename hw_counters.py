"""
hw_counters.py — Native win32pdh GPU/NPU counter collection.

Replaces PowerShell Get-Counter with direct PDH API calls.
Key advantage: no 1-second minimum sample interval.
Typical sample gap: 250ms → ~400ms end-to-end latency.
"""

import re
import time
import threading
import subprocess
import json

import win32pdh


def discover_hardware(script_path: str, timeout: float = 45) -> dict:
    try:
        r = subprocess.run(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script_path],
            capture_output=True, text=True, timeout=timeout,
        )
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout.strip())
        return {}
    except Exception as exc:
        print(f'  Discovery error: {exc}')
        return {}


_LUID_RE = re.compile(r'luid_(0x[0-9a-f]+_0x[0-9a-f]+)', re.IGNORECASE)
_PID_RE = re.compile(r'pid_(\d+)', re.IGNORECASE)


class GpuEngineCounters:
    """
    Reads \\GPU Engine(*)\\Utilization Percentage via win32pdh.

    After two collect() calls (spaced ≥200ms apart), values become valid.
    Splits utilization by LUID so GPU and NPU are reported separately.
    """

    def __init__(self, gpu_luid: str = None, npu_luid: str = None):
        self.gpu_luid = gpu_luid.lower() if gpu_luid else None
        self.npu_luid = npu_luid.lower() if npu_luid else None

        self.gpu_percent = 0.0
        self.npu_percent = 0.0
        self.gpu_ok = False
        self.npu_ok = False
        self.gpu_by_pid = {}
        self.npu_by_pid = {}

        self._query = None
        self._counter = None
        self._ready = False

        self._open_query()

    def _open_query(self):
        try:
            self._query = win32pdh.OpenQuery()

            path = '\\GPU Engine(*)\\Utilization Percentage'
            self._counter = win32pdh.AddCounter(self._query, path)
        except Exception as exc:
            print(f'  PDH open error: {exc}')
            self._query = None

    def collect(self):
        if not self._query:
            return

        try:
            win32pdh.CollectQueryData(self._query)
        except Exception:
            return

        if not self._ready:
            self._ready = True
            return

        gpu_total = 0.0
        npu_total = 0.0
        gpu_found = False
        npu_found = False

        try:
            items = win32pdh.GetFormattedCounterArray(
                self._counter, win32pdh.PDH_FMT_DOUBLE
            )
        except Exception:
            return

        gpu_by_pid = {}
        npu_by_pid = {}

        for instance_name, value in items.items():
            inst_lower = instance_name.lower()
            m = _LUID_RE.search(inst_lower)
            if not m:
                continue
            luid = m.group(1)
            m_pid = _PID_RE.search(inst_lower)
            pid = int(m_pid.group(1)) if m_pid else 0

            if self.gpu_luid and luid == self.gpu_luid:
                gpu_total += value
                gpu_found = True
                if not pid:
                    continue
                gpu_by_pid[pid] = gpu_by_pid.get(pid, 0) + value
            elif self.npu_luid and luid == self.npu_luid:
                npu_total += value
                npu_found = True
                if not pid:
                    continue
                npu_by_pid[pid] = npu_by_pid.get(pid, 0) + value
            elif self.gpu_luid or self.npu_luid:
                continue
            elif 'engtype_3d' in inst_lower or 'engtype_graphics' in inst_lower:
                gpu_total += value
                gpu_found = True
                if not pid:
                    continue
                gpu_by_pid[pid] = gpu_by_pid.get(pid, 0) + value

        self.gpu_percent = round(min(gpu_total, 100.0), 1)
        self.npu_percent = round(min(npu_total, 100.0), 1)
        self.gpu_ok = gpu_found
        self.npu_ok = npu_found
        self.gpu_by_pid = gpu_by_pid
        self.npu_by_pid = npu_by_pid

    def close(self):
        if self._query:
            try:
                win32pdh.CloseQuery(self._query)
            except Exception:
                pass
            self._query = None


class HwCounterThread(threading.Thread):
    """Background thread that continuously samples GPU/NPU at ~250ms intervals."""

    def __init__(self, gpu_luid=None, npu_luid=None, interval=0.25):
        super().__init__(daemon=True)
        self.interval = interval
        self._counters = GpuEngineCounters(gpu_luid, npu_luid)
        self._lock = threading.Lock()
        self.gpu_percent = 0.0
        self.npu_percent = 0.0
        self.gpu_ok = False
        self.npu_ok = False
        self._gpu_by_pid = {}
        self._npu_by_pid = {}

    def run(self):
        self._counters.collect()
        time.sleep(self.interval)

        while True:
            self._counters.collect()
            with self._lock:
                self.gpu_percent = self._counters.gpu_percent
                self.npu_percent = self._counters.npu_percent
                self.gpu_ok = self._counters.gpu_ok
                self.npu_ok = self._counters.npu_ok
                self._gpu_by_pid = dict(self._counters.gpu_by_pid)
                self._npu_by_pid = dict(self._counters.npu_by_pid)

            time.sleep(self.interval)

    def read(self):
        with self._lock:
            return {
                'gpu': self.gpu_percent,
                'npu': self.npu_percent,
                'gpu_ok': self.gpu_ok,
                'npu_ok': self.npu_ok,
            }

    def top_by_pid(self, resource, n=5):
        with self._lock:
            by_pid = self._gpu_by_pid if resource == 'gpu' else self._npu_by_pid
        items = sorted(by_pid.items(), key=lambda x: x[1], reverse=True)
        return [(pid, round(pct, 1)) for pid, pct in items[:n] if pct > 0.1]
