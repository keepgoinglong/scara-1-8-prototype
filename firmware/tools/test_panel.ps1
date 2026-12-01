# -*- coding: utf-8 -*-
# test_panel.ps1 -- SCARA 升降轴（J1 输出接丝杆电机）测试面板，含急停
# 依赖：COM 口上的固件（MS 6 / E / V / M / S / P / Z 指令）

# ⚠ 历史工具（2026-12-01）：与当前四轴固件协议不兼容（发 M<步数> 无轴号、解析旧 POS=），
# 动作按钮会回 ERR axis；STEP_PER_MM=1600 也与实机 800 不符。请使用 robot_panel.ps1。
$ans = Read-Host "此工具已过期且与现固件不兼容，确认继续请输入 YES（否则直接回车退出）"
if ($ans -ne 'YES') { exit 0 }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$script:sp = $null
$script:lastPos = 0
$script:posErr = 0
$STEP_PER_MM = 1600          # T8×2 导程 2mm，1/16 细分 → 1600 步/mm

# ---------------- 串口 ----------------
function Find-Ports {
    $list = @()
    $dev = Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue |
           Where-Object { $_.DeviceID -match 'VID_1A86&PID_7523' }
    if ($dev -and $dev.Name -match '(COM\d+)') { $list += $Matches[1] }
    foreach ($p in [System.IO.Ports.SerialPort]::GetPortNames()) {
        if ($list -notcontains $p) { $list += $p }
    }
    return $list
}

function Open-Port([string]$name) {
    if ($script:sp -and $script:sp.IsOpen) { $script:sp.Close(); $script:sp.Dispose() }
    for ($i = 1; $i -le 6; $i++) {
        try {
            $sp = New-Object System.IO.Ports.SerialPort $name, 115200, 'None', 8, 'One'
            $sp.ReadTimeout = 150
            $sp.WriteTimeout = 500
            $sp.Open()
            $script:sp = $sp
            Start-Sleep -Milliseconds 150
            $sp.DiscardInBuffer()
            $sp.Write("`r`n")
            Start-Sleep -Milliseconds 150
            $sp.DiscardInBuffer()
            return $true
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return $false
}

function Send-Cmd([string]$cmd) {
    if (-not ($script:sp -and $script:sp.IsOpen)) { return }
    try {
        $script:sp.Write("$cmd`r`n")
        Log "> $cmd"
    } catch { }
}

function Read-Lines {
    if (-not ($script:sp -and $script:sp.IsOpen)) { return @() }
    $buf = ''
    try {
        while ($script:sp.BytesToRead -gt 0) { $buf += [char]$script:sp.ReadByte() }
    } catch { }
    return ($buf -split "`r?`n" | Where-Object { $_.Trim() -ne '' })
}

function Log([string]$s) {
    $txtLog.AppendText(("{0}  {1}`r`n" -f (Get-Date -Format 'HH:mm:ss'), $s))
    $txtLog.SelectionStart = $txtLog.Text.Length
    $txtLog.ScrollToCaret()
}

# ---------------- 界面 ----------------
$f = New-Object System.Windows.Forms.Form
$f.Text = "SCARA 升降轴测试面板（含急停）"
$f.Size = New-Object System.Drawing.Size(640, 560)
$f.StartPosition = 'CenterScreen'
$f.BackColor = [System.Drawing.Color]::FromArgb(28, 30, 34)
$f.ForeColor = [System.Drawing.Color]::White
$f.Font = New-Object System.Drawing.Font("Microsoft YaHei", 10)

$lblPort = New-Object System.Windows.Forms.Label
$lblPort.Text = "串口"
$lblPort.Location = New-Object System.Drawing.Point(14, 16)
$lblPort.Size = New-Object System.Drawing.Size(40, 24)

$cbPort = New-Object System.Windows.Forms.ComboBox
$cbPort.Location = New-Object System.Drawing.Point(56, 13)
$cbPort.Size = New-Object System.Drawing.Size(110, 26)
$cbPort.DropDownStyle = 'DropDownList'

$btnConn = New-Object System.Windows.Forms.Button
$btnConn.Text = "连接"
$btnConn.Location = New-Object System.Drawing.Point(176, 12)
$btnConn.Size = New-Object System.Drawing.Size(80, 28)
$btnConn.BackColor = [System.Drawing.Color]::FromArgb(60, 120, 200)
$btnConn.ForeColor = [System.Drawing.Color]::White
$btnConn.FlatStyle = 'Flat'

$lblState = New-Object System.Windows.Forms.Label
$lblState.Text = "未连接"
$lblState.Location = New-Object System.Drawing.Point(270, 16)
$lblState.Size = New-Object System.Drawing.Size(350, 24)
$lblState.ForeColor = [System.Drawing.Color]::Gold

# 急停大按钮
$btnStop = New-Object System.Windows.Forms.Button
$btnStop.Text = "急  停"
$btnStop.Location = New-Object System.Drawing.Point(440, 50)
$btnStop.Size = New-Object System.Drawing.Size(170, 90)
$btnStop.BackColor = [System.Drawing.Color]::FromArgb(190, 30, 30)
$btnStop.ForeColor = [System.Drawing.Color]::White
$btnStop.Font = New-Object System.Drawing.Font("Microsoft YaHei", 18, [System.Drawing.FontStyle]::Bold)
$btnStop.FlatStyle = 'Flat'

# 位置显示
$lblPos = New-Object System.Windows.Forms.Label
$lblPos.Text = "位置  0.00 mm"
$lblPos.Location = New-Object System.Drawing.Point(20, 56)
$lblPos.Size = New-Object System.Drawing.Size(400, 40)
$lblPos.Font = New-Object System.Drawing.Font("Consolas", 20, [System.Drawing.FontStyle]::Bold)
$lblPos.ForeColor = [System.Drawing.Color]::FromArgb(120, 220, 255)

$lblSpeed = New-Object System.Windows.Forms.Label
$lblSpeed.Text = "状态  --"
$lblSpeed.Location = New-Object System.Drawing.Point(20, 100)
$lblSpeed.Size = New-Object System.Drawing.Size(400, 26)
$lblSpeed.ForeColor = [System.Drawing.Color]::LightGray

# 功能按钮
function New-Btn($text, $x, $y, $w, $h, $color) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $text
    $b.Location = New-Object System.Drawing.Point -ArgumentList $x, $y
    $b.Size = New-Object System.Drawing.Size -ArgumentList $w, $h
    $b.BackColor = $color
    $b.ForeColor = [System.Drawing.Color]::White
    $b.FlatStyle = 'Flat'
    $b.Font = New-Object System.Drawing.Font("Microsoft YaHei", 11)
    return $b
}

$cBlue = [System.Drawing.Color]::FromArgb(50, 90, 160)
$cGreen = [System.Drawing.Color]::FromArgb(40, 130, 80)
$cGray = [System.Drawing.Color]::FromArgb(70, 74, 82)

$btnUp20 = New-Btn "上升 20 mm" 20 150 190 54 $cBlue
$btnDn20 = New-Btn "下降 20 mm" 220 150 190 54 $cBlue
$btnUp5 = New-Btn "上升 5 mm"  20 214 190 54 $cGreen
$btnDn5 = New-Btn "下降 5 mm"  220 214 190 54 $cGreen
$btnJog1 = New-Btn "点动 1 mm" 20 278 190 54 $cGray

$btnEnable = New-Btn "使能 (E1)" 220 278 92 54 $cGray
$btnDisable = New-Btn "失能 (E0)" 318 278 92 54 $cGray
$btnZero = New-Btn "设为零点" 20 342 190 54 $cGray

# 速度选择
$lblV = New-Object System.Windows.Forms.Label
$lblV.Text = "速度"
$lblV.Location = New-Object System.Drawing.Point(230, 352)
$lblV.Size = New-Object System.Drawing.Size(44, 24)

$cbSpeed = New-Object System.Windows.Forms.ComboBox
$cbSpeed.Location = New-Object System.Drawing.Point(276, 348)
$cbSpeed.Size = New-Object System.Drawing.Size(134, 28)
$cbSpeed.DropDownStyle = 'DropDownList'
[void]$cbSpeed.Items.Add("100 步/s (慢)")
[void]$cbSpeed.Items.Add("500 步/s")
[void]$cbSpeed.Items.Add("1500 步/s")
[void]$cbSpeed.Items.Add("3000 步/s (快)")
$cbSpeed.SelectedIndex = 1

$txtLog = New-Object System.Windows.Forms.TextBox
$txtLog.Location = New-Object System.Drawing.Point(20, 406)
$txtLog.Size = New-Object System.Drawing.Size(590, 100)
$txtLog.Multiline = $true
$txtLog.ScrollBars = 'Vertical'
$txtLog.BackColor = [System.Drawing.Color]::FromArgb(18, 19, 22)
$txtLog.ForeColor = [System.Drawing.Color]::FromArgb(140, 220, 140)
$txtLog.Font = New-Object System.Drawing.Font("Consolas", 9)
$txtLog.ReadOnly = $true

$f.Controls.AddRange(@($lblPort, $cbPort, $btnConn, $lblState, $btnStop,
                     $lblPos, $lblSpeed, $btnUp20, $btnDn20, $btnUp5, $btnDn5,
                     $btnJog1, $btnEnable, $btnDisable, $btnZero, $lblV, $cbSpeed, $txtLog))

# ---------------- 动作 ----------------
$btnConn.Add_Click({
    if ($script:sp -and $script:sp.IsOpen) {
        $script:sp.Close(); $script:sp.Dispose(); $script:sp = $null
        $btnConn.Text = "连接"; $lblState.Text = "已断开"
        return
    }
    $p = $cbPort.SelectedItem
    if (-not $p) { [System.Windows.Forms.MessageBox]::Show("请先选择串口"); return }
    if (Open-Port $p) {
        $btnConn.Text = "断开"
        $lblState.Text = "已连接 $p"
        Log "已连接 $p"
        Send-Cmd "MS 6"
        Start-Sleep -Milliseconds 120
        Send-Cmd "A 20000"
    } else {
        [System.Windows.Forms.MessageBox]::Show("打开 $p 失败")
    }
})

$btnStop.Add_Click({
    Send-Cmd "S"
    Start-Sleep -Milliseconds 40
    Send-Cmd "E 0"
    Log "*** 急停：已停止并失能 ***"
})

$btnEnable.Add_Click({ Send-Cmd "E 1" })
$btnDisable.Add_Click({ Send-Cmd "S"; Send-Cmd "E 0" })
$btnZero.Add_Click({ Send-Cmd "Z"; Log "位置已清零" })

function Move-Mm([double]$mm) {
    $steps = [int][math]::Round($mm * $STEP_PER_MM)
    if ($steps -ge 0) { Send-Cmd ("M " + $steps) } else { Send-Cmd ("M " + $steps) }
    Log ("移动 {0} mm ({1} 步)" -f $mm, $steps)
}

$btnUp20.Add_Click({ Move-Mm 20 })
$btnDn20.Add_Click({ Move-Mm -20 })
$btnUp5.Add_Click({ Move-Mm 5 })
$btnDn5.Add_Click({ Move-Mm -5 })
$btnJog1.Add_Click({ Move-Mm 1 })

$cbSpeed.Add_SelectedIndexChanged({
    $v = @(100, 500, 1500, 3000)[$cbSpeed.SelectedIndex]
    Send-Cmd ("V " + $v)
    Log ("速度设为 $v 步/s")
})

# 定时刷新状态
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 250
$timer.Add_Tick({
    if (-not ($script:sp -and $script:sp.IsOpen)) { return }
    foreach ($ln in (Read-Lines)) {
        if ($ln -match 'POS=(-?\d+)') {
            $pos = [int]$Matches[1]
            $script:lastPos = $pos
            $mm = $pos / $STEP_PER_MM
            $lblPos.Text = ("位置  {0,8:N2} mm" -f $mm)
            if ($ln -match 'SPD=(\d+)') { $spd = $Matches[1] } else { $spd = '0' }
            if ($ln -match 'EN=(\d)') { $en = $Matches[1] } else { $en = '0' }
            if ($ln -match 'TODO=(-?\d+)') { $todo = $Matches[1] } else { $todo = '0' }
            $st = "速度 $spd 步/s   使能 " + $(if ($en -eq '1') { "开" } else { "关" }) + "   剩余 $todo 步"
            if ($spd -eq '0' -and $todo -eq '0') { $st = $st + "   [停止]" }
            $lblSpeed.Text = "状态  " + $st
        } elseif ($ln -match '^ERR') {
            Log $ln
        }
    }
    try { $script:sp.Write("P`r`n") } catch { }
})
$timer.Start()

# ESC = 急停
$f.KeyPreview = $true
$f.Add_KeyDown({
    if ($_.KeyCode -eq 'Escape') {
        Send-Cmd "S"; Start-Sleep -Milliseconds 40; Send-Cmd "E 0"
        Log "*** ESC 急停 ***"
    }
})

# 初始化端口列表
foreach ($p in (Find-Ports)) { [void]$cbPort.Items.Add($p) }
if ($cbPort.Items.Count -gt 0) { $cbPort.SelectedIndex = 0 }

$f.Add_FormClosing({
    $timer.Stop()
    if ($script:sp -and $script:sp.IsOpen) { try { $script:sp.Close() } catch { } }
})

[void]$f.ShowDialog()
