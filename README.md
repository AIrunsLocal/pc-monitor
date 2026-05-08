# PC Monitor

A lightweight Python desktop overlay that displays real-time hardware telemetry (CPU, GPU, NPU, memory, thermals) on Windows. Uses native Performance Counters (PDH) for low-latency sampling.

> **Works on both x64 (Intel/AMD) and ARM64 (Snapdragon) devices — same code, same repo.**

![Windows](https://img.shields.io/badge/Windows-10%2F11-blue) ![Python](https://img.shields.io/badge/Python-3.10%2B-green) ![Architecture](https://img.shields.io/badge/Arch-x64%20%7C%20ARM64-orange)

## Features

- **Real-time metrics** — CPU %, GPU %, NPU %, RAM usage, thermal zones
- **Top processes** — Highest CPU/memory consumers with architecture tags (x64/ARM64/x86)
- **Hotkey toggle** — Win+M or Ctrl+Shift+M to show/hide
- **Always-on-top overlay** — Compact ~3×3 inch frameless widget
- **Browser fallback** — Works even without pywebview (opens in browser)
- **Telemetry sidecar** — Standalone PowerShell HTTP server for external integrations
- **PyInstaller packaging** — Bundle into a standalone `.exe`

---

## Quick Start (Any Architecture)

### Option 1: One-Click Setup

```powershell
git clone https://github.com/AIrunsLocal/pc-monitor.git
cd pc-monitor
.\setup.ps1
```

The script auto-detects your architecture, installs dependencies, and launches the app.

### Option 2: Manual Setup

```powershell
git clone https://github.com/AIrunsLocal/pc-monitor.git
cd pc-monitor
pip install -r requirements.txt
python app.py
```

That's it. The app auto-detects x64 vs ARM64 at runtime.

---

## Requirements

| Requirement | Details |
|-------------|---------|
| **OS** | Windows 10 (1809+) or Windows 11 |
| **Python** | 3.10 or newer ([download](https://python.org)) |
| **Processor** | x64 (Intel/AMD) or ARM64 (Snapdragon) |
| **.NET 6** | *ARM64 only* — needed for pywebview overlay. Without it the app runs in browser mode. ([download](https://dotnet.microsoft.com/download/dotnet/6.0)) |

## Usage

| Action | How |
|--------|-----|
| **Show/Hide** | Win+M or Ctrl+Shift+M |
| **Move** | Drag anywhere |
| **Quit** | Alt+F4 |
| **Browser mode** | `python app.py --browser` |

---

## Building a Standalone .exe

```powershell
pip install pyinstaller
pyinstaller pc_monitor.spec
```

Output: `dist/PCMonitor.exe` — a single portable executable, no Python needed to run it.

---

## Project Files

| File | Purpose |
|------|---------|
| `app.py` | Main Flask + pywebview app |
| `hw_counters.py` | PDH performance counter sampling |
| `requirements.txt` | Python dependencies |
| `setup.ps1` | One-click install + launch |
| `run.ps1` | Quick launch (after setup) |
| `discover.ps1` | Hardware/LUID discovery |
| `collect.ps1` | PowerShell polling collector |
| `TelemetrySidecar.ps1` | Standalone telemetry HTTP server |
| `ToggleMonitorSide.ps1` | Snap window left/right helper |
| `embed_monitor.py` | Embed helper for other apps |
| `pc_monitor.spec` | PyInstaller build spec |
| `start_hidden.vbs` | Launch without console window |
| `templates/` | HTML UI templates |
| `static/` | JS/CSS assets |

---

## Disclaimer

**On-Device AI Prototypes & Sample Code**

This repository contains prototypes, demos, and sample code that illustrate patterns for building on-device AI solutions. The content is provided for educational and demonstration purposes only to help developers explore ideas and implementation approaches.

This repository does not contain Microsoft products and is not a supported or production-ready offering.

Prototype & Sample Code Disclosure
---------------------------------
- All code and demos are experimental prototypes or samples.
- They may be incomplete, change without notice, or be removed at any time.
- The contents are provided "as-is," without warranties or guarantees of any kind.

No Product, Performance, or Business Claims
-------------------------------------------
- This repository makes no claims about performance, accuracy, productivity, efficiency, cost savings, reliability, or security.
- Any example outputs, screenshots, or logs are illustrative only and should not be interpreted as typical or expected results.

AI Output Variability
--------------------
- AI and machine-learning outputs may be non-deterministic, incomplete, or incorrect.
- Example outputs shown here are not guaranteed and may vary across runs, devices, or environments.

Responsible AI Considerations
-----------------------------
- These samples are intended to demonstrate technical patterns, not validated AI systems.
- Developers are responsible for evaluating fairness, reliability, privacy, accessibility, and safety before using similar approaches in real applications.
- Do not deploy AI solutions based on this code without appropriate testing, human oversight, and safeguards.

Data & Fictitious Content
------------------------
- Any names, data, or scenarios used in examples are fictitious and for illustration only.
- Do not use real personal, customer, or confidential data without proper authorization and protections.

Third-Party Components
----------------------
- The repository may reference third-party libraries or tools.
- Use of those components is subject to their respective licenses and terms.

No Support
----------
Microsoft does not provide support, SLAs, or warranties for the contents of this repository.

Summary
-------
By using this repository, you acknowledge that it contains illustrative prototypes and sample code only, not supported or production-ready software.



