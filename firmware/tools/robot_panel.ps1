# robot_panel.ps1 -- SCARA 样机控制面板（4 轴 3R1P：θ1底座 / θ2大臂 / θ3小臂 / z升降）
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# ---------------- 机构与换算 ----------------
$L1 = 150.0; $L2 = 100.0
$SPD_TH1 = 9600.0/360.0     # 底座 26.667 步/度（3:1 同步带 × 1/16；待 M2 2400 实机复核）
$SPD_TH2 = 800.0/360.0      # 大臂 2.2222 步/度（1/4）
$SPD_TH3 = 800.0/360.0      # 小臂 2.2222 步/度（1/4）
$SPMM_Z  = 800.0      # 实测 1/8 细分
$LIM_TH1 = 2300.0/$SPD_TH1  # ±86.25°（固件 LIM_J2 = 2300 步）
$LIM_TH2 = 265.0/$SPD_TH2   # ±119.25°
$LIM_TH3 = 265.0/$SPD_TH3   # ±119.25°
$Z_MIN = 0.0; $Z_MAX = 174.0

$script:cur = @{ th1=0.0; th2=0.0; th3=0.0; z=0.0 }
$script:sp = $null
$script:aXy = 2000; $script:aZ = 4000   # 分轴加速度（步/s²）：J1/J2/J4 = Axy，J3 = Az
$script:todo = @(0,0,0,0)               # 各轴剩余步数（来自 K 指令 t1..t4，用于到位握手）
$script:kCount = 0
$script:run = $false
# ---- 每轴速度上限（物理量），再乘以速度百分比 ----
$script:V_TH1 = 30.0     # 底座 °/s
$script:V_TH2 = 31.5     # 大臂 °/s
$script:V_TH3 = 31.5     # 小臂 °/s
$script:V_Z   = 10.0     # 升降 mm/s（拆掉限流器后实测 10 可行）
$script:pct   = 100      # 速度百分比 10~100
$script:prog = New-Object System.Collections.ArrayList

function D2R($d) { return $d * [math]::PI / 180.0 }
function R2D($r) { return $r * 180.0 / [math]::PI }
function Clamp($v, $lo, $hi) { if ($v -lt $lo) { return $lo } elseif ($v -gt $hi) { return $hi } else { return $v } }

function Send-Cmd([string]$cmd) {
    if (-not ($script:sp -and $script:sp.IsOpen)) { return }
    try { $script:sp.Write("$cmd`r`n"); Log "> $cmd" } catch { }
}
function Log([string]$s) {
    $txtLog.AppendText(("{0}  {1}`r`n" -f (Get-Date -Format 'HH:mm:ss'), $s))
    $txtLog.SelectionStart = $txtLog.Text.Length
    $txtLog.ScrollToCaret()
}
function Ports {
    $l = @()
    $devs = Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue |
            Where-Object { $_.DeviceID -match 'VID_1A86&PID_7523' }
    foreach ($d in $devs) { if ($d.Name -match '(COM\d+)') { $l += $Matches[1] } }
    if ($l.Count -eq 0) { foreach ($p in [System.IO.Ports.SerialPort]::GetPortNames()) { $l += $p } }
    return $l
}
function Do-Open($name) {
    if ($script:sp -and $script:sp.IsOpen) { $script:sp.Close(); $script:sp.Dispose(); $script:sp = $null }
    if (-not (([System.IO.Ports.SerialPort]::GetPortNames()) -contains $name)) { $script:errMsg = "端口不存在"; return $false }
    for ($i=1; $i -le 2; $i++) {
        try {
            $sp = New-Object System.IO.Ports.SerialPort $name, 115200, 'None', 8, 'One'
            $sp.ReadTimeout = 150; $sp.WriteTimeout = 500; $sp.Open()
            $script:sp = $sp
            Start-Sleep -Milliseconds 150; $sp.DiscardInBuffer()
            $sp.Write("`r`n"); Start-Sleep -Milliseconds 150; $sp.DiscardInBuffer()
            return $true
        } catch { $script:errMsg = $_.Exception.Message; Start-Sleep -Milliseconds 300 }
    }
    return $false
}

# ---------------- 界面 ----------------
$f = New-Object System.Windows.Forms.Form
$f.Text = "SCARA 样机控制面板（4轴：θ1底座 / θ2大臂 / θ3小臂 / z升降）"
$f.Size = New-Object System.Drawing.Size(1360, 980)
$f.StartPosition = 'CenterScreen'
$f.BackColor = [System.Drawing.Color]::FromArgb(26,28,32)
$f.ForeColor = [System.Drawing.Color]::White
$f.Font = New-Object System.Drawing.Font("Microsoft YaHei", 9.5)

$blue=[System.Drawing.Color]::FromArgb(50,90,160); $green=[System.Drawing.Color]::FromArgb(40,140,80)
$gray=[System.Drawing.Color]::FromArgb(66,70,78);  $red=[System.Drawing.Color]::FromArgb(190,30,30)
$brown=[System.Drawing.Color]::FromArgb(130,95,45)

function MK($t,$x,$y,$w,$h,$c,$fs=10){
    $b=New-Object System.Windows.Forms.Button; $b.Text=$t
    $b.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $b.Size=New-Object System.Drawing.Size -ArgumentList $w,$h
    $b.BackColor=$c; $b.ForeColor=[System.Drawing.Color]::White; $b.FlatStyle='Flat'
    $b.Font=New-Object System.Drawing.Font("Microsoft YaHei",$fs); return $b }
function LB($t,$x,$y,$w,$h,$fs=9.5,$col=$null){
    $l=New-Object System.Windows.Forms.Label; $l.Text=$t
    $l.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $l.Size=New-Object System.Drawing.Size -ArgumentList $w,$h
    $l.Font=New-Object System.Drawing.Font("Microsoft YaHei",$fs)
    if($col){$l.ForeColor=$col}; return $l }
function TB($x,$y,$w,$t){
    $tb=New-Object System.Windows.Forms.TextBox
    $tb.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $tb.Size=New-Object System.Drawing.Size -ArgumentList $w,26; $tb.Text=$t
    $tb.BackColor=[System.Drawing.Color]::FromArgb(18,19,22); $tb.ForeColor=[System.Drawing.Color]::White
    return $tb }

$f.Controls.Add((LB "串口" 12 12 40 24))
$cbPort=New-Object System.Windows.Forms.ComboBox
$cbPort.Location=New-Object System.Drawing.Point -ArgumentList 54,10
$cbPort.Size=New-Object System.Drawing.Size -ArgumentList 100,26
$cbPort.DropDownStyle='DropDownList'; $f.Controls.Add($cbPort)
$btnConn=MK "连接" 162 8 70 30 $blue 10; $f.Controls.Add($btnConn)


$lblConn=LB "未连接" 250 16 240 24 10 ([System.Drawing.Color]::Gold); $f.Controls.Add($lblConn)
$btnStop=MK "急  停  (ESC)" 770 6 160 62 $red 13
$btnStop.Font=New-Object System.Drawing.Font("Microsoft YaHei",13,[System.Drawing.FontStyle]::Bold)
$f.Controls.Add($btnStop)

# 状态
$boxCur=New-Object System.Windows.Forms.GroupBox
$boxCur.Text="当前状态"; $boxCur.Location=New-Object System.Drawing.Point -ArgumentList 12,76
$boxCur.Size=New-Object System.Drawing.Size -ArgumentList 470,146
$boxCur.ForeColor=[System.Drawing.Color]::LightGray
$lblJ=LB "θ1 0.00°  θ2 0.00°  θ3 0.00°  z 0.0" 14 24 440 30 12 ([System.Drawing.Color]::FromArgb(120,220,255))
$lblC=LB "X 0.0   Y 0.0   R 0.0   Z 0.0 mm" 14 58 440 24 10 ([System.Drawing.Color]::LightGray)
$lblS=LB "就绪" 14 86 440 22 9.5 ([System.Drawing.Color]::Gray)
$boxCur.Controls.AddRange(@($lblJ,$lblC,$lblS)); $f.Controls.Add($boxCur)

# 目标
$boxT=New-Object System.Windows.Forms.GroupBox
$boxT.Text="目标（直角 x/y/z 或 关节 θ1/θ2/θ3/z）"
$boxT.Location=New-Object System.Drawing.Point -ArgumentList 494,76
$boxT.Size=New-Object System.Drawing.Size -ArgumentList 446,146
$boxT.ForeColor=[System.Drawing.Color]::LightGray
$boxT.Controls.Add((LB "X" 8 26 16 22));  $tbX=TB 26 24 66 "150"; $boxT.Controls.Add($tbX)
$boxT.Controls.Add((LB "Y" 98 26 16 22)); $tbY=TB 116 24 66 "0";  $boxT.Controls.Add($tbY)
$boxT.Controls.Add((LB "Z" 188 26 16 22));$tbZ=TB 206 24 66 "60";  $boxT.Controls.Add($tbZ)
$btnGo=MK "移到目标" 284 22 76 32 $green 9.5; $boxT.Controls.Add($btnGo)
$btnC2J=MK "直角→关节" 366 22 72 32 $gray 8.5; $boxT.Controls.Add($btnC2J)

$boxT.Controls.Add((LB "θ1" 8 64 22 22));  $tbA1=TB 32 62 54 "0"; $boxT.Controls.Add($tbA1)
$boxT.Controls.Add((LB "θ2" 92 64 22 22)); $tbA2=TB 116 62 54 "0";$boxT.Controls.Add($tbA2)
$boxT.Controls.Add((LB "θ3" 176 64 22 22));$tbA3=TB 200 62 54 "0";$boxT.Controls.Add($tbA3)
$boxT.Controls.Add((LB "z" 260 64 16 22)); $tbA4=TB 278 62 54 "60";$boxT.Controls.Add($tbA4)
$btnGoJ=MK "关节移动" 340 60 98 30 $blue 9.5; $boxT.Controls.Add($btnGoJ)

$boxT.Controls.Add((LB "速度%" 8 100 46 22)); $tbV=TB 56 98 40 "100"; $boxT.Controls.Add($tbV)
$boxT.Controls.Add((LB "A-XY" 100 100 36 22)); $tbAxy=TB 138 98 42 "2000"; $boxT.Controls.Add($tbAxy)
$boxT.Controls.Add((LB "A-Z" 184 100 28 22));  $tbAz=TB 214 98 42 "4000";  $boxT.Controls.Add($tbAz)
$btnSet=MK "应用" 262 96 50 28 $gray 9; $boxT.Controls.Add($btnSet)
$boxT.Controls.Add((LB "上限: 底座30°/s 大臂31.5°/s 小臂31.5°/s 升降10mm/s" 318 102 122 20 6.5 ([System.Drawing.Color]::Gray)))
$f.Controls.Add($boxT)

# 点动
$boxJog=New-Object System.Windows.Forms.GroupBox
$boxJog.Text="点动 / 寸动"
$boxJog.Location=New-Object System.Drawing.Point -ArgumentList 12,230
$boxJog.Size=New-Object System.Drawing.Size -ArgumentList 470,232
$boxJog.ForeColor=[System.Drawing.Color]::LightGray
$boxJog.Controls.Add((LB "步长" 10 26 40 22))
$cbStep=New-Object System.Windows.Forms.ComboBox
$cbStep.Location=New-Object System.Drawing.Point -ArgumentList 50,23
$cbStep.Size=New-Object System.Drawing.Size -ArgumentList 110,26
$cbStep.DropDownStyle='DropDownList'
foreach($s in @("0.5 mm / 0.5°","1 mm / 1°","2 mm / 2°","5 mm / 5°","10 mm / 10°")){[void]$cbStep.Items.Add($s)}
$cbStep.SelectedIndex=2; $boxJog.Controls.Add($cbStep)

$bT1p=MK "θ1 +" 176 20 70 36 $gray 10; $bT1m=MK "θ1 −" 176 104 70 36 $gray 10
$bT2m=MK "θ2 −" 94 62 70 36 $gray 10;  $bT2p=MK "θ2 +" 258 62 70 36 $gray 10
$bT3m=MK "θ3 −" 94 148 70 36 $gray 10; $bT3p=MK "θ3 +" 258 148 70 36 $gray 10
$bZp =MK "z + 升" 340 20 80 36 $blue 10; $bZm =MK "z − 降" 340 104 80 36 $blue 10
$bHome=MK "回零位" 340 148 80 36 $green 9.5
$bNow =MK "取当前点" 176 164 70 30 $gray 8.5
$boxJog.Controls.AddRange(@($bT1p,$bT1m,$bT2p,$bT2m,$bT3p,$bT3m,$bZp,$bZm,$bHome,$bNow))
$f.Controls.Add($boxJog)

# 轨迹
$boxP=New-Object System.Windows.Forms.GroupBox
$boxP.Text="轨迹编程（直角坐标，自动反解）"
$boxP.Location=New-Object System.Drawing.Point -ArgumentList 494,230
$boxP.Size=New-Object System.Drawing.Size -ArgumentList 446,232
$boxP.ForeColor=[System.Drawing.Color]::LightGray
$lstP=New-Object System.Windows.Forms.ListBox
$lstP.Location=New-Object System.Drawing.Point -ArgumentList 10,22
$lstP.Size=New-Object System.Drawing.Size -ArgumentList 214,196
$lstP.BackColor=[System.Drawing.Color]::FromArgb(18,19,22)
$lstP.ForeColor=[System.Drawing.Color]::FromArgb(140,220,140)
$lstP.Font=New-Object System.Drawing.Font("Consolas",9)
$bAdd =MK "加入当前点" 234 22 98 30 $gray 9
$b8   =MK "8 字形" 338 22 98 30 $gray 9
$bSq  =MK "方框 40" 234 58 98 30 $gray 9
$bCir =MK "圆 R40" 338 58 98 30 $gray 9
$bRun =MK "▶ 运行" 234 100 98 42 $green 11
$bDel =MK "删除选中" 338 100 98 42 $gray 9
$bClr =MK "清空" 234 152 98 36 $gray 9
$bCart=MK "打印坐标" 338 152 98 36 $gray 9
$boxP.Controls.AddRange(@($lstP,$bAdd,$b8,$bSq,$bCir,$bRun,$bDel,$bClr,$bCart))
$f.Controls.Add($boxP)

# ===== Z 位置：数字孪生显示 + 实测对齐 =====
$boxZ=New-Object System.Windows.Forms.GroupBox
$boxZ.Text="Z 升降位置（数字孪生 / 实测对齐）"
$boxZ.Location=New-Object System.Drawing.Point -ArgumentList 12,466
$boxZ.Size=New-Object System.Drawing.Size -ArgumentList 948,64
$boxZ.ForeColor=[System.Drawing.Color]::LightGray

$tbSlide=New-Object System.Windows.Forms.TrackBar
$tbSlide.Location=New-Object System.Drawing.Point -ArgumentList 12,16
$tbSlide.Size=New-Object System.Drawing.Size -ArgumentList 470,45
$tbSlide.Minimum=0; $tbSlide.Maximum=1740; $tbSlide.TickFrequency=200
$tbSlide.Enabled=$false          # 只显示，不可拖动
$boxZ.Controls.Add($tbSlide)

$lblZmm=LB "0.0 mm" 492 18 96 30 15 ([System.Drawing.Color]::FromArgb(120,220,255))
$boxZ.Controls.Add($lblZmm)

$boxZ.Controls.Add((LB "实测" 596 26 34 22))
$tbZmeas=TB 630 22 62 "0.0"; $boxZ.Controls.Add($tbZmeas)
$bZcal=MK "对齐固件" 698 18 80 32 ([System.Drawing.Color]::FromArgb(45,120,150)) 8.5; $boxZ.Controls.Add($bZcal)
$bZzero=MK "置零" 784 18 58 32 $brown 9; $boxZ.Controls.Add($bZzero)
$bZm01=MK "−0.1" 848 18 46 32 $gray 8.5; $boxZ.Controls.Add($bZm01)
$bZp01=MK "+0.1" 896 18 46 32 $gray 8.5; $boxZ.Controls.Add($bZp01)
$f.Controls.Add($boxZ)
# ===== 夹爪（舵机 TIM1_CH1/PA8）=====
$boxG=New-Object System.Windows.Forms.GroupBox
$boxG.Text="夹爪（舵机 PA8 / TIM1_CH1）"
$boxG.Location=New-Object System.Drawing.Point -ArgumentList 12,536
$boxG.Size=New-Object System.Drawing.Size -ArgumentList 948,58
$boxG.ForeColor=[System.Drawing.Color]::LightGray
$bGO=MK "展开 GO" 12 20 96 32 ([System.Drawing.Color]::FromArgb(45,120,150)) 10
$bGC=MK "收起 GC" 116 20 96 32 ([System.Drawing.Color]::FromArgb(150,90,45)) 10
$bGH=MK "中位 GH" 220 20 96 32 $gray 10
$boxG.Controls.AddRange(@($bGO,$bGC,$bGH))
$boxG.Controls.Add((LB "脉宽" 330 26 36 22))
$tbSvo=TB 368 22 64 "1650"; $boxG.Controls.Add($tbSvo)
$bW=MK "发脉宽" 440 20 80 32 $gray 9.5; $boxG.Controls.Add($bW)
$bSQ=MK "状态 Q" 528 20 80 32 $gray 9.5; $boxG.Controls.Add($bSQ)
$boxG.Controls.Add((LB "GO/GC/GH 平滑渐变 3µs/10ms；W 为瞬时跳变" 620 26 320 22 8.5 ([System.Drawing.Color]::Gray)))
$f.Controls.Add($boxG)
# ===== 3D 数字孪生 =====
$box3d=New-Object System.Windows.Forms.GroupBox
$box3d.Text="3D 数字孪生（等轴测）"
$box3d.Location=New-Object System.Drawing.Point -ArgumentList 958,76
$box3d.Size=New-Object System.Drawing.Size -ArgumentList 384,500
$box3d.ForeColor=[System.Drawing.Color]::LightGray
$pb3d=New-Object System.Windows.Forms.PictureBox
$pb3d.Location=New-Object System.Drawing.Point -ArgumentList 8,20
$pb3d.Size=New-Object System.Drawing.Size -ArgumentList 368,470
$pb3d.BackColor=[System.Drawing.Color]::FromArgb(15,16,19)
$box3d.Controls.Add($pb3d)
$f.Controls.Add($box3d)
$txtLog=New-Object System.Windows.Forms.TextBox
$txtLog.Location=New-Object System.Drawing.Point -ArgumentList 14,602
$txtLog.Size=New-Object System.Drawing.Size -ArgumentList 946,290
$txtLog.Multiline=$true; $txtLog.ScrollBars='Vertical'
$txtLog.BackColor=[System.Drawing.Color]::FromArgb(16,17,20)
$txtLog.ForeColor=[System.Drawing.Color]::FromArgb(140,220,140)
$txtLog.Font=New-Object System.Drawing.Font("Consolas",9)
$txtLog.ReadOnly=$true; $f.Controls.Add($txtLog)
$bGO.Add_Click({ Send-Cmd "GO"; Log "夹爪展开" })
$bGC.Add_Click({ Send-Cmd "GC"; Log "夹爪收起" })
$bGH.Add_Click({ Send-Cmd "GH"; Log "夹爪中位" })
$bW.Add_Click({ $u=[int]$tbSvo.Text; if($u -ge 500 -and $u -le 2500){ Send-Cmd ("W"+$u); Log ("脉宽 "+$u+" us") } else { Log "ERR 脉宽 500~2500" } })
$bSQ.Add_Click({ Send-Cmd "Q" })
# ---- Z 数字孪生 / 实测对齐 ----
$script:zUpd = $false
$bZcal.Add_Click({
    # 把固件位置计数对齐到你实测的 mm 值（不产生运动）
    $mm = [double]$tbZmeas.Text
    if($mm -lt 0){ $mm = 0 }
    if($mm -gt 174){ $mm = 174 }
    $steps = [int][math]::Round($mm * $SPMM_Z)
    Send-Cmd ("X3 " + $steps)
    Log ("对齐固件: Z = {0:N1} mm ({1} 步)" -f $mm, $steps)
})
$bZzero.Add_Click({
    Send-Cmd "X3 0"
    Log "Z 计数归零（物理位置不变，用作基准）"
})
$bZm01.Add_Click({ Send-Cmd "M3 -80"; Log "Z −0.1 mm" })
$bZp01.Add_Click({ Send-Cmd "M3 80";  Log "Z +0.1 mm" })
# ---------------- 运动学 ----------------
function GetR([double]$t2, [double]$t3) {
    [double]$rr = [double]$L1 * [math]::Cos((D2R $t2)) + [double]$L2 * [math]::Cos((D2R ($t2 + $t3)))
    return $rr
}
function FK([double]$t1, [double]$t2, [double]$t3) {
    [double]$rr = GetR $t2 $t3
    [double]$xx = $rr * [math]::Cos((D2R $t1))
    [double]$yy = $rr * [math]::Sin((D2R $t1))
    return @([double]$xx, [double]$yy, [double]$rr)
}
function IK2R([double]$r) {
    # 返回 @(θ2, θ3)，不可达返回 $null；优先弯肘解
    $c3 = ($r*$r - $L1*$L1 - $L2*$L2) / (2*$L1*$L2)
    if ($c3 -gt 1.0 -or $c3 -lt -1.0) { return $null }
    $t3a = -[math]::Acos($c3) * 180.0 / [math]::PI
    $t3b =  [math]::Acos($c3) * 180.0 / [math]::PI
    $best = $null; $bd = 1e9
    foreach ($t3 in @($t3a, $t3b)) {
        if ([math]::Abs($t3) -gt $LIM_TH3) { continue }
        $t2 = (R2D ([math]::Atan2(0.0, $r))) - (R2D ([math]::Atan2($L2*[math]::Sin((D2R $t3)), $L1 + $L2*[math]::Cos((D2R $t3)))))
        # 用 r>=0 的几何：θ2 = -atan2(L2 sinθ3, L1 + L2 cosθ3) （此时臂沿 +x）
        $t2 = -(R2D ([math]::Atan2($L2*[math]::Sin((D2R $t3)), $L1 + $L2*[math]::Cos((D2R $t3)))))
        if ([math]::Abs($t2) -gt $LIM_TH2) { continue }
        $d = [math]::Abs($t2 - $script:cur.th2) + [math]::Abs($t3 - $script:cur.th3)
        if ($d -lt $bd) { $bd = $d; $best = @($t2, $t3) }
    }
    return $best
}

# ---------------- 运动 ----------------
function MoveJoint([double]$t1, [double]$t2, [double]$t3, [double]$z) {
    $t1 = Clamp $t1 (-$LIM_TH1) $LIM_TH1
    $t2 = Clamp $t2 (-$LIM_TH2) $LIM_TH2
    $t3 = Clamp $t3 (-$LIM_TH3) $LIM_TH3
    $z  = Clamp $z $Z_MIN $Z_MAX
    $s1 = [int][math]::Round($t1*$SPD_TH1); $s2 = [int][math]::Round($t2*$SPD_TH2)
    $s3 = [int][math]::Round($t3*$SPD_TH3); $s4 = [int][math]::Round($z*$SPMM_Z)
    $c1 = [int][math]::Round($script:cur.th1*$SPD_TH1); $c2 = [int][math]::Round($script:cur.th2*$SPD_TH2)
    $c3 = [int][math]::Round($script:cur.th3*$SPD_TH3); $c4 = [int][math]::Round($script:cur.z*$SPMM_Z)
    $d1=$s1-$c1; $d2=$s2-$c2; $d3=$s3-$c3; $d4=$s4-$c4
    if ($d1 -eq 0 -and $d2 -eq 0 -and $d3 -eq 0 -and $d4 -eq 0) { Log "已在目标位置"; return }

    # 每轴物理速度上限（乘百分比）换算成 步/s
    $k = $script:pct / 100.0
    $cap1 = $script:V_TH1 * $SPD_TH1 * $k      # 底座 步/s
    $cap2 = $script:V_TH2 * $SPD_TH2 * $k      # 大臂
    $cap3 = $script:V_TH3 * $SPD_TH3 * $k      # 小臂
    $cap4 = $script:V_Z   * $SPMM_Z  * $k      # 升降

    # 按"各轴走完所需时间"取最长者作为统一时间 -> 时间协调，各轴同时到达
    $t1s = if([math]::Abs($d1) -gt 0){ [math]::Abs($d1)/$cap1 } else { 0.0 }
    $t2s = if([math]::Abs($d2) -gt 0){ [math]::Abs($d2)/$cap2 } else { 0.0 }
    $t3s = if([math]::Abs($d3) -gt 0){ [math]::Abs($d3)/$cap3 } else { 0.0 }
    $t4s = if([math]::Abs($d4) -gt 0){ [math]::Abs($d4)/$cap4 } else { 0.0 }
    $T = [math]::Max([math]::Max($t1s,$t2s), [math]::Max($t3s,$t4s))
    if ($T -lt 0.05) { $T = 0.05 }

    # 速度轴号按固件 M 轴号映射：d1→M2(V2)  d2→M1(V1)  d3→M4(V4)  d4→M3(V3)
    foreach ($pair in @(@(2,$d1,$cap1),@(1,$d2,$cap2),@(4,$d3,$cap3),@(3,$d4,$cap4))) {
        $v = 0
        if ([math]::Abs($pair[1]) -gt 0) {
            $v = [int][math]::Round([math]::Abs($pair[1]) / $T)
            if ($v -lt 20) { $v = 20 }
            if ($v -gt $pair[2]) { $v = [int][math]::Round($pair[2]) }
            if ($v -gt 15900) { $v = 15900 }
        }
        if ($v -gt 0) { Send-Cmd ("V" + $pair[0] + " " + $v) }
    }
    if ($d2 -ne 0) { Send-Cmd ("M1 " + $d2) }
    if ($d1 -ne 0) { Send-Cmd ("M2 " + $d1) }
    if ($d4 -ne 0) { Send-Cmd ("M3 " + $d4) }
    if ($d3 -ne 0) { Send-Cmd ("M4 " + $d3) }
    $script:cur.th1=$t1; $script:cur.th2=$t2; $script:cur.th3=$t3; $script:cur.z=$z
    Log ("θ1={0:N1} θ2={1:N1} θ3={2:N1} z={3:N1}  Δ=[{4},{5},{6},{7}]  预计 {8:N1}s" -f $t1,$t2,$t3,$z,$d1,$d2,$d3,$d4,$T)
}

function MoveCart([double]$x, [double]$y, [double]$z) {
    $r = [math]::Sqrt($x*$x + $y*$y)
    $t1 = R2D ([math]::Atan2($y, $x))
    $sol = IK2R $r
    if ($null -eq $sol) { Log ("ERR 目标不可达 r={0:N1}（工作半径 50~250）" -f $r); return }
    MoveJoint $t1 $sol[0] $sol[1] $z
}

# ---------------- 到位握手（非阻塞轮询 K 的 T1..T4） ----------------
function Wait-Motion([int]$timeoutMs = 15000) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $samples = 0
    $sawBusy = $false
    while ($sw.ElapsedMilliseconds -lt $timeoutMs) {
        Start-Sleep -Milliseconds 80
        [System.Windows.Forms.Application]::DoEvents()
        $samples++
        if ($script:todo[0] -ne 0 -or $script:todo[1] -ne 0 -or $script:todo[2] -ne 0 -or $script:todo[3] -ne 0) {
            $sawBusy = $true
            continue
        }
        if ($sawBusy) { return $true }          # 观察到运动 → 已回零
        if ($samples -ge 4) { return $true }    # 短行程在首轮 K 采样前已完成
    }
    Log "等待到位超时"
    return $false
}

# ---------------- 事件 ----------------
$btnConn.Add_Click({
    if ($script:sp -and $script:sp.IsOpen) {
        $script:sp.Close(); $script:sp.Dispose(); $script:sp=$null
        $btnConn.Text="连接"; $lblConn.Text="已断开"; return }
    $p=$cbPort.SelectedItem
    if(-not $p){ [System.Windows.Forms.MessageBox]::Show("未检测到 CH340 串口"); return }
    $btnConn.Text="连接中…"; $btnConn.Enabled=$false; [System.Windows.Forms.Application]::DoEvents()
    if(Do-Open $p){
        $btnConn.Enabled=$true; $btnConn.Text="断开"; $lblConn.Text="已连接 $p"; Log "已连接 $p"
        Send-Cmd "MS 6"; Start-Sleep -Milliseconds 120
        Send-Cmd ("A1 " + $script:aXy); Send-Cmd ("A2 " + $script:aXy)
        Send-Cmd ("A3 " + $script:aZ);  Send-Cmd ("A4 " + $script:aXy)
    } else {
        $btnConn.Enabled=$true; $btnConn.Text="连接"; Log ("打开失败: "+$script:errMsg)
        [System.Windows.Forms.MessageBox]::Show(("无法打开 {0}`r`n{1}" -f $p,$script:errMsg),"连接失败") }
})

$btnStop.Add_Click({ $script:run=$false; Send-Cmd "S"; Start-Sleep -Milliseconds 40; Send-Cmd "E 0"; Log "*** 急停 ***" })
$btnSet.Add_Click({
    $p=[int]$tbV.Text
    if($p -lt 10){$p=10}; if($p -gt 100){$p=100}
    $script:pct=$p
    $axy=[int]$tbAxy.Text
    if($axy -lt 100){$axy=100}; if($axy -gt 2000){$axy=2000}
    $az=[int]$tbAz.Text
    if($az -lt 100){$az=100}; if($az -gt 6000){$az=6000}
    $script:aXy=$axy; $script:aZ=$az
    Send-Cmd ("A1 "+$axy); Send-Cmd ("A2 "+$axy); Send-Cmd ("A4 "+$axy); Send-Cmd ("A3 "+$az)
    Log ("参数: 速度 {0}%  A-XY={1}  A-Z={2}（上限 底座30°/s 大臂31.5°/s 小臂31.5°/s 升降10mm/s）" -f $p,$axy,$az) })
$btnGo.Add_Click({ MoveCart ([double]$tbX.Text) ([double]$tbY.Text) ([double]$tbZ.Text) })
$btnGoJ.Add_Click({ MoveJoint ([double]$tbA1.Text) ([double]$tbA2.Text) ([double]$tbA3.Text) ([double]$tbA4.Text) })
$btnC2J.Add_Click({
    $x=[double]$tbX.Text; $y=[double]$tbY.Text; $r=[math]::Sqrt($x*$x+$y*$y)
    $tbA1.Text="{0:N2}" -f (R2D ([math]::Atan2($y,$x)))
    $sol = IK2R $r
    if($null -ne $sol){ $tbA2.Text="{0:N2}" -f $sol[0]; $tbA3.Text="{0:N2}" -f $sol[1]; $tbA4.Text=$tbZ.Text
        Log ("直角({0},{1}) -> θ1={2} θ2={3} θ3={4}" -f $x,$y,$tbA1.Text,$tbA2.Text,$tbA3.Text) }
    else { Log ("不可达 r={0:N1}" -f $r) } })

$step={ @(0.5,1,2,5,10)[$cbStep.SelectedIndex] }
$bT1p.Add_Click({$s=& $step; MoveJoint ($script:cur.th1+$s) $script:cur.th2 $script:cur.th3 $script:cur.z})
$bT1m.Add_Click({$s=& $step; MoveJoint ($script:cur.th1-$s) $script:cur.th2 $script:cur.th3 $script:cur.z})
$bT2p.Add_Click({$s=& $step; MoveJoint $script:cur.th1 ($script:cur.th2+$s) $script:cur.th3 $script:cur.z})
$bT2m.Add_Click({$s=& $step; MoveJoint $script:cur.th1 ($script:cur.th2-$s) $script:cur.th3 $script:cur.z})
$bT3p.Add_Click({$s=& $step; MoveJoint $script:cur.th1 $script:cur.th2 ($script:cur.th3+$s) $script:cur.z})
$bT3m.Add_Click({$s=& $step; MoveJoint $script:cur.th1 $script:cur.th2 ($script:cur.th3-$s) $script:cur.z})
$bZp.Add_Click({ $s=& $step; MoveJoint $script:cur.th1 $script:cur.th2 $script:cur.th3 ([math]::Min($Z_MAX,$script:cur.z+$s))})
$bZm.Add_Click({ $s=& $step; MoveJoint $script:cur.th1 $script:cur.th2 $script:cur.th3 ([math]::Max($Z_MIN,$script:cur.z-$s))})
$bHome.Add_Click({ MoveJoint 0 0 0 $script:cur.z; Log "θ1/θ2/θ3 回零" })
$bNow.Add_Click({
    $tbA1.Text="{0:N2}" -f $script:cur.th1; $tbA2.Text="{0:N2}" -f $script:cur.th2
    $tbA3.Text="{0:N2}" -f $script:cur.th3; $tbA4.Text="{0:N1}" -f $script:cur.z
    $p=FK $script:cur.th1 $script:cur.th2 $script:cur.th3
    $tbX.Text="{0:N1}" -f $p[0]; $tbY.Text="{0:N1}" -f $p[1]; $tbZ.Text="{0:N1}" -f $script:cur.z
    Log "已填入当前位姿" })

$addPt={ param($x,$y,$z) [void]$lstP.Items.Add(("X {0,7:N1}  Y {1,7:N1}  Z {2,6:N1}" -f $x,$y,$z))
         [void]$script:prog.Add(@($x,$y,$z)) }
$bAdd.Add_Click({ & $addPt $script:cur.th1 $script:cur.th2 $script:cur.th3 | Out-Null
    $p=FK $script:cur.th1 $script:cur.th2 $script:cur.th3
    [void]$lstP.Items.RemoveAt($lstP.Items.Count-1); [void]$script:prog.RemoveAt($script:prog.Count-1)
    & $addPt $p[0] $p[1] $script:cur.z; Log "已加入当前点" })
$b8.Add_Click({
    $x0=[double]$tbX.Text; $y0=[double]$tbY.Text; $z0=[double]$tbZ.Text
    for($i=0;$i -lt 24;$i++){
        $t=$i/24.0
        $px=$x0 + 60*[math]::Sin(2*[math]::PI*$t)
        $py=$y0 + 40*[math]::Sin(2*[math]::PI*2*$t)
        & $addPt $px $py $z0
    }
    Log "已生成 8 字轨迹 24 点" })
$bSq.Add_Click({
    $x0=[double]$tbX.Text; $y0=[double]$tbY.Text; $z0=[double]$tbZ.Text
    foreach($q in @(@($x0,$y0),@($x0,($y0+40)),@(($x0-40),($y0+40)),@(($x0-40),$y0),@($x0,$y0))){
        & $addPt $q[0] $q[1] $z0 }
    Log "已生成方框轨迹 5 点" })
$bCir.Add_Click({
    $x0=[double]$tbX.Text; $y0=[double]$tbY.Text; $z0=[double]$tbZ.Text
    for($a=0;$a -lt 360;$a+=30){
        & $addPt ($x0+40*[math]::Cos((D2R $a))) ($y0+40*[math]::Sin((D2R $a))) $z0 }
    Log "已生成圆轨迹 12 点" })
$bDel.Add_Click({ if($lstP.SelectedIndex -ge 0){ $i=$lstP.SelectedIndex; $lstP.Items.RemoveAt($i); $script:prog.RemoveAt($i) } })
$bClr.Add_Click({ $lstP.Items.Clear(); $script:prog.Clear(); Log "轨迹已清空" })
$bCart.Add_Click({
    Log "--- 轨迹点的关节解 ---"
    foreach($p in $script:prog){
        $r=[math]::Sqrt($p[0]*$p[0]+$p[1]*$p[1])
        $t1=R2D ([math]::Atan2($p[1],$p[0])); $sol=IK2R $r
        if($null -ne $sol){ Log ("({0:N0},{1:N0}) -> θ1={2:N1} θ2={3:N1} θ3={4:N1}" -f $p[0],$p[1],$t1,$sol[0],$sol[1]) }
        else { Log ("({0:N0},{1:N0}) 不可达" -f $p[0],$p[1]) } } })
$bRun.Add_Click({
    if($script:prog.Count -eq 0){ Log "轨迹为空"; return }
    $script:run=$true; Log ("=== 运行 {0} 点（到位握手，无固定延时） ===" -f $script:prog.Count)
    foreach($p in $script:prog){
        if(-not $script:run){ Log "中止"; break }
        MoveCart $p[0] $p[1] $p[2]
        if(-not (Wait-Motion 20000)){ Log "中止（等待到位超时）"; break }
    }
    $script:run=$false; Log "=== 结束 ===" })

# ===== 3D 绘制 =====
$script:lastPose=''
function Draw3D([double]$t1,[double]$t2,[double]$t3,[double]$z){
    $w=$pb3d.Width; $h=$pb3d.Height
    if($w -le 10 -or $h -le 10){ return }
    $bmp=New-Object System.Drawing.Bitmap $w,$h
    $g=[System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode=[System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.Clear([System.Drawing.Color]::FromArgb(15,16,19))

    $S=1.25
    $cx=$w*0.5; $cy=$h*0.80
    # 等轴测投影
    $proj = {
        param($x,$y,$zz)
        $sx = $cx + ($x - $y) * 0.866 * $S
        $sy = $cy + (($x + $y) * 0.5 - $zz) * $S
        return ,@([single]$sx,[single]$sy)
    }

    $penGrid = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(40,44,52)),1
    $penBase = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(90,95,110)),2
    $penCol  = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(150,150,160)),4
    $penArm1 = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(200,140,60)),6
    $penArm2 = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(60,150,190)),6
    $penTrace= New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(70,90,70)),1
    $fnt = New-Object System.Drawing.Font("Consolas",8)
    $fntT= New-Object System.Drawing.Font("Microsoft YaHei",8)
    $brW = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::White)
    $brG = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(140,220,140))

    # 地面网格
    for($i=-250;$i -le 250;$i+=50){
        $a=& $proj $i -250 0; $b=& $proj $i 250 0
        $g.DrawLine($penGrid,$a[0],$a[1],$b[0],$b[1])
        $a=& $proj -250 $i 0; $b=& $proj 250 $i 0
        $g.DrawLine($penGrid,$a[0],$a[1],$b[0],$b[1])
    }
    # 基座圆
    $base0 = & $proj 0 0 0
    $g.DrawEllipse($penBase, $base0[0]-70*$S, $base0[1]-40*$S, 140*$S, 80*$S)

    # 立柱（升降）
    $top = & $proj 0 0 $z
    $g.DrawLine($penCol, $base0[0],$base0[1], $top[0],$top[1])

    # 臂：r = L1cosθ2 + L2cos(θ2+θ3)，方向 θ1
    $r = $script:L1*[math]::Cos((D2R $t2)) + $script:L2*[math]::Cos((D2R ($t2+$t3)))
    $r1 = $script:L1*[math]::Cos((D2R $t2))
    $tipx = $r*[math]::Cos((D2R $t1)); $tipy = $r*[math]::Sin((D2R $t1))
    $elbx = $r1*[math]::Cos((D2R $t1)); $elby = $r1*[math]::Sin((D2R $t1))
    $e = & $proj $elbx $elby $z
    $tp = & $proj $tipx $tipy $z
    $g.DrawLine($penArm1, $top[0],$top[1], $e[0],$e[1])
    $g.DrawLine($penArm2, $e[0],$e[1], $tp[0],$tp[1])
    $g.FillEllipse($brW, $e[0]-4, $e[1]-4, 8, 8)
    # 末端标记
    $g.FillEllipse((New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(255,190,60))), $tp[0]-5, $tp[1]-5, 10, 10)

    # 文字
    $g.DrawString(("θ1 {0:N1}°" -f $t1), $fntT, $brG, 10, 10)
    $g.DrawString(("θ2 {0:N1}°" -f $t2), $fntT, $brG, 10, 30)
    $g.DrawString(("θ3 {0:N1}°" -f $t3), $fntT, $brG, 10, 50)
    $g.DrawString(("z  {0:N1} mm" -f $z), $fntT, $brG, 10, 70)
    $g.DrawString(("r  {0:N1} mm" -f $r), $fntT, $brG, 10, 90)
    $g.DrawString(("X  {0:N1}" -f $tipx), $fnt, $brG, 10, 116)
    $g.DrawString(("Y  {0:N1}" -f $tipy), $fnt, $brG, 10, 132)

    # 尺度条
    $g.DrawString("50mm", $fnt, $brG, $w-70, $h-24)
    $s1 = & $proj 0 0 0; $s2 = & $proj 50 0 0
    $g.DrawLine($penBase, $s1[0], $h-18, $s2[0], $h-18)

    $g.Dispose()
    if($pb3d.Image){ $pb3d.Image.Dispose() }
    $pb3d.Image = $bmp
}
# 状态刷新
$timer=New-Object System.Windows.Forms.Timer
$timer.Interval=100
$script:pending=0
$timer.Add_Tick({
    if(-not ($script:sp -and $script:sp.IsOpen)){ return }
    $buf=''
    try { while($script:sp.BytesToRead -gt 0){ $buf += [char]$script:sp.ReadByte() } } catch { }
    if($buf){
        foreach($ln in ($buf -split "`r?`n")){
            if($ln -match '^K (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (\d)'){
                $p1=[int]$Matches[1]; $p2=[int]$Matches[2]; $p3=[int]$Matches[3]; $p4=[int]$Matches[4]; $en=[int]$Matches[9]
                $script:todo=@([int]$Matches[5],[int]$Matches[6],[int]$Matches[7],[int]$Matches[8])
                $script:kCount++
                $t2=$p1/$SPD_TH2; $t1=$p2/$SPD_TH1; $z=$p3/$SPMM_Z; $t3=$p4/$SPD_TH3
                try { $p=FK $t1 $t2 $t3 } catch { $p=@(0.0,0.0,0.0) }
                $lblJ.Text=("θ1 {0,6:N1}°  θ2 {1,6:N1}°  θ3 {2,6:N1}°  z {3,6:N1}" -f $t1,$t2,$t3,$z)
                $lblC.Text=("X {0,7:N1}  Y {1,7:N1}  R {2,6:N1}  Z {3,6:N1} mm" -f $p[0],$p[1],$p[2],$z)
                $lblS.Text= if($en -eq 1){ "EN: 使能（硬件接地）" } else { "EN: 软件失能标志（硬件仍接地）" }
                $script:cur.th1=$t1; $script:cur.th2=$t2; $script:cur.th3=$t3; $script:cur.z=$z
                # 3D 数字孪生（姿态变化才重绘，避免每帧重建位图）
                $pose = ("{0:N1}|{1:N1}|{2:N1}|{3:N1}" -f $t1,$t2,$t3,$z)
                if($pose -ne $script:lastPose){
                    $script:lastPose = $pose
                    try { Draw3D $t1 $t2 $t3 $z } catch { }
                }
                # 数字孪生：滑块跟随实际位置
                try {
                    $zv = [int][math]::Round($z * 10)
                    if($zv -lt 0){ $zv = 0 }
                    if($zv -gt 1740){ $zv = 1740 }
                    $tbSlide.Value = $zv
                    $lblZmm.Text = ("{0:N1} mm" -f $z)
                } catch { }
                $script:pending=0
            }
            elseif($ln -match 'STAT'){ Log $ln }
            elseif($ln -match '^ERR'){ Log $ln }
        }
    }
    if($script:pending -lt 2){ try { $script:sp.Write("K`r`n"); $script:pending++ } catch { } }
})
$timer.Start()

$f.KeyPreview=$true
$f.Add_KeyDown({ if($_.KeyCode -eq 'Escape'){ $script:run=$false; Send-Cmd "S"; Send-Cmd "E 0"; Log "*** ESC 急停 ***" } })
$f.Add_FormClosing({ $timer.Stop(); if($script:sp -and $script:sp.IsOpen){ try { $script:sp.Close() } catch { } } })

$plist=@(Ports)
foreach($p in $plist){ [void]$cbPort.Items.Add($p) }
if($cbPort.Items.Count -gt 0){ $cbPort.SelectedIndex=0 }
Log ("检测到的串口: " + $(if($plist.Count -gt 0){$plist -join ", "}else{"无"}))
Log "四轴面板｜J1 θ2 2.222步/°(±119°)｜J2 θ1 26.667步/°(±86.3°，3:1 待 M2 2400 复核)｜J3 z 800步/mm(0~174)｜J4 θ3 2.222步/°(±119°)"
Log "先『连接』→ 点动或输入目标（EN 由硬件急停控制，无需软件使能）"
[void]$f.ShowDialog()
