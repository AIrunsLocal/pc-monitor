"""
PC Performance Monitor — compact floating widget for Copilot+ PC demos.
Win+M to show/hide · Always-on-top · ~3×3 inches
"""

import os
import sys
import json
import time
import re
import threading
import subprocess
import ctypes
import ctypes.wintypes
from collections import deque

import psutil
from flask import Flask, render_template, jsonify, Response

from hw_counters import discover_hardware, HwCounterThread

# ── paths ──────────────────────────────────────────────────────────
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_BUNDLE_DIR = getattr(sys, '_MEIPASS', _BASE_DIR)

app = Flask(
    __name__,
    template_folder=os.path.join(_BUNDLE_DIR, 'templates'),
    static_folder=os.path.join(_BUNDLE_DIR, 'static'),
)

# ── constants ──────────────────────────────────────────────────────
POLL_INTERVAL = 0.3
HISTORY_SIZE = 60
HW_SAMPLE_INTERVAL = 0.25
_CPU_COUNT = psutil.cpu_count() or 1
_SAFE_PATH_RE = re.compile(r'^[\\\w\s\(\)\*#%\-\./®™©:]+$', re.UNICODE)

# ── global state ───────────────────────────────────────────────────
_window = None
_visible = True
_lock = threading.Lock()


# ── MetricsCollector ───────────────────────────────────────────────
class MetricsCollector:
    def __init__(self):
        self.cpu_percent = 0.0
        self.cpu_freq_ghz = 0.0
        self.cpu_cores = psutil.cpu_count(logical=True)
        self.cpu_name = ''
        self.cpu_history = deque(maxlen=HISTORY_SIZE)

        self.mem_percent = 0.0
        self.mem_used_gb = 0.0
        self.mem_total_gb = round(psutil.virtual_memory().total / 1073741824, 1)
        self.mem_history = deque(maxlen=HISTORY_SIZE)

        self.gpu_percent = 0.0
        self.gpu_name = 'GPU'
        self.gpu_available = False
        self.gpu_history = deque(maxlen=HISTORY_SIZE)

        self.npu_percent = 0.0
        self.npu_name = 'NPU'
        self.npu_available = False
        self.npu_history = deque(maxlen=HISTORY_SIZE)

        # hw counter state
        self.gpu_luid = None
        self.npu_luid = None
        self.npu_counter_path = None

        self._script_dir = _BUNDLE_DIR
        self._hw_thread = None
        threading.Thread(target=self._discover_hardware, daemon=True).start()

    def _discover_hardware(self):
        script = os.path.join(self._script_dir, 'discover.ps1')
        data = discover_hardware(script)
        if data:
            self.cpu_name = data.get('cpu_name', '') or ''
            self.gpu_name = data.get('gpu_name', '') or 'GPU'

            gpu_luid = data.get('gpu_luid', '')
            npu_luid = data.get('npu_luid', '')
            npu_name = data.get('npu_name', '')

            if gpu_luid:
                self.gpu_luid = gpu_luid
                print(f'  GPU LUID: {gpu_luid} ({self.gpu_name})')

            if npu_luid:
                self.npu_luid = npu_luid
                self.npu_name = npu_name or 'NPU'
                self.npu_available = True
                print(f'  NPU LUID: {npu_luid} ({self.npu_name})')
            else:
                print('  NPU: not detected')
        else:
            print('  Discovery: no data returned')

        self._hw_thread = HwCounterThread(
            gpu_luid=self.gpu_luid,
            npu_luid=self.npu_luid,
            interval=HW_SAMPLE_INTERVAL,
        )
        self._hw_thread.start()
        print(f'  PDH collector running ({int(HW_SAMPLE_INTERVAL * 1000)}ms interval)')

    def _collect_hw_counters(self):
        if not self._hw_thread:
            return
        hw = self._hw_thread.read()
        self.gpu_percent = hw['gpu']
        self.gpu_available = hw['gpu_ok']
        if hw['npu_ok']:
            self.npu_percent = hw['npu']
            self.npu_available = True

    def collect(self):
        self.cpu_percent = psutil.cpu_percent(interval=None)
        freq = psutil.cpu_freq()
        if freq:
            self.cpu_freq_ghz = round(freq.current / 1000, 2)
        self.cpu_history.append(self.cpu_percent)

        mem = psutil.virtual_memory()
        self.mem_percent = mem.percent
        self.mem_used_gb = round(mem.used / 1073741824, 1)
        self.mem_history.append(self.mem_percent)

        self._collect_hw_counters()
        self.gpu_history.append(self.gpu_percent)
        self.npu_history.append(self.npu_percent)

    def to_dict(self):
        return {
            'cpu': {
                'percent': self.cpu_percent,
                'freq_ghz': self.cpu_freq_ghz,
                'cores': self.cpu_cores,
                'name': self.cpu_name,
                'history': list(self.cpu_history),
            },
            'memory': {
                'percent': self.mem_percent,
                'used_gb': self.mem_used_gb,
                'total_gb': self.mem_total_gb,
                'history': list(self.mem_history),
            },
            'gpu': {
                'percent': self.gpu_percent,
                'name': self.gpu_name,
                'available': self.gpu_available,
                'history': list(self.gpu_history),
            },
            'npu': {
                'percent': self.npu_percent,
                'name': self.npu_name,
                'available': self.npu_available,
                'history': list(self.npu_history),
            },
        }


collector = MetricsCollector()


def metrics_loop():
    psutil.cpu_percent(interval=None)
    list(psutil.process_iter(['cpu_percent']))
    time.sleep(0.3)
    while True:
        try:
            collector.collect()
        except Exception as exc:
            print(f'Metrics error: {exc}')
        time.sleep(POLL_INTERVAL)


# ── Flask routes ───────────────────────────────────────────────────
@app.after_request
def add_cors(resp):
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    resp.headers['X-Frame-Options'] = 'ALLOWALL'
    return resp


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/metrics')
def api_metrics():
    return jsonify(collector.to_dict())


@app.route('/api/stream')
def api_stream():
    def generate():
        while True:
            data = json.dumps(collector.to_dict(), separators=(',', ':'))
            yield f'data: {data}\n\n'
            time.sleep(POLL_INTERVAL)
    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


def _resolve_pids(pid_pct_list):
    result = []
    for pid, pct in pid_pct_list:
        try:
            name = psutil.Process(pid).name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            name = f'PID {pid}'
        result.append({'name': name, 'pid': pid, 'percent': pct})
    return result


def _top_cpu(n=5):
    procs = []
    for p in psutil.process_iter(['pid', 'name', 'cpu_percent']):
        try:
            raw = p.info['cpu_percent'] or 0
            pct = raw / _CPU_COUNT
            if pct > 0.1:
                procs.append({'name': p.info['name'], 'pid': p.info['pid'],
                              'percent': round(pct, 1)})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    procs.sort(key=lambda x: x['percent'], reverse=True)
    return procs[:n]


def _top_memory(n=5):
    procs = []
    for p in psutil.process_iter(['pid', 'name', 'memory_percent']):
        try:
            pct = p.info['memory_percent'] or 0
            if pct > 0.1:
                procs.append({'name': p.info['name'], 'pid': p.info['pid'],
                              'percent': round(pct, 1)})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    procs.sort(key=lambda x: x['percent'], reverse=True)
    return procs[:n]


@app.route('/api/top/<resource>')
def api_top(resource):
    if resource == 'cpu':
        return jsonify({'processes': _top_cpu()})
    if resource == 'memory':
        return jsonify({'processes': _top_memory()})
    if resource in ('gpu', 'npu') and collector._hw_thread:
        pids = collector._hw_thread.top_by_pid(resource)
        return jsonify({'processes': _resolve_pids(pids)})
    return jsonify({'processes': []})


@app.route('/api/hide', methods=['POST'])
def hide_window():
    if _window:
        _window.hide()
        with _lock:
            global _visible
            _visible = False
    return '', 204


# ── Win+M hotkey ───────────────────────────────────────────────────
WM_HOTKEY = 786
MOD_WIN = 8
MOD_CTRL = 2
MOD_SHIFT = 4
VK_M = 77


def hotkey_loop(window):
    global _visible
    user32 = ctypes.windll.user32
    user32.RegisterHotKey(None, 1, MOD_WIN, VK_M)
    user32.RegisterHotKey(None, 2, MOD_CTRL | MOD_SHIFT, VK_M)
    msg = ctypes.wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == WM_HOTKEY:
            with _lock:
                if _visible:
                    window.hide()
                    _visible = False
                else:
                    window.show()
                    _visible = True


# ── main ───────────────────────────────────────────────────────────
def main():
    t = threading.Thread(target=metrics_loop, daemon=True)
    t.start()

    if '--browser' in sys.argv:
        port = int(os.environ.get('PORT', 5555))
        print(f'PC Monitor → http://127.0.0.1:{port}')
        app.run(host='127.0.0.1', port=port, debug=False, threaded=True)
        return

    try:
        # Point to .NET 6 runtime (ContextMenu removed in .NET 8)
        dotnet6_dir = os.path.join(os.environ['LOCALAPPDATA'], 'dotnet6')
        if os.path.isdir(dotnet6_dir):
            os.environ['DOTNET_ROOT'] = dotnet6_dir
        import pythonnet
        from clr_loader import get_coreclr
        runtime_config = os.path.join(_BASE_DIR, 'pywebview.runtimeconfig.json')
        rt = get_coreclr(runtime_config=runtime_config)
        pythonnet.set_runtime(rt)
        import clr
        clr.AddReference('System.Windows.Forms')
        clr.AddReference('System.Drawing.Common')
        clr.AddReference('Microsoft.Win32.SystemEvents')
        clr.AddReference('System.Threading')
        import webview
    except ImportError:
        port = int(os.environ.get('PORT', 5555))
        print(f'pywebview not installed, falling back to browser mode')
        print(f'PC Monitor → http://127.0.0.1:{port}')
        app.run(host='127.0.0.1', port=port, debug=False, threaded=True)
        return

    global _window
    _window = webview.create_window(
        'PC Monitor',
        app,
        width=220,
        height=340,
        frameless=True,
        on_top=True,
        resizable=True,
        background_color='#100e1a',
    )

    hk = threading.Thread(target=hotkey_loop, args=(_window,), daemon=True)
    hk.start()

    print('PC Performance Monitor')
    print('  Win+M or Ctrl+Shift+M to show/hide · Alt+F4 to quit')
    print('  Drag anywhere to reposition')
    webview.start()


if __name__ == '__main__':
    main()
