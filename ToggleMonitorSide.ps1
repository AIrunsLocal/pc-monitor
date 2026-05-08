# PC Monitor Side-Switcher
# Ctrl+Alt+Right  ->  snap to right edge
# Ctrl+Alt+Left   ->  snap to left edge

Add-Type -AssemblyName System.Windows.Forms

$cs = @"
using System;
using System.Runtime.InteropServices;
using System.Diagnostics;

public class HotkeyHelper {
    [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);
    [DllImport("user32.dll")] public static extern bool UnregisterHotKey(IntPtr hWnd, int id);
    [DllImport("user32.dll")] public static extern bool GetMessage(out MSG lpMsg, IntPtr hWnd, uint wMsgFilterMin, uint wMsgFilterMax);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr hWnd, int X, int Y, int nWidth, int nHeight, bool bRepaint);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);

    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [StructLayout(LayoutKind.Sequential)]
    public struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam; public IntPtr lParam; public uint time; public int ptX; public int ptY; }

    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }

    public const uint MOD_CTRL = 0x0002;
    public const uint MOD_ALT  = 0x0001;
    public const uint MOD_NOREPEAT = 0x4000;
    public const uint VK_RIGHT = 0x27;
    public const uint VK_LEFT  = 0x25;
    public const int  WM_HOTKEY = 0x0312;

    public static IntPtr FindPCMonitorWindow() {
        IntPtr found = IntPtr.Zero;
        Process[] procs = Process.GetProcessesByName("PCMonitor");
        if (procs.Length == 0) return IntPtr.Zero;
        uint targetPid = (uint)procs[0].Id;

        EnumWindows(delegate(IntPtr hWnd, IntPtr param) {
            uint pid;
            GetWindowThreadProcessId(hWnd, out pid);
            if (pid == targetPid && IsWindowVisible(hWnd) && GetWindowTextLength(hWnd) > 0) {
                found = hWnd;
                return false;
            }
            return true;
        }, IntPtr.Zero);

        return found;
    }
}
"@

Add-Type -TypeDefinition $cs

$mods = [HotkeyHelper]::MOD_CTRL -bor [HotkeyHelper]::MOD_ALT -bor [HotkeyHelper]::MOD_NOREPEAT

# Clean up any stale registrations from a previous crash
[HotkeyHelper]::UnregisterHotKey([IntPtr]::Zero, 1) | Out-Null
[HotkeyHelper]::UnregisterHotKey([IntPtr]::Zero, 2) | Out-Null

$regR = [HotkeyHelper]::RegisterHotKey([IntPtr]::Zero, 1, $mods, [HotkeyHelper]::VK_RIGHT)
$regL = [HotkeyHelper]::RegisterHotKey([IntPtr]::Zero, 2, $mods, [HotkeyHelper]::VK_LEFT)

if (-not $regR) { Write-Host "  Failed: Ctrl+Alt+Right (another app may own it)" -ForegroundColor Red }
if (-not $regL) { Write-Host "  Failed: Ctrl+Alt+Left (another app may own it)" -ForegroundColor Red }

if (-not $regR -or -not $regL) {
    Write-Host "Tip: Close any other PC Monitor Side-Switcher windows, then retry." -ForegroundColor Yellow
    exit 1
}

Write-Host "PC Monitor Side-Switcher active" -ForegroundColor Cyan
Write-Host "  Ctrl+Alt+Right  ->  snap to RIGHT edge" -ForegroundColor Green
Write-Host "  Ctrl+Alt+Left   ->  snap to LEFT edge" -ForegroundColor Green
Write-Host "  Press Ctrl+C to stop." -ForegroundColor DarkGray

try {
    $msg = New-Object HotkeyHelper+MSG
    while ([HotkeyHelper]::GetMessage([ref]$msg, [IntPtr]::Zero, 0, 0)) {
        if ($msg.message -eq [HotkeyHelper]::WM_HOTKEY) {
            $hwnd = [HotkeyHelper]::FindPCMonitorWindow()
            if ($hwnd -eq [IntPtr]::Zero) {
                Write-Host "  PCMonitor not found" -ForegroundColor Yellow
                continue
            }

            $rect = New-Object HotkeyHelper+RECT
            [void][HotkeyHelper]::GetWindowRect($hwnd, [ref]$rect)
            $w = $rect.Right - $rect.Left
            $h = $rect.Bottom - $rect.Top
            $screen = [System.Windows.Forms.Screen]::FromHandle($hwnd)
            $area = $screen.WorkingArea
            $id = $msg.wParam.ToInt32()

            if ($id -eq 1) {
                $x = $area.Right - $w
                [void][HotkeyHelper]::MoveWindow($hwnd, $x, $rect.Top, $w, $h, $true)
                Write-Host "  Moved to RIGHT edge" -ForegroundColor Green
            }
            elseif ($id -eq 2) {
                $x = $area.Left
                [void][HotkeyHelper]::MoveWindow($hwnd, $x, $rect.Top, $w, $h, $true)
                Write-Host "  Moved to LEFT edge" -ForegroundColor Green
            }
        }
    }
}
finally {
    [void][HotkeyHelper]::UnregisterHotKey([IntPtr]::Zero, 1)
    [void][HotkeyHelper]::UnregisterHotKey([IntPtr]::Zero, 2)
    Write-Host "Hotkeys unregistered." -ForegroundColor DarkGray
}