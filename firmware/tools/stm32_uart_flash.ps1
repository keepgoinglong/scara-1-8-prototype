# stm32_uart_flash.ps1
# 通过 CH340 使用 STM32 内置串口 Bootloader(AN3155) 烧录 Intel HEX
# 用法:
#   .\stm32_uart_flash.ps1 -Hex <file.hex> -Port COM10            # 烧录
#   .\stm32_uart_flash.ps1 -Port COM10 -Probe                     # 只握手测试
# 前提: BOOT0 = 1，按一下复位键，让芯片进入 Bootloader

param(
    [string]$Hex = "",
    [string]$Port = "COM10",
    [int]$Baud = 115200,
    [int]$WaitSec = 12,
    [string]$Parity = 'Even',
        [switch]$Loopback,
[switch]$Probe
)

$ACK  = 0x79
$NACK = 0x1F

function Open-Port {
    $lastErr = $null
    for ($i = 1; $i -le 10; $i++) {
        try {
            $sp = New-Object System.IO.Ports.SerialPort $Port, $Baud, $Parity, 8, 'One'
            $sp.ReadTimeout  = 3000
            $sp.WriteTimeout = 3000
            $sp.Open()
            Start-Sleep -Milliseconds 60
            $sp.DiscardInBuffer()
            return $sp
        } catch {
            $lastErr = $_.Exception.Message
            if ($sp) { try { $sp.Dispose() } catch {} }
            Start-Sleep -Milliseconds 700      # CH340 释放句柄有延迟，重试
        }
    }
    throw "重试 10 次仍无法打开 $Port ：$lastErr"
}

function Get-Byte($sp) {
    try { return $sp.ReadByte() } catch { return -1 }
}

function Wait-Ack($sp, [string]$what) {
    $b = Get-Byte $sp
    if ($b -eq $ACK)  { return $true }
    if ($b -eq $NACK) { Write-Host "  [NACK] $what" -ForegroundColor Red; return $false }
    Write-Host ("  [超时/无应答 {0}] {1}" -f $b, $what) -ForegroundColor Red
    return $false
}

function Send-Byte($sp, [byte]$b) {
    $sp.Write([byte[]]@($b), 0, 1)
}

function Send-Arr($sp, [byte[]]$arr) {
    $sp.Write($arr, 0, $arr.Length)
}

function Xor-Of([byte[]]$arr) {
    $x = 0
    foreach ($b in $arr) { $x = $x -bxor $b }
    return [byte]$x
}

# ---------------- Intel HEX 解析 ----------------
function Parse-Hex([string]$path) {
    if (-not (Test-Path $path)) { throw "找不到文件: $path" }
    $mem  = @{}
    $max  = -1
    $base = 0
    foreach ($line in (Get-Content $path)) {
        $l = $line.Trim()
        if ($l.Length -lt 11 -or $l[0] -ne ':') { continue }
        $raw = @()
        for ($i = 1; $i -lt $l.Length; $i += 2) { $raw += [Convert]::ToByte($l.Substring($i, 2), 16) }
        $len  = [int]$raw[0]
        $addr = ([int]$raw[1] -shl 8) -bor [int]$raw[2]
        $type = [int]$raw[3]
        if ($type -eq 0) {
            for ($k = 0; $k -lt $len; $k++) { $mem[$base + $addr + $k] = $raw[4 + $k] }
            $last = $base + $addr + $len - 1
            if ($last -gt $max) { $max = $last }
        } elseif ($type -eq 1) {
            break
        } elseif ($type -eq 4) {
            $base = ((([int]$raw[4]) -shl 8) -bor [int]$raw[5]) -shl 16
        } elseif ($type -eq 2) {
            $base = ((([int]$raw[4]) -shl 8) -bor [int]$raw[5]) -shl 4
        }
    }
    $min = ($mem.Keys | Measure-Object -Minimum).Minimum
    return @{ Mem = $mem; Min = [int64]$min; Max = [int64]$max }
}

# ================= 主流程 =================
Write-Host "=== STM32 串口 Bootloader 烧录 ===" -ForegroundColor Cyan
Write-Host "端口 $Port @ $Baud 8$($Parity.Substring(0,1))1"

try { $sp = Open-Port } catch { Write-Host "打开串口失败: $($_.Exception.Message)" -ForegroundColor Red; exit 1 }

try {
    # 0) 自环测试：把 CH340 的 TXD 与 RXD 短接，应能原样收回
    if ($Loopback) {
        Write-Host "`n[0] 自环测试（请确认 CH340 的 TXD 与 RXD 已短接）"
        $sp.ReadTimeout = 800
        $okCnt = 0
        foreach ($v in 0x55, 0xAA, 0x0F, 0xF0) {
            $sp.DiscardInBuffer()
            $sp.Write([byte[]]@($v), 0, 1)
            Start-Sleep -Milliseconds 150
            try {
                $b = $sp.ReadByte()
                $mark = if ($b -eq $v) { "OK" } else { "不符" }
                if ($b -eq $v) { $okCnt++ }
                Write-Host ("  发送 0x{0:X2} -> 收到 0x{1:X2}  {2}" -f $v, $b, $mark)
            } catch { Write-Host ("  发送 0x{0:X2} -> 无回传" -f $v) }
        }
        if ($okCnt -ge 3) {
            Write-Host "`n自环通过：CH340 模块、驱动、USB 全部正常，问题在板子侧。" -ForegroundColor Green
            exit 0
        } else {
            Write-Host "`n自环失败：CH340 或接线有问题（检查 TX/RX 是否真的短接）。" -ForegroundColor Red
            exit 3
        }
    }

    # 1) 握手：0x7F -> ACK（持续轮询，给用户按复位的时间窗）
    Write-Host "`n[1] 握手 (0x7F)... 最多轮询 $WaitSec 秒，请在此期间按一下复位键"
    $sp.ReadTimeout = 300
    $deadline = (Get-Date).AddSeconds($WaitSec)
    $ok = $false
    $tries = 0
    while ((Get-Date) -lt $deadline) {
        $tries++
        $sp.DiscardInBuffer()
        Send-Byte $sp 0x7F
        $b = Get-Byte $sp
        if ($b -eq $ACK) { $ok = $true; break }
        Start-Sleep -Milliseconds 80
    }
    # 0x7F 只在复位后的瞬间有效；若 Bootloader 已初始化，用 Get(0x00) 探测
    if (-not $ok) {
        $sp.ReadTimeout = 500
        $sp.DiscardInBuffer()
        Send-Byte $sp 0x00
        if ((Get-Byte $sp) -eq $ACK) {
            $ok = $true
            Write-Host "  Bootloader 已处于命令模式（无需复位）" -ForegroundColor Green
            # 吃掉 Get 的应答数据，避免影响后续命令
            $gn = Get-Byte $sp
            [void](Get-Byte $sp)
            if ($gn -gt 0) { for ($i = 0; $i -lt $gn; $i++) { [void](Get-Byte $sp) } }
            [void](Get-Byte $sp)
        }
    }
    $sp.ReadTimeout = 2000
    if (-not $ok) {
        Write-Host ("  轮询 {0} 次，未收到 ACK(0x79)" -f $tries)
        Write-Host ""
        Write-Host "Bootloader 无应答，请检查：" -ForegroundColor Yellow
        Write-Host "  1. BOOT0 引脚对 3.3V 实测是否为高（3.3V），BOOT1(PB2) 是否为低"
        Write-Host "  2. CH340 的 TXD 接 PA10、RXD 接 PA9（必须交叉，不能 TX-TX）"
        Write-Host "  3. 板子是否通电（PWR 灯亮、3.3V 脚有 3.3V）"
        Write-Host "  4. 换波特率再试：-Baud 9600"
        exit 2
    }
    Start-Sleep -Milliseconds 120
    $sp.DiscardInBuffer()
    Write-Host ("  握手成功（第 {0} 次尝试）" -f $tries) -ForegroundColor Green

    if ($Probe) { Write-Host "`n握手成功，Bootloader 可用。" -ForegroundColor Green; exit 0 }

    # 2) Get 命令（读芯片信息）
    Write-Host "[2] 读取芯片信息..."
    Send-Byte $sp 0x00
    if (Wait-Ack $sp "Get") {
        $n = Get-Byte $sp
        $ver = Get-Byte $sp
        $cmds = @()
        if ($n -lt 0) { $n = 0 }
        for ($i = 0; $i -lt $n; $i++) {
            $b2 = Get-Byte $sp
            if ($b2 -lt 0) { break }
            $cmds += $b2
        }
        $ack2 = Get-Byte $sp
        $verMajor = ($ver -shr 4) -band 0x0F
        $verMinor = $ver -band 0x0F
        Write-Host ("  Bootloader 版本 V{0}.{1}，支持命令数 {2}" -f $verMajor, $verMinor, $cmds.Count)
    }

    # 3) 解析 HEX
    $h = Parse-Hex $Hex
    $start = [int64]$h.Min
    $end   = [int64]$h.Max
    $count = $h.Mem.Count
    Write-Host ("[3] HEX: 0x{0:X8} ~ 0x{1:X8}，共 {2} 字节" -f $start, $end, $count)

    # 4) 全片擦除 0x43
    Write-Host "[4] 全片擦除..."
    $sp.DiscardInBuffer()
    Send-Byte $sp 0x43
    if (-not (Wait-Ack $sp "Erase")) { throw "擦除命令被拒绝" }
    Send-Byte $sp 0xFF
    if (-not (Wait-Ack $sp "Erase 执行")) { throw "擦除失败" }
    Write-Host "  擦除完成" -ForegroundColor Green

    # 5) 分块写入
    Write-Host "[5] 写入 Flash..."
    $addr = $start
    $total = 0
    $bar = 0
    while ($addr -le $end) {
        $chunk = @()
        for ($i = 0; $i -lt 256; $i++) {
            $a = $addr + $i
            if ($h.Mem.ContainsKey($a)) { $chunk += [byte]$h.Mem[$a] }
            else { $chunk += [byte]0xFF }
        }
        # 跳过全 0xFF 块
        $allFF = $true
        foreach ($b in $chunk) { if ($b -ne 0xFF) { $allFF = $false; break } }
        if (-not $allFF) {
            $sp.DiscardInBuffer()
            Send-Byte $sp 0x31
            if (-not (Wait-Ack $sp "Write 命令")) { throw "写命令被拒绝 @0x$($addr.ToString('X8'))" }
            $a4 = @([byte]($addr -band 0xFF), [byte](($addr -shr 8) -band 0xFF),
                    [byte](($addr -shr 16) -band 0xFF), [byte](($addr -shr 24) -band 0xFF))
            Send-Arr $sp $a4
            Send-Byte $sp (Xor-Of $a4)
            if (-not (Wait-Ack $sp "地址")) { throw "地址被拒绝" }
            $nb = [byte]255
            $payload = New-Object byte[] ($chunk.Length + 2)
            $payload[0] = $nb
            for ($i = 0; $i -lt $chunk.Length; $i++) { $payload[$i + 1] = $chunk[$i] }
            $payload[$payload.Length - 1] = Xor-Of $payload[0..($payload.Length - 2)]
            Send-Arr $sp $payload
            if (-not (Wait-Ack $sp "数据")) { throw "数据写入失败 @0x$($addr.ToString('X8'))" }
            $total += $chunk.Length
        }
        $addr += 256
        $pct = [int](100 * ($addr - $start) / ($end - $start + 1))
        if ($pct -ge $bar + 10) {
            $bar = $pct
            Write-Host ("  {0,3}%  已写入 {1} 字节" -f $pct, $total)
        }
    }
    Write-Host ("  写入完成，共 {0} 字节" -f $total) -ForegroundColor Green

    # 6) 跳转到程序
    Write-Host "[6] 跳转到 0x08000000 执行..."
    Send-Byte $sp 0x21
    if (Wait-Ack $sp "Go") {
        $a4 = @([byte]0x00, [byte]0x00, [byte]0x00, [byte]0x08)
        Send-Arr $sp $a4
        Send-Byte $sp (Xor-Of $a4)
        Wait-Ack $sp "Go 执行" | Out-Null
        Write-Host "  已跳转（若 BOOT0 仍为 1，请拨回 0 再复位）" -ForegroundColor Green
    }

    Write-Host "`n=== 烧录成功 ===" -ForegroundColor Green
    Write-Host "把 BOOT0 拨回 0，按一下复位，程序即从 Flash 启动。"
}
finally {
    if ($sp -and $sp.IsOpen) { $sp.Close(); $sp.Dispose() }
}
