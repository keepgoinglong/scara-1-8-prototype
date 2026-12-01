# fig8.ps1 -- 双轴联动画 8 字（底座 J2 + 大臂 J1）
param([double]$Duration = 40.0, [double]$AmpBase = 20.0, [double]$AmpArm = 15.0)

# ⚠ 历史脚本（2026-12-01 标弃用）：大臂仍按 11-24 旧标定 8.889 步/°（现机 2.222），
# 在现机上运行角度会是命令的 4 倍，可能超行程。请使用 robot_panel.ps1 或 scara_pickplace.py。
$ans = Read-Host "此脚本使用旧标定，确认继续请输入 YES（否则直接回车退出）"
if ($ans -ne 'YES') { exit 0 }

$port = 'COM12'
$sp = $null
for ($i = 1; $i -le 8; $i++) {
    try {
        $sp = New-Object System.IO.Ports.SerialPort $port, 115200, 'None', 8, 'One'
        $sp.ReadTimeout = 150
        $sp.WriteTimeout = 600
        $sp.Open()
        break
    } catch { Start-Sleep -Milliseconds 700 }
}
if (-not $sp -or -not $sp.IsOpen) { Write-Output "cannot open $port"; exit 1 }
Start-Sleep -Milliseconds 500

function W($c) { try { $sp.DiscardInBuffer(); $sp.Write("$c`r`n") } catch { } }
function Probe {
    $sp.DiscardInBuffer(); $sp.Write("P`r`n"); Start-Sleep -Milliseconds 350
    $t = ''
    try { while ($sp.BytesToRead -gt 0) { $t += [char]$sp.ReadByte() } } catch { }
    return $t.Trim()
}

W "S";  Start-Sleep -Milliseconds 150
W "Z";  Start-Sleep -Milliseconds 150
W "E 1"; Start-Sleep -Milliseconds 150
W "MS 6"; Start-Sleep -Milliseconds 100
W "V 2000"; Start-Sleep -Milliseconds 100
W "A 1500"; Start-Sleep -Milliseconds 150
Write-Output ("start: " + (Probe))

$SPD_BASE = 9600.0 / 360.0
$SPD_ARM  = 3200.0 / 360.0
$F_BASE = 0.1
$F_ARM  = 0.2
$DT = 0.25

$n = [int]($Duration / $DT)
$prev1 = 0.0
$prev2 = 0.0
$sw = [Diagnostics.Stopwatch]::StartNew()
Write-Output "=== figure-8 start ==="

for ($i = 0; $i -le $n; $i++) {
    $tt = $i * $DT
    $th1 = $AmpBase * [math]::Sin(2 * [math]::PI * $F_BASE * $tt)
    $th2 = $AmpArm  * [math]::Sin(2 * [math]::PI * $F_ARM  * $tt)
    $d1 = [int][math]::Round(($th1 - $prev1) * $SPD_BASE)
    $d2 = [int][math]::Round(($th2 - $prev2) * $SPD_ARM)
    if ($d1 -ne 0) { W ("M2 " + $d1) }
    if ($d2 -ne 0) { W ("M1 " + $d2) }
    $prev1 = $th1
    $prev2 = $th2
    if ($i -gt 0 -and ($i % 16) -eq 0) {
        Write-Output ("  t={0,5:N1}s  base={1,7:N1}deg  arm={2,7:N1}deg" -f $tt, $th1, $th2)
    }
    Start-Sleep -Milliseconds ([int]($DT * 1000) - 12)
}

Start-Sleep -Milliseconds 600
Write-Output ("end: " + (Probe))
Write-Output ("elapsed {0:N1}s" -f $sw.Elapsed.TotalSeconds)
$sp.Close()
$sp.Dispose()
