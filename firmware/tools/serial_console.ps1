# serial_console.ps1 —— STM32 单轴步进控制台（CH340 串口交互）
# 直接双击运行，或在 PowerShell 里： powershell -ExecutionPolicy Bypass -File 本文件
# 退出：输入 exit 或按 Ctrl+C

$ErrorActionPreference = 'SilentlyContinue'
$Baud = 115200

# 自动找 CH340 的端口
function Find-Port {
    $dev = Get-CimInstance Win32_PnPEntity | Where-Object { $_.DeviceID -match 'VID_1A86&PID_7523' }
    if ($dev -and $dev.Name -match '(COM\d+)') { return $Matches[1] }
    foreach ($p in [System.IO.Ports.SerialPort]::GetPortNames()) {
        if ($p -eq 'COM12') { return $p }
    }
    return $null
}

$port = Find-Port
if (-not $port) {
    Write-Host "找不到 CH340 串口，请确认已插好。" -ForegroundColor Red
    Read-Host "按回车退出"
    exit 1
}

$sp = $null
for ($i = 1; $i -le 10; $i++) {
    try {
        $sp = New-Object System.IO.Ports.SerialPort $port, $Baud, 'None', 8, 'One'
        $sp.ReadTimeout = 300
        $sp.WriteTimeout = 1000
        $sp.Open()
        break
    } catch {
        Start-Sleep -Milliseconds 700
    }
}
if (-not $sp -or -not $sp.IsOpen) {
    Write-Host "打开 $port 失败：$($_.Exception.Message)" -ForegroundColor Red
    Read-Host "按回车退出"
    exit 1
}

# 冲掉端口打开瞬间的毛刺字节
Start-Sleep -Milliseconds 200
$sp.DiscardInBuffer()
$sp.Write("`r`n")
Start-Sleep -Milliseconds 200
$sp.DiscardInBuffer()

Clear-Host
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  STM32 单轴步进控制台    端口 $port @ $Baud 8N1" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  ?          帮助" -ForegroundColor Gray
Write-Host "  E 1 / E 0  使能 / 失能" -ForegroundColor Gray
Write-Host "  V 200      连续转速 200 步/s（3200 步/圈）" -ForegroundColor Gray
Write-Host "  R 10       按转速 10 r/min 运行" -ForegroundColor Gray
Write-Host "  D 1 / D 0  正转 / 反转" -ForegroundColor Gray
Write-Host "  M 3200     走 3200 步（整圈）后停" -ForegroundColor Gray
Write-Host "  J 20       寸动 20 步" -ForegroundColor Gray
Write-Host "  S          停止（减速停）" -ForegroundColor Gray
Write-Host "  P          读状态" -ForegroundColor Gray
Write-Host "  Z          位置清零" -ForegroundColor Gray
Write-Host "  MS 6       TMC2209 1/16（3200 步/圈）" -ForegroundColor Cyan
Write-Host "  MS 0-5     DRV 细分：0=1/1 1=1/2 2=1/4 3=1/8 4=1/16 5=1/32" -ForegroundColor Gray
Write-Host "  SLP 1/0    DRV8825 睡眠脚（PA4）" -ForegroundColor Gray
Write-Host "  RST 1/0    DRV8825 复位脚（PA5）" -ForegroundColor Gray
Write-Host "  exit       退出" -ForegroundColor Gray
Write-Host "--------------------------------------------------" -ForegroundColor Cyan

# 发送并读回
function Send-Cmd([string]$c) {
    $sp.DiscardInBuffer()
    $sp.Write("$c`r`n")
    Start-Sleep -Milliseconds 120
    $resp = ''
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt 500) {
        try { $resp += [char]$sp.ReadByte() } catch { }
    }
    return $resp.Trim()
}

while ($true) {
    Write-Host ""
    $line = Read-Host "指令"
    if ($null -eq $line) { continue }
    $line = $line.Trim()
    if ($line -eq '') { continue }
    if ($line -eq 'exit' -or $line -eq 'quit') { break }

    $r = Send-Cmd $line
    if ($r) {
        foreach ($ln in ($r -split "`r?`n")) {
            if ($ln.Trim()) { Write-Host "  $($ln.Trim())" -ForegroundColor Green }
        }
    } else {
        Write-Host "  (无回传)" -ForegroundColor DarkYellow
    }
}

$sp.Close()
$sp.Dispose()
Write-Host "已断开。" -ForegroundColor Cyan
