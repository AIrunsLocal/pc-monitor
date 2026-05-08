"""
PC Monitor — embed helper.

Usage:
  1. Copy this file into any Python project
  2. Call start_monitor() early in your app's startup
  3. The monitor server runs at http://127.0.0.1:5555

To embed in a web page, add before </body>:
  <script src="http://127.0.0.1:5555/static/flyout.js"></script>

Or use the iframe directly:
  <iframe src="http://127.0.0.1:5555" width="300" height="100%" style="border:none"></iframe>
"""

import subprocess
import atexit
import sys
import time
import urllib.request

_MONITOR_DIR = r"C:\Users\rohenr\pc-monitor"
_PYTHON = _MONITOR_DIR + r"\.venv\Scripts\python.exe"
_APP = _MONITOR_DIR + r"\app.py"
_proc = None


def start_monitor(port=5555, browser_mode=True):
    """Start the PC Monitor server in the background.

    Args:
        port: Port to run on (default 5555).
        browser_mode: If True, runs headless (no floating window).
                      If False, opens the pywebview floating widget.
    Returns:
        The base URL of the running monitor.
    """
    global _proc
    url = f"http://127.0.0.1:{port}"

    # Already running?
    try:
        urllib.request.urlopen(f"{url}/api/metrics", timeout=1)
        return url
    except Exception:
        pass

    cmd = [_PYTHON, _APP]
    if browser_mode:
        cmd.append("--browser")

    env = None
    if port != 5555:
        import os
        env = {**os.environ, "PORT": str(port)}

    _proc = subprocess.Popen(
        cmd, env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    atexit.register(stop_monitor)

    # Wait for server to be ready
    for _ in range(40):
        try:
            urllib.request.urlopen(f"{url}/api/metrics", timeout=1)
            return url
        except Exception:
            time.sleep(0.25)

    print(f"Warning: monitor may not be ready at {url}", file=sys.stderr)
    return url


def stop_monitor():
    """Stop the background monitor server."""
    global _proc
    if _proc:
        _proc.terminate()
        _proc = None


# ---- Quick-start: run this file directly to test ----
if __name__ == "__main__":
    url = start_monitor()
    print(f"PC Monitor running at {url}")
    print(f"Flyout: <script src=\"{url}/static/flyout.js\"></script>")
    print("Press Ctrl+C to stop")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_monitor()
