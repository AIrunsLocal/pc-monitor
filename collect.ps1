# collect.ps1 — persistent loop, streams JSON lines to stdout
# Arguments: -GpuLuid <luid> [-NpuLuid <luid>] [-NpuCounter <path>] [-IntervalMs <ms>]
param(
    [string]$GpuLuid,
    [string]$NpuLuid,
    [string]$NpuCounter,
    [int]$IntervalMs = 500
)

# Flush stdout after every write
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

while ($true) {
    $r = @{ gpu = 0; npu = 0; gpu_ok = $false; npu_ok = $false }

    try {
        $samples = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples

        if ($GpuLuid) {
            $gpu_samples = $samples | Where-Object { $_.InstanceName -match $GpuLuid }
            $r.gpu = [math]::Round([math]::Min(($gpu_samples | Measure-Object CookedValue -Sum).Sum, 100), 1)
        } else {
            $gpu_samples = $samples | Where-Object { $_.InstanceName -match 'engtype_(3D|Graphics)' }
            $r.gpu = [math]::Round([math]::Min(($gpu_samples | Measure-Object CookedValue -Sum).Sum, 100), 1)
        }
        $r.gpu_ok = $true

        if ($NpuLuid) {
            $npu_samples = $samples | Where-Object { $_.InstanceName -match $NpuLuid }
            $r.npu = [math]::Round([math]::Min(($npu_samples | Measure-Object CookedValue -Sum).Sum, 100), 1)
            $r.npu_ok = $true
        }
    } catch {}

    # Fallback: named NPU counter
    if (-not $r.npu_ok -and $NpuCounter) {
        try {
            $ns = (Get-Counter $NpuCounter -ErrorAction Stop).CounterSamples
            $r.npu = [math]::Round([math]::Min(($ns | Measure-Object CookedValue -Sum).Sum, 100), 1)
            $r.npu_ok = $true
        } catch {}
    }

    $json = $r | ConvertTo-Json -Compress
    [Console]::Out.WriteLine($json)
    [Console]::Out.Flush()

    Start-Sleep -Milliseconds $IntervalMs
}
