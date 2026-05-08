# TelemetrySidecar.ps1 - Extra telemetry HTTP server for PC Monitor
# Serves battery, thermal, NPU memory, process architecture data on port 5556
# Usage: powershell -ExecutionPolicy Bypass -File TelemetrySidecar.ps1
param([int]$Port = 5556)

# --- PE header reader for architecture detection ---
Add-Type @"
using System;
using System.IO;
public class PeHelper {
    public static ushort GetMachineType(string path) {
        try {
            using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite)) {
                var br = new BinaryReader(fs);
                if (br.ReadUInt16() != 0x5A4D) return 0;
                fs.Seek(0x3C, SeekOrigin.Begin);
                int peOff = br.ReadInt32();
                fs.Seek(peOff, SeekOrigin.Begin);
                if (br.ReadUInt32() != 0x00004550) return 0;
                return br.ReadUInt16();
            }
        } catch { return 0; }
    }
}
"@

# --- Discover NPU LUID ---
$npuLuid = ''
$gpuLuid = ''
try {
    $samples = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples
    $luidEngines = @{}
    foreach ($s in $samples) {
        if ($s.InstanceName -match 'luid_(?<luid>0x[0-9a-f]+_0x[0-9a-f]+).*engtype_(?<eng>\w+)') {
            $luid = $Matches['luid']; $eng = $Matches['eng']
            if (-not $luidEngines.ContainsKey($luid)) { $luidEngines[$luid] = [System.Collections.Generic.HashSet[string]]::new() }
            [void]$luidEngines[$luid].Add($eng)
        }
    }
    $bestCount = 0
    foreach ($luid in $luidEngines.Keys) {
        $engines = $luidEngines[$luid]
        if (($engines.Contains('3d') -or $engines.Contains('graphics')) -and $engines.Count -gt $bestCount) {
            $gpuLuid = $luid; $bestCount = $engines.Count
        }
    }
    foreach ($luid in $luidEngines.Keys) {
        if ($luid -ne $gpuLuid -and $luidEngines[$luid].Contains('compute') -and $luidEngines[$luid].Count -le 2) {
            $npuLuid = $luid; break
        }
    }
} catch {}

Write-Host "GPU LUID: $gpuLuid" -ForegroundColor DarkGray
Write-Host "NPU LUID: $npuLuid" -ForegroundColor DarkGray

# --- Architecture cache (path -> arch string) ---
$script:archPathCache = @{}
$script:archDataCache = $null
$script:archCacheTime = [DateTime]::MinValue

function Get-PeArch($path) {
    if (-not $path) { return 'unknown' }
    if ($script:archPathCache.ContainsKey($path)) { return $script:archPathCache[$path] }
    $m = [PeHelper]::GetMachineType($path)
    $arch = switch ($m) { 0x014C {'x86'} 0x8664 {'x64'} 0xAA64 {'Arm64'} default {'unknown'} }
    $script:archPathCache[$path] = $arch
    return $arch
}

function Get-ArchitectureData {
    $now = [DateTime]::Now
    if ($script:archDataCache -and ($now - $script:archCacheTime).TotalSeconds -lt 10) {
        return $script:archDataCache
    }

    $arm64 = 0; $x64Count = 0; $x86 = 0; $unk = 0
    $processArch = @{}
    $emulatedList = @()

    $procs = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Id -gt 4 }
    foreach ($p in $procs) {
        $path = $null
        try { $path = $p.MainModule.FileName } catch {}
        $arch = Get-PeArch $path
        switch ($arch) {
            'Arm64'   { $arm64++ }
            'x64'     { $x64Count++ }
            'x86'     { $x86++ }
            default   { $unk++ }
        }
        if (-not $processArch.ContainsKey($p.ProcessName)) {
            $processArch[$p.ProcessName] = $arch
        }
        if ($arch -eq 'x86' -or $arch -eq 'x64') {
            $emulatedList += @{ name = $p.ProcessName; arch = $arch; mem_mb = [math]::Round($p.WorkingSet64 / 1MB, 1) }
        }
    }

    # Deduplicate emulated list by name, keep highest memory
    $grouped = @{}
    foreach ($e in $emulatedList) {
        if (-not $grouped.ContainsKey($e.name) -or $e.mem_mb -gt $grouped[$e.name].mem_mb) {
            $grouped[$e.name] = $e
        }
    }
    $topEmulated = @($grouped.Values | Sort-Object { $_.mem_mb } -Descending | Select-Object -First 15)

    $result = @{
        arm64 = $arm64; x64 = $x64Count; x86 = $x86; unknown = $unk
        total = $arm64 + $x64Count + $x86 + $unk
        emulated_top = $topEmulated
        process_arch = $processArch
    }
    $script:archDataCache = $result
    $script:archCacheTime = $now
    return $result
}

function Get-Telemetry {
    $r = @{
        battery = @{ available = $false; percent = 0; charging = $false; estimated_minutes = -1 }
        thermal = @{ max_celsius = 0; zones = @() }
        npu_memory = @{ shared_mb = 0; committed_mb = 0 }
        npu_processes = @()
        architecture = @{}
    }

    # Battery
    try {
        $bat = Get-CimInstance Win32_Battery -ErrorAction Stop | Select-Object -First 1
        if ($bat) {
            $r.battery = @{
                available = $true
                percent = [int]$bat.EstimatedChargeRemaining
                charging = ($bat.BatteryStatus -eq 2)
                estimated_minutes = if ($bat.EstimatedRunTime -and $bat.EstimatedRunTime -lt 71582788) { [int]$bat.EstimatedRunTime } else { -1 }
            }
        }
    } catch {}

    # Thermal
    try {
        $tz = (Get-Counter '\Thermal Zone Information(*)\Temperature' -ErrorAction Stop).CounterSamples
        $maxC = 0
        $zones = @()
        foreach ($z in $tz) {
            $name = $z.InstanceName
            $raw = $z.CookedValue
            if ($raw -le 0) { continue }
            # Values > 1000 are tenths-of-Kelvin (standard); values < 1000 are Kelvin
            if ($raw -gt 1000) {
                $celsius = [math]::Round(($raw / 10) - 273.15, 1)
            } else {
                $celsius = [math]::Round($raw - 273.15, 1)
            }
            if ($celsius -gt 0 -and $celsius -lt 150) {
                $zones += @{ name = $name; celsius = $celsius }
                if ($celsius -gt $maxC) { $maxC = $celsius }
            }
        }
        $r.thermal = @{ max_celsius = $maxC; zones = $zones }
    } catch {}

    # NPU Memory
    if ($npuLuid) {
        try {
            $am = (Get-Counter '\GPU Adapter Memory(*)\*' -ErrorAction Stop).CounterSamples |
                  Where-Object { $_.InstanceName -like "*$npuLuid*" }
            foreach ($s in $am) {
                $counter = $s.Path.Split('\')[-1].ToLower()
                if ($counter -eq 'shared usage') { $r.npu_memory.shared_mb = [math]::Round($s.CookedValue / 1MB, 1) }
                elseif ($counter -eq 'total committed') { $r.npu_memory.committed_mb = [math]::Round($s.CookedValue / 1MB, 1) }
            }
        } catch {}

        # NPU per-process memory
        try {
            $pmem = (Get-Counter '\GPU Process Memory(*)\Total Committed' -ErrorAction Stop).CounterSamples
            $npuProcs = $pmem | Where-Object { $_.InstanceName -like "*$npuLuid*" -and $_.CookedValue -gt 0 }
            $grouped = @{}
            foreach ($item in $npuProcs) {
                if ($item.InstanceName -match 'pid_(\d+)') {
                    $procId = [int]$Matches[1]
                    $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
                    $name = if ($p) { $p.ProcessName } else { "PID_$procId" }
                    if (-not $grouped.ContainsKey($name)) { $grouped[$name] = 0 }
                    $grouped[$name] += $item.CookedValue
                }
            }
            $r.npu_processes = @($grouped.GetEnumerator() | Sort-Object Value -Descending | ForEach-Object {
                @{ name = $_.Key; committed_mb = [math]::Round($_.Value / 1MB, 1) }
            })
        } catch {}
    }

    # Architecture
    $r.architecture = Get-ArchitectureData

    return $r
}

# --- Telemetry cache (returns cached JSON bytes directly) ---
$script:telemetryJsonBytes = $null
$script:telemetryCacheTime = [DateTime]::MinValue
$script:telemetryCacheTtl = 2  # seconds

function Get-CachedTelemetryBytes {
    $now = [DateTime]::Now
    if ($script:telemetryJsonBytes -and ($now - $script:telemetryCacheTime).TotalSeconds -lt $script:telemetryCacheTtl) {
        return $script:telemetryJsonBytes
    }
    $data = Get-Telemetry
    $json = $data | ConvertTo-Json -Depth 5 -Compress
    $script:telemetryJsonBytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $script:telemetryCacheTime = $now
    return $script:telemetryJsonBytes
}

# --- Pre-warm telemetry cache so first HTTP request is fast ---
Write-Host "Pre-warming telemetry cache..." -ForegroundColor DarkGray
try { $null = Get-CachedTelemetryBytes } catch {}
Write-Host "Cache ready." -ForegroundColor DarkGray

# --- HTTP Server ---
$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:${Port}/")
try {
    $listener.Start()
} catch {
    Write-Host "Failed to start listener on port $Port. Is another instance running?" -ForegroundColor Red
    Write-Host "  $_" -ForegroundColor Yellow
    exit 1
}

Write-Host "" -ForegroundColor Cyan
Write-Host "Telemetry Sidecar active on http://localhost:$Port" -ForegroundColor Cyan
Write-Host "  GET /api/telemetry  - all telemetry data" -ForegroundColor Green
Write-Host "  GET /api/health     - health check" -ForegroundColor Green
Write-Host "  Press Ctrl+C to stop." -ForegroundColor DarkGray
Write-Host ""

try {
    while ($listener.IsListening) {
        $ctx = $listener.GetContext()
        $res = $ctx.Response

        $res.Headers.Add("Access-Control-Allow-Origin", "*")
        $res.Headers.Add("Access-Control-Allow-Methods", "GET, OPTIONS")
        $res.Headers.Add("Cache-Control", "no-cache")
        $res.Headers.Add("Connection", "close")
        $res.KeepAlive = $false

        if ($ctx.Request.HttpMethod -eq 'OPTIONS') {
            $res.StatusCode = 204
            $res.Close()
            continue
        }

        $path = $ctx.Request.Url.AbsolutePath
        $json = ''

        if ($path -eq '/api/telemetry') {
            $bytes = Get-CachedTelemetryBytes
            $res.ContentType = 'application/json; charset=utf-8'
            $res.ContentLength64 = $bytes.Length
            $res.OutputStream.Write($bytes, 0, $bytes.Length)
            $res.Close()
            continue
        }
        elseif ($path -eq '/api/health') {
            $json = '{"status":"ok"}'
        }
        else {
            $res.StatusCode = 404
            $json = '{"error":"not found"}'
        }

        $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
        $res.ContentType = 'application/json; charset=utf-8'
        $res.ContentLength64 = $bytes.Length
        $res.OutputStream.Write($bytes, 0, $bytes.Length)
        $res.Close()
    }
} finally {
    $listener.Stop()
    $listener.Close()
    Write-Host "Sidecar stopped." -ForegroundColor DarkGray
}
