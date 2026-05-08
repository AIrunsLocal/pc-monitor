"""
PC Monitor — portable embed script.

Copy this single file into any Python project to embed the
PC performance monitor as a background service.

Usage
-----
    from embed_monitor import monitor

    # Start the monitor (headless, no floating window)
    monitor.start()

    # ... your app code ...

    # The monitor auto-stops when your process exits.
    # Or stop it explicitly:
    monitor.stop()

Web integration
---------------
Once running, add to any HTML page:

  Flyout sidebar (slide-out panel, toggle with F9):
    <script src="http://127.0.0.1:5555/static/flyout.js"></script>

  Inline iframe:
    <iframe src="http://127.0.0.1:5555"
            style="border:none; width:220px; height:340px"></iframe>

  Raw JSON API:
    fetch("http://127.0.0.1:5555/api/metrics").then(r => r.json())

Configuration
-------------
Set these *before* the <script> tag for the flyout:

    window.PC_MONITOR_URL   = "http://127.0.0.1:5555";
    window.PC_MONITOR_SIDE  = "right";   // or "left"
    window.PC_MONITOR_KEY   = "F9";      // toggle hotkey
    window.PC_MONITOR_WIDTH = 300;       // sidebar width in px
"""

import os
import sys
import atexit
import subprocess
import time
import urllib.request

# ---- Resolve the monitor installation directory ----
# Default: look for pc-monitor next to this script, then fall back to
# the well-known install location.  Override with the MONITOR_DIR env var.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SEARCH_PATHS = [
    os.environ.get("PC_MONITOR_DIR", ""),
    os.path.join(_SCRIPT_DIR, "pc-monitor"),
    os.path.join(os.path.expanduser("~"), "pc-monitor"),
]


def _find_monitor_dir():
    for p in _SEARCH_PATHS:
        if p and os.path.isfile(os.path.join(p, "app.py")):
            return p
    return None


def _find_python(monitor_dir):
    venv = os.path.join(monitor_dir, ".venv", "Scripts", "python.exe")
    if os.path.isfile(venv):
        return venv
    venvw = os.path.join(monitor_dir, ".venv", "Scripts", "pythonw.exe")
    if os.path.isfile(venvw):
        return venvw
    return sys.executable  # fallback to current interpreter


class _Monitor:
    def __init__(self):
        self._proc = None
        self._url = None

    @property
    def url(self):
        return self._url

    @property
    def running(self):
        return self._proc is not None and self._proc.poll() is None

    def start(self, port=5555, floating=False, timeout=10):
        """Start the PC Monitor server in the background.

        Args:
            port:     TCP port (default 5555).
            floating: If True, open the pywebview desktop widget.
                      If False (default), run headless HTTP-only.
            timeout:  Seconds to wait for the server to become ready.

        Returns:
            The base URL, e.g. "http://127.0.0.1:5555"
        """
        self._url = f"http://127.0.0.1:{port}"

        # Already running?
        if self._is_alive():
            return self._url

        monitor_dir = _find_monitor_dir()
        if not monitor_dir:
            raise FileNotFoundError(
                "Cannot find pc-monitor directory.  Set the PC_MONITOR_DIR "
                "environment variable or place this script next to the "
                "pc-monitor folder."
            )

        python = _find_python(monitor_dir)
        app_py = os.path.join(monitor_dir, "app.py")

        cmd = [python, app_py]
        if not floating:
            cmd.append("--browser")

        env = os.environ.copy()
        if port != 5555:
            env["PORT"] = str(port)

        self._proc = subprocess.Popen(
            cmd,
            cwd=monitor_dir,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        atexit.register(self.stop)

        # Wait for the server to respond
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._is_alive():
                return self._url
            time.sleep(0.25)

        print(
            f"[pc-monitor] Warning: server may not be ready at {self._url}",
            file=sys.stderr,
        )
        return self._url

    def stop(self):
        """Terminate the background monitor server."""
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                pass
            self._proc = None

    def _is_alive(self):
        try:
            urllib.request.urlopen(f"{self._url}/api/metrics", timeout=1)
            return True
        except Exception:
            return False

    def __repr__(self):
        state = "running" if self.running else "stopped"
        return f"<PCMonitor {state} url={self._url}>"


# Module-level singleton — use `monitor.start()` / `monitor.stop()`
monitor = _Monitor()


# ---- CLI: run this file directly to test ----
if __name__ == "__main__":
    print("Starting PC Monitor...")
    url = monitor.start()
    print(f"Running at {url}")
    print("Press Ctrl+C to stop.")
    try:
        while monitor.running:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    monitor.stop()
    print("Stopped.")
