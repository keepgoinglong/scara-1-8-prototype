# fig8_rz.ps1 -- 底座 J2 + 升降 J3 画竖直面 8 字
#   base = A_b * sin(2*pi*fb*t)       (deg)
#   z    = z0 + A_z * sin(2*pi*fz*t)  (mm)
#   频率比 fz : fb = 2 : 1  -> 8 字形
param(
    [double]$Z0     = 90.0,   # 升降中点 mm
    [double]$AmpZ   = 30.0,   # 升降幅度 mm
    [double]$AmpB   = 60.0,   # 底座幅度 deg
    [double]$Fb     = 0.025,  # 底座频率 Hz
    [double]$Duration = 40.0,
    [double]$DT     = 0.5,
    [string]$Port   = 'COM12'
)

# ⚠ 历史脚本（2026-12-01 标弃用）：仅底座换算与现机一致；原 Z 轴 1600 步/mm 已与固件 800 冲突。
# 本文件已按固件统一为 800 步/mm、A 1500、V ≤4000（5 mm/s），仍建议优先用 scara_pickplace.py。
$ans = Read-Host "此脚本为历史演示工具，确认继续请输入 YES（否则直接回车退出）"
if ($ans -ne 'YES') { exit 0 }

$SPD_BASE = 9600.0 / 360.0     # 26.667 步/度
$SPMM_Z   = 800.0
$Fz = $Fb * 2.0

$sp = $null
for ($i = 1; $i -le 8; $i++) {
    try {
        $sp = New-Object System.IO.Ports.SerialPort $Port, 115200, 'None', 8, 'One'
        $sp.ReadTimeout = 150; $sp.WriteTimeout = 800; $sp.Open(); break
    } catch { Start-Sleep -Milliseconds 700 }
}
if (-not $sp -or -not $sp.IsOpen) { Write-Output "cannot open $Port"; exit 1 }
Start-Sleep -Milliseconds 500

function W($c) { try { $sp.DiscardInBuffer(); $sp.Write("$c`r`n") } catch { } }
function Probe {
    $sp.DiscardInBuffer(); $sp.Write("P`r`n"); Start-Sleep -Milliseconds 350
    $t = ''
    try { while ($sp.BytesToRead -gt 0) { $t += [char]$sp.ReadByte() } } catch { }
    return $t.Trim()
}
function WaitIdle([string]$key, [int]$tmo = 30000) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalMilliseconds -lt $tmo) {
        Start-Sleep -Milliseconds 200
        $s = Probe
        if ($s -match "$key=0\b") { return $true }
    }
    return $false
}

W "S";   Start-Sleep -Milliseconds 150
W "Z";   Start-Sleep -Milliseconds 150
W "E 1"; Start-Sleep -Milliseconds 150
W "MS 6"; Start-Sleep -Milliseconds 100
W "V 4000"; Start-Sleep -Milliseconds 100
W "A 1500"; Start-Sleep -Milliseconds 150
Write-Output ("init: " + (Probe))

# 抬到中点
$lift = [int][math]::Round($Z0 * $SPMM_Z)
W ("M3 " + $lift)
Write-Output ("lifting to z=$Z0 mm ($lift steps) ...")
[void](WaitIdle "T3" 60000)
Write-Output ("lifted: " + (Probe))

Write-Output "=== figure-8 (R + Z) start ==="
$n = [int]($Duration / $DT)
$prevB = 0.0
$prevZ = $Z0
$sw = [Diagnostics.Stopwatch]::StartNew()

for ($i = 0; $i -le $n; $i++) {
    $tt = $i * $DT
    $b  = $AmpB * [math]::Sin(2 * [math]::PI * $Fb * $tt)
    $z  = $Z0 + $AmpZ * [math]::Sin(2 * [math]::PI * $Fz * $tt)
    $dB = [int][math]::Round(($b - $prevB) * $SPD_BASE)
    $dZ = [int][math]::Round(($z - $prevZ) * $SPMM_Z)
    if ($dB -ne 0) { W ("M2 " + $dB) }
    if ($dZ -ne 0) { W ("M3 " + $dZ) }
    $prevB = $b; $prevZ = $z
    if ($i -gt 0 -and ($i % 8) -eq 0) {
        Write-Output ("  t={0,5:N1}s  base={1,7:N1}deg  z={2,6:N1}mm" -f $tt, $b, $z)
    }
    Start-Sleep -Milliseconds ([int]($DT * 1000) - 20)
}

Start-Sleep -Milliseconds 800
Write-Output ("end: " + (Probe))
Write-Output ("elapsed {0:N1}s" -f $sw.Elapsed.TotalSeconds)
$sp.Close()
$sp.Dispose()
