$r = @{
    cpu_name = ''; gpu_name = ''; npu_name = ''
    gpu_luid = ''; npu_luid = ''
    npu_counter_path = ''
}

# CPU + GPU names
try { $r.cpu_name = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name } catch {}
try { $r.gpu_name = (Get-CimInstance Win32_VideoController | Select-Object -First 1).Name } catch {}

# Check for ComputeAccelerator device (Intel AI Boost, Qualcomm Hexagon, etc.)
try {
    $npu_dev = Get-PnpDevice -Class ComputeAccelerator -Status OK -ErrorAction Stop | Select-Object -First 1
    if ($npu_dev) { $r.npu_name = $npu_dev.FriendlyName }
} catch {}

# Discover LUIDs from GPU Engine counters
try {
    $samples = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples
    # Build a map: luid -> set of engine types
    $luidEngines = @{}
    foreach ($s in $samples) {
        if ($s.InstanceName -match 'luid_(?<luid>0x[0-9a-f]+_0x[0-9a-f]+).*engtype_(?<eng>\w+)') {
            $luid = $Matches['luid']
            $eng  = $Matches['eng']
            if (-not $luidEngines.ContainsKey($luid)) { $luidEngines[$luid] = [System.Collections.Generic.HashSet[string]]::new() }
            [void]$luidEngines[$luid].Add($eng)
        }
    }

    # GPU LUID = the one with the MOST engine types (has 3D + copy + videodecode etc.)
    $bestGpu = $null; $bestCount = 0
    foreach ($luid in $luidEngines.Keys) {
        $engines = $luidEngines[$luid]
        if (($engines.Contains('3d') -or $engines.Contains('graphics')) -and $engines.Count -gt $bestCount) {
            $bestGpu = $luid
            $bestCount = $engines.Count
        }
    }
    if ($bestGpu) { $r.gpu_luid = $bestGpu }

    # NPU LUID = different LUID with compute engine (not the GPU LUID)
    foreach ($luid in $luidEngines.Keys) {
        if ($luid -ne $r.gpu_luid -and $luidEngines[$luid].Contains('compute')) {
            # Skip WARP/software renderer — check if it ONLY has 3D (no video engines)
            # and a small engine count. Real NPU typically only has 'compute'.
            $engines = $luidEngines[$luid]
            if ($engines.Count -le 2) {
                $r.npu_luid = $luid
                break
            }
        }
    }
} catch {}

# Fallback: search for named NPU perf counter sets (Qualcomm, AMD)
if (-not $r.npu_luid) {
    $keywords = @('NPU', 'Neural', 'Hexagon', 'XDNA', 'AI Boost', 'Compute Device')
    foreach ($kw in $keywords) {
        $sets = Get-Counter -ListSet "*$kw*" -ErrorAction SilentlyContinue
        if ($sets) {
            $set = $sets[0]
            $utilPath = $set.Paths | Where-Object { $_ -match 'Utilization|Usage|Busy|Activity' } | Select-Object -First 1
            if (-not $utilPath -and $set.Paths.Count -gt 0) { $utilPath = $set.Paths[0] }
            if ($utilPath) {
                $r.npu_counter_path = $utilPath
                if (-not $r.npu_name) { $r.npu_name = $set.CounterSetName }
                break
            }
        }
    }
}

$r | ConvertTo-Json
