"""
benchmark_latency.py — Measure end-to-end latency of the PC Monitor pipeline
vs Task Manager's known refresh rates.

Measures:
  1. PDH GPU/NPU sample time (win32pdh CollectQueryData + parse)
  2. CPU/Memory sample time (psutil)
  3. SSE delivery latency (Flask → browser)
  4. Full pipeline: sample → JSON → SSE → render-ready

Compares against Task Manager's known 1-second refresh interval.
"""

import time
import statistics
import json
import threading
import urllib.request

import psutil
import win32pdh


def measure_pdh_sample(n=20, interval=0.25):
    """Measure how long a single PDH GPU Engine collect + parse takes."""
    query = win32pdh.OpenQuery()
    counter = win32pdh.AddCounter(query, "\\GPU Engine(*)\\Utilization Percentage")

    # Prime (first collect = baseline, no values yet)
    win32pdh.CollectQueryData(query)
    time.sleep(interval)

    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        win32pdh.CollectQueryData(query)
        items = win32pdh.GetFormattedCounterArray(counter, win32pdh.PDH_FMT_DOUBLE)
        # Simulate LUID parsing (iterate all instances)
        for name, val in items.items():
            _ = name.lower()
        t1 = time.perf_counter()
        times.append((t1 - t0) * 1000)  # ms
        time.sleep(interval)

    win32pdh.CloseQuery(query)
    return times


def measure_psutil_cpu(n=20):
    """Measure psutil CPU + memory sample time."""
    psutil.cpu_percent(interval=None)  # prime
    time.sleep(0.1)

    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        psutil.cpu_percent(interval=None)
        psutil.cpu_freq()
        psutil.virtual_memory()
        t1 = time.perf_counter()
        times.append((t1 - t0) * 1000)
        time.sleep(0.05)

    return times


def measure_sse_latency(url="http://127.0.0.1:5555/api/stream", n=10, timeout=10):
    """Measure time between SSE events (= server push interval)."""
    import http.client
    from urllib.parse import urlparse

    parsed = urlparse(url)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=timeout)
    conn.request("GET", parsed.path)
    resp = conn.getresponse()

    intervals = []
    last_time = None
    count = 0

    buf = b""
    while count < n + 1:
        chunk = resp.read(1)
        if not chunk:
            break
        buf += chunk
        if buf.endswith(b"\n\n"):
            now = time.perf_counter()
            line = buf.decode("utf-8", errors="replace").strip()
            if line.startswith("data:"):
                if last_time is not None:
                    intervals.append((now - last_time) * 1000)
                    count += 1
                last_time = now
            buf = b""

    conn.close()
    return intervals


def measure_full_pipeline(url="http://127.0.0.1:5555/api/stream", n=10, timeout=10):
    """Measure time from request to first SSE data event (initial latency)."""
    import http.client
    from urllib.parse import urlparse

    parsed = urlparse(url)

    times = []
    for _ in range(min(n, 5)):
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=timeout)
        t0 = time.perf_counter()
        conn.request("GET", parsed.path)
        resp = conn.getresponse()

        buf = b""
        while True:
            chunk = resp.read(1)
            if not chunk:
                break
            buf += chunk
            if buf.endswith(b"\n\n"):
                line = buf.decode("utf-8", errors="replace").strip()
                if line.startswith("data:"):
                    t1 = time.perf_counter()
                    times.append((t1 - t0) * 1000)
                    break
                buf = b""

        conn.close()

    return times


def fmt(times):
    """Format timing stats."""
    if not times:
        return "no data"
    med = statistics.median(times)
    mn = min(times)
    mx = max(times)
    avg = statistics.mean(times)
    return f"avg {avg:.0f}ms  med {med:.0f}ms  min {mn:.0f}ms  max {mx:.0f}ms"


def bar(ms, max_ms=2000, width=40):
    """ASCII bar chart segment."""
    filled = int(min(ms / max_ms, 1.0) * width)
    return "█" * filled + "░" * (width - filled)


def main():
    print()
    print("=" * 62)
    print("  PC Monitor — Latency Benchmark")
    print("=" * 62)
    print()

    # ---- 1. PDH GPU/NPU ----
    print("  [1/4] Measuring PDH GPU Engine sample time (20 samples)...")
    pdh_times = measure_pdh_sample(n=20, interval=0.25)
    pdh_avg = statistics.mean(pdh_times)
    print(f"         {fmt(pdh_times)}")

    # ---- 2. psutil CPU/Memory ----
    print("  [2/4] Measuring psutil CPU+Memory sample time (20 samples)...")
    cpu_times = measure_psutil_cpu(n=20)
    cpu_avg = statistics.mean(cpu_times)
    print(f"         {fmt(cpu_times)}")

    # ---- 3. SSE push interval ----
    sse_ok = True
    try:
        urllib.request.urlopen("http://127.0.0.1:5555/api/metrics", timeout=2)
    except Exception:
        sse_ok = False
        print("  [3/4] SSE: server not running, skipping")
        print("  [4/4] Pipeline: server not running, skipping")

    sse_avg = 0
    pipeline_avg = 0
    if sse_ok:
        print("  [3/4] Measuring SSE push interval (10 events)...")
        sse_times = measure_sse_latency(n=10)
        sse_avg = statistics.mean(sse_times) if sse_times else 0
        print(f"         {fmt(sse_times)}")

        # ---- 4. Full pipeline ----
        print("  [4/4] Measuring request→first-event latency (5 trials)...")
        pipe_times = measure_full_pipeline(n=5)
        pipeline_avg = statistics.mean(pipe_times) if pipe_times else 0
        print(f"         {fmt(pipe_times)}")

    # ---- Comparison ----
    monitor_gpu = pdh_avg + sse_avg  # sample + push
    monitor_cpu = cpu_avg + sse_avg
    tm_refresh = 1000  # Task Manager default 1s

    print()
    print("─" * 62)
    print("  LATENCY COMPARISON: PC Monitor vs Task Manager")
    print("─" * 62)
    print()

    # Header
    hdr = f"  {'Metric':<18} {'Monitor':>10} {'Task Mgr':>10} {'Speedup':>10}"
    print(hdr)
    print("  " + "─" * 50)

    rows = [
        ("CPU / Memory",   monitor_cpu,  tm_refresh),
        ("GPU (engine)",   monitor_gpu,  tm_refresh),
        ("NPU (engine)",   monitor_gpu,  tm_refresh),
    ]

    for label, mon_ms, tm_ms in rows:
        speedup = tm_ms / mon_ms if mon_ms > 0 else 0
        print(f"  {label:<18} {mon_ms:>7.0f} ms {tm_ms:>7.0f} ms    {speedup:>5.1f}×")

    print()
    print("  Visual timeline (lower = faster):")
    print()
    print(f"  CPU  Monitor  {bar(monitor_cpu)}  {monitor_cpu:.0f}ms")
    print(f"       TaskMgr  {bar(tm_refresh)}  {tm_refresh:.0f}ms")
    print()
    print(f"  GPU  Monitor  {bar(monitor_gpu)}  {monitor_gpu:.0f}ms")
    print(f"       TaskMgr  {bar(tm_refresh)}  {tm_refresh:.0f}ms")
    print()

    if sse_ok:
        print("  Pipeline breakdown:")
        print(f"    PDH collect + parse:  {pdh_avg:>6.0f} ms")
        print(f"    psutil CPU+Mem:       {cpu_avg:>6.0f} ms")
        print(f"    SSE push interval:    {sse_avg:>6.0f} ms")
        if pipeline_avg:
            print(f"    First event latency:  {pipeline_avg:>6.0f} ms")

    print()
    print("  Notes:")
    print("  • Task Manager refreshes at 1000ms (Normal) or 500ms (High)")
    print("  • Monitor uses 250ms PDH sampling + 300ms SSE push")
    print("  • Monitor adds spring physics smoothing on the frontend")
    print()


if __name__ == "__main__":
    main()
