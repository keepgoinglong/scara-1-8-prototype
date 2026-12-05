# robot_panel.ps1 -- SCARA 样机控制面板（4 轴 3R1P：θ1底座 / θ2大臂 / θ3小臂 / z升降）
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# ---------------- 机构与换算 ----------------
$L1 = 150.0; $L2 = 100.0
$SPD_TH1 = 14400.0/360.0    # 底座 40 步/度（2026-12-05 实测 14400 步/圈，两级 3:1）
$SPD_TH2 = 400.0/360.0       # 大臂 1.1111 步/度（实测 400 步/圈）
$SPD_TH3 = 400.0/360.0       # 小臂 1.1111 步/度（实测 400 步/圈）
$SPMM_Z  = 3200.0     # 实测 12800步=2圈 -> 6400步/圈 -> 3200 步/mm (1/32)
$LIM_TH1 = 4800.0/$SPD_TH1  # ±120°
$LIM_TH2 = 133.0/$SPD_TH2   # ±120°
$LIM_TH3 = 133.0/$SPD_TH3   # ±120°
$Z_MIN = 0.0; $Z_MAX = 170.0

$script:cur = @{ th1=0.0; th2=0.0; th3=0.0; z=0.0 }
$script:sp = $null
$script:vmax = 500; $script:amax = 8000
$script:run = $false
# ---- 每轴速度上限（物理量），再乘以速度百分比 ----
$script:V_TH1 = 30.0     # 底座 °/s = 400 步/s
$script:V_TH2 = 45.0     # 大臂 °/s = 50 步/s
$script:V_TH3 = 45.0     # 小臂 °/s = 50 步/s
# 轴号常量（固件侧：J1=1 大臂, J2=2 底座, J3=3 升降, J4=4 小臂）
$AX_ARM1 = 1
$AX_BASE = 2
$AX_Z    = 3
$AX_ARM2 = 4

$script:A_Z   = 12000    # Z 独立加速度（与关节解耦）
$script:V_Z   = 12.0     # 升降 mm/s = 38400 步/s (360 rpm)
$script:pct   = 100      # 速度百分比 10~100
$script:zFast = $true    # Z 是否独立全速
$script:prog = New-Object System.Collections.ArrayList

function D2R($d) { return $d * [math]::PI / 180.0 }
function R2D($r) { return $r * 180.0 / [math]::PI }
function Clamp($v, $lo, $hi) { if ($v -lt $lo) { return $lo } elseif ($v -gt $hi) { return $hi } else { return $v } }

$script:notConnWarn = 0
function Send-Cmd([string]$cmd) {
    if (-not ($script:sp -and $script:sp.IsOpen)) {
        if ($script:notConnWarn -lt 3) {
            $script:notConnWarn++
            Log "⚠ 未连接串口，指令未发送（请点『连接』）"
        }
        return
    }
    try { $script:sp.Write("$cmd`r`n"); Log "> $cmd" }
    catch {
        Log ("⚠ 发送失败: " + $_.Exception.Message)
        try { $script:sp.Close() } catch { }
        $btnConn.Text="连接"; $lblConn.Text="已断开"
    }
}
function Log([string]$s) {
    $txtLog.AppendText(("{0}  {1}`r`n" -f (Get-Date -Format 'HH:mm:ss'), $s))
    $txtLog.SelectionStart = $txtLog.Text.Length
    $txtLog.ScrollToCaret()
}
# ---- 背景图 ----
$script:cfgBg = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "panel_bg.cfg"
function ApplyBg([string]$path){
    if(-not (Test-Path $path)){ return $false }
    try {
        $img=[System.Drawing.Image]::FromFile($path)
        # 缩放到 1560x960 再压暗，避免大图卡顿
        $bmp=New-Object System.Drawing.Bitmap 1560,960
        $g=[System.Drawing.Graphics]::FromImage($bmp)
        $g.InterpolationMode=[System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.DrawImage($img,0,0,1560,960)
        $g.FillRectangle((New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(214,8,9,11))),0,0,1560,960)
        $g.Dispose(); $img.Dispose()
        $f.BackgroundImage=$bmp
        $f.BackgroundImageLayout=[System.Windows.Forms.ImageLayout]::Stretch
        foreach($bx in @($boxCur,$boxT,$boxJog,$boxP,$boxZ,$boxG,$box3d,$boxZS,$boxJ,$boxSmp)){
            if($bx){ $bx.BackColor=[System.Drawing.Color]::Transparent }
        }
        return $true
    } catch { return $false }
}
function Ports {
    # 只返回 CH340（VID_1A86）对应串口；没有则返回全部串口
    $res = New-Object System.Collections.ArrayList
    try {
        $devs = Get-CimInstance Win32_PnPEntity -ErrorAction Stop |
                Where-Object { $_.DeviceID -match 'VID_1A86' -and $_.Name -match '\(COM\d+\)' }
        foreach($d in $devs){
            $mm = [regex]::Match($d.Name,'COM\d+')
            if($mm.Success){ [void]$res.Add([pscustomobject]@{ Port=$mm.Value; Desc=($d.Name -replace '\(COM\d+\)','').Trim() }) }
        }
    } catch { }
    if($res.Count -eq 0){
        foreach($p in [System.IO.Ports.SerialPort]::GetPortNames()){ [void]$res.Add([pscustomobject]@{ Port=$p; Desc='串口' }) }
    }
    return $res
}
function FindPort([string]$name){
    foreach($d in (Ports)){ if($d.Port -eq $name){ return $d } }
    return $null
}function Do-Open($name) {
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
# ===== 设计系统（明日方舟工业风）=====
# 近黑底 + 细描边 + 高对比 + 单一强调色
$C_BG      = [System.Drawing.Color]::FromArgb(11,12,14)     # 窗口底（近黑）
$C_PANEL   = [System.Drawing.Color]::FromArgb(22,24,28)     # 面板
$C_PANEL2  = [System.Drawing.Color]::FromArgb(31,34,40)     # 控件底
$C_BORDER  = [System.Drawing.Color]::FromArgb(46,51,59)     # 细描边
$C_TEXT    = [System.Drawing.Color]::FromArgb(232,233,235)  # 主文字（冷白）
$C_MUTED   = [System.Drawing.Color]::FromArgb(124,130,140)  # 次要文字
$C_ACCENT  = [System.Drawing.Color]::FromArgb(232,85,43)    # 强调（橙红）
$C_OK      = [System.Drawing.Color]::FromArgb(47,168,79)    # 成功
$C_WARN    = [System.Drawing.Color]::FromArgb(232,183,43)   # 警示
$C_DANGER  = [System.Drawing.Color]::FromArgb(216,38,44)    # 危险
$C_INFO    = [System.Drawing.Color]::FromArgb(40,200,216)   # 数据（青）
$C_NUM     = [System.Drawing.Color]::FromArgb(40,200,216)   # 数字

# 兼容旧变量名
$blue=$C_ACCENT; $green=$C_OK; $gray=$C_PANEL2; $red=$C_DANGER; $brown=$C_WARN

# 关掉个别控件的系统主题，让 BackColor 生效
if(-not ('UxTheme' -as [type])){
Add-Type -Namespace W32 -Name UxTheme -MemberDefinition @"
[System.Runtime.InteropServices.DllImport("uxtheme.dll", CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
public static extern int SetWindowTheme(System.IntPtr hWnd, string subApp, string subId);
"@
}
$FONT_UI  = "Microsoft YaHei UI"      # 中文粗体
$FONT_NUM = "Bahnschrift"             # 德系工业感数字（Win10+）
if(-not (New-Object System.Drawing.Text.InstalledFontCollection).Families.Name -contains "Bahnschrift"){
    $FONT_NUM = "Segoe UI"
}

$f = New-Object System.Windows.Forms.Form
$f.Text = "SCARA 样机控制面板（4轴：θ1底座 / θ2大臂 / θ3小臂 / z升降）"
$f.Size = New-Object System.Drawing.Size(1560, 960)
$f.StartPosition = 'CenterScreen'
$f.BackColor = $C_BG
$f.ForeColor = [System.Drawing.Color]::White
$f.Font = New-Object System.Drawing.Font("Microsoft YaHei", 9.5)


function MK($t,$x,$y,$w,$h,$c,$fs=9.5){
    # 方舟风按钮：直角、细描边、粗体
    $b=New-Object System.Windows.Forms.Button
    $b.Text=$t
    $b.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $b.Size=New-Object System.Drawing.Size -ArgumentList $w,$h
    $b.FlatStyle=[System.Windows.Forms.FlatStyle]::Flat
    $b.FlatAppearance.BorderSize=0
    $b.FlatAppearance.BorderColor=[System.Drawing.Color]::FromArgb(
        [math]::Min(255,$c.R+55),[math]::Min(255,$c.G+55),[math]::Min(255,$c.B+55))
    $b.FlatAppearance.MouseOverBackColor=[System.Drawing.Color]::FromArgb(
        [math]::Min(255,$c.R+35),[math]::Min(255,$c.G+35),[math]::Min(255,$c.B+35))
    $b.FlatAppearance.MouseDownBackColor=[System.Drawing.Color]::FromArgb(
        [math]::Max(0,$c.R-25),[math]::Max(0,$c.G-25),[math]::Max(0,$c.B-25))
    $b.BackColor=$c
    $b.ForeColor=$C_TEXT
    $b.Font=New-Object System.Drawing.Font($FONT_UI,$fs,[System.Drawing.FontStyle]::Bold)
    $b.Cursor=[System.Windows.Forms.Cursors]::Hand
    $b.UseVisualStyleBackColor=$false
    return $b
}

function LB($t,$x,$y,$w,$h,$fs=9,$col=$null){
    $l=New-Object System.Windows.Forms.Label
    $l.Text=$t
    $l.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $l.Size=New-Object System.Drawing.Size -ArgumentList $w,$h
    $l.Font=New-Object System.Drawing.Font($FONT_UI,$fs,[System.Drawing.FontStyle]::Regular)
    $l.BackColor=[System.Drawing.Color]::Transparent
    $l.ForeColor=if($col){$col}else{$C_TEXT}
    return $l
}

function LBN($t,$x,$y,$w,$h,$fs=9.5,$col=$null){
    # 工业风数字：粗体 + 青蓝
    $l=New-Object System.Windows.Forms.Label
    $l.Text=$t
    $l.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $l.Size=New-Object System.Drawing.Size -ArgumentList $w,$h
    $l.Font=New-Object System.Drawing.Font($FONT_NUM,$fs,[System.Drawing.FontStyle]::Bold)
    $l.BackColor=[System.Drawing.Color]::Transparent
    $l.ForeColor=if($col){$col}else{$C_NUM}
    return $l
}

function TB($x,$y,$w,$t){
    $tb=New-Object System.Windows.Forms.TextBox
    $tb.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $tb.Size=New-Object System.Drawing.Size -ArgumentList $w,26
    $tb.Text=$t
    $tb.BorderStyle=[System.Windows.Forms.BorderStyle]::None
    $tb.BackColor=$C_PANEL2
    $tb.ForeColor=$C_TEXT
    $tb.Font=New-Object System.Drawing.Font($FONT_NUM,10,[System.Drawing.FontStyle]::Bold)
    return $tb
}

function Box($t,$x,$y,$w,$h){
    # 无边框分组：透明面板 + 悬浮标题
    $p=New-Object System.Windows.Forms.Panel
    $p.Location=New-Object System.Drawing.Point -ArgumentList $x,$y
    $p.Size=New-Object System.Drawing.Size -ArgumentList $w,$h
    $p.BackColor=$C_PANEL
    $lb=New-Object System.Windows.Forms.Label
    $lb.Text=("▍" + $t)
    $lb.Location=New-Object System.Drawing.Point -ArgumentList 4,1
    $lb.Size=New-Object System.Drawing.Size -ArgumentList ($w-8),18
    $lb.Font=New-Object System.Drawing.Font($FONT_UI,9,[System.Drawing.FontStyle]::Bold)
    $lb.ForeColor=$C_ACCENT
    $lb.BackColor=[System.Drawing.Color]::Transparent
    $p.Controls.Add($lb)
    return $p
}

# ---- 顶部强调条 ----
$topBar=New-Object System.Windows.Forms.Panel
$topBar.Location=New-Object System.Drawing.Point -ArgumentList 0,0
$topBar.Size=New-Object System.Drawing.Size -ArgumentList 1560,3
$topBar.BackColor=$C_ACCENT
$f.Controls.Add($topBar)

# ---- 版本标签 ----
$lblVer=LB "SCARA CONTROL SYSTEM  ▍ v1.1" 1108 14 300 22 9 $C_MUTED
$lblVer.TextAlign=[System.Drawing.ContentAlignment]::MiddleRight
$f.Controls.Add($lblVer)
$f.Controls.Add((LB "串口" 12 12 40 24))
$cbPort=New-Object System.Windows.Forms.ComboBox
$cbPort.Location=New-Object System.Drawing.Point -ArgumentList 54,10
$cbPort.Size=New-Object System.Drawing.Size -ArgumentList 200,26
$cbPort.DropDownStyle='DropDownList'; $f.Controls.Add($cbPort)
$btnBg=MK "背景" 396 8 48 30 $gray 9; $f.Controls.Add($btnBg)
$btnConn=MK "连接" 264 8 70 30 $blue 10; $f.Controls.Add($btnConn)


$lblConn=LB "未连接" 396 16 260 24 10 ([System.Drawing.Color]::Gold); $f.Controls.Add($lblConn)
$btnStop=MK "急  停  (ESC)" 770 6 160 62 $red 13
$btnStop.Font=New-Object System.Drawing.Font("Microsoft YaHei",13,[System.Drawing.FontStyle]::Bold)
$f.Controls.Add($btnStop)

# 状态
$boxCur=Box "当前状态" 12 76 470 146
$lblJ=LBN "θ1 0.0°   θ2 0.0°   θ3 0.0°   z 0.0" 14 24 440 30 12 $C_NUM
$lblC=LBN "X 0.0   Y 0.0   R 0.0   Z 0.0 mm" 14 58 440 24 10 $C_TEXT
$lblS=LB "就绪" 14 86 440 22 9.5 $C_MUTED
$boxCur.Controls.AddRange(@($lblJ,$lblC,$lblS)); $f.Controls.Add($boxCur)

# 目标
$boxT=Box "目标（直角 x/y/z 或 关节 θ1/θ2/θ3/z）" 494 76 446 146
$boxT.Controls.Add((LB "X" 8 26 16 22));  $tbX=TB 26 24 66 "150"; $boxT.Controls.Add($tbX)
$boxT.Controls.Add((LB "Y" 98 26 16 22)); $tbY=TB 116 24 66 "0";  $boxT.Controls.Add($tbY)
$boxT.Controls.Add((LB "Z" 188 26 16 22));$tbZ=TB 206 24 66 "60";  $boxT.Controls.Add($tbZ)
$btnGo=MK "移到目标" 284 22 76 32 $green 9.5; $boxT.Controls.Add($btnGo)
$btnC2J=MK "反解" 366 22 72 32 $gray 9.5; $boxT.Controls.Add($btnC2J)

$boxT.Controls.Add((LB "θ1" 8 64 22 22));  $tbA1=TB 32 62 54 "0"; $boxT.Controls.Add($tbA1)
$boxT.Controls.Add((LB "θ2" 92 64 22 22)); $tbA2=TB 116 62 54 "0";$boxT.Controls.Add($tbA2)
$boxT.Controls.Add((LB "θ3" 176 64 22 22));$tbA3=TB 200 62 54 "0";$boxT.Controls.Add($tbA3)
$boxT.Controls.Add((LB "z" 260 64 16 22)); $tbA4=TB 278 62 54 "60";$boxT.Controls.Add($tbA4)
$btnGoJ=MK "关节移动" 340 60 98 30 $blue 9.5; $boxT.Controls.Add($btnGoJ)

$boxT.Controls.Add((LB "速度%" 8 100 46 22));  $tbV=TB 56 98 44 "100";  $boxT.Controls.Add($tbV)
$boxT.Controls.Add((LB "A" 108 100 14 22)); $tbAa=TB 124 98 52 "8000";$boxT.Controls.Add($tbAa)
$btnSet=MK "应用" 184 96 52 28 $gray 9; $boxT.Controls.Add($btnSet)
$boxT.Controls.Add((LB "上限: 底座30°/s 大臂31.5°/s 小臂31.5°/s 升降12mm/s" 244 102 210 20 7 ([System.Drawing.Color]::Gray)))
$f.Controls.Add($boxT)

# 点动
$boxJog=Box "点动 / 寸动" 12 230 470 232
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

# 轨迹编程
$boxP=Box "轨迹编程（示教 / 夹爪动作 / 到位握手）" 494 602 446 290

$lstP=New-Object System.Windows.Forms.ListBox
$lstP.Location=New-Object System.Drawing.Point -ArgumentList 10,20
$lstP.Size=New-Object System.Drawing.Size -ArgumentList 270,258
$lstP.BackColor=[System.Drawing.Color]::FromArgb(18,19,22)
$lstP.ForeColor=[System.Drawing.Color]::FromArgb(150,225,150)
$lstP.Font=New-Object System.Drawing.Font("Consolas",8.5)
$boxP.Controls.Add($lstP)

$bTeach=MK "① 示教当前点" 286 20 150 30 $green 9
$bDel  =MK "删除" 286 54 72 26 $gray 8.5
$bClr  =MK "清空" 364 54 72 26 $gray 8.5
$bUp   =MK "上移" 286 84 72 24 $gray 8.5
$bDn   =MK "下移" 364 84 72 24 $gray 8.5
$bRun  =MK "▶ 运行路径" 286 112 150 36 $green 10.5
$bStop2=MK "停止" 286 152 72 26 $brown 8.5
$bPrint=MK "打印" 364 152 72 26 $gray 8.5
$b8    =MK "8字" 286 182 48 24 $gray 8
$bSq   =MK "方框" 338 182 48 24 $gray 8
$bCir  =MK "圆" 390 182 46 24 $gray 8
$bSave =MK "存盘" 286 210 72 26 ([System.Drawing.Color]::FromArgb(45,120,150)) 8.5
$bLoad =MK "读盘" 364 210 72 26 ([System.Drawing.Color]::FromArgb(45,120,150)) 8.5
$cbGrip=New-Object System.Windows.Forms.ComboBox
$cbGrip.Location=New-Object System.Drawing.Point -ArgumentList 286,242
$cbGrip.Size=New-Object System.Drawing.Size -ArgumentList 150,22
$cbGrip.DropDownStyle='DropDownList'
$cbGrip.Font=New-Object System.Drawing.Font("Microsoft YaHei",8.5)
[void]$cbGrip.Items.AddRange(@("示教时夹爪: 无动作","示教时夹爪: 展开 GO","示教时夹爪: 收起 GC","示教时夹爪: 中位 GH"))
$cbGrip.SelectedIndex=0

$boxP.Controls.AddRange(@($bTeach,$bDel,$bClr,$bUp,$bDn,$bRun,$bStop2,$bPrint,$b8,$bSq,$bCir,$bSave,$bLoad,$cbGrip))
$f.Controls.Add($boxP)

# ===== Z 位置：数字孪生显示 + 目标移动 + 实测对齐 =====
$boxZ=Box "Z 升降（数字孪生 / 位置 / 实测对齐）" 12 466 948 64

$tbSlide=New-Object System.Windows.Forms.TrackBar
$tbSlide.Location=New-Object System.Drawing.Point -ArgumentList 10,14
$tbSlide.Size=New-Object System.Drawing.Size -ArgumentList 300,45
$tbSlide.Minimum=0; $tbSlide.Maximum=1700; $tbSlide.TickFrequency=300
$tbSlide.BackColor=$C_PANEL
[void][W32.UxTheme]::SetWindowTheme($tbSlide.Handle,"","")
$tbSlide.Enabled=$false
$boxZ.Controls.Add($tbSlide)

$lblZmm=LBN "0.0 mm" 314 14 92 30 13 $C_NUM
$boxZ.Controls.Add($lblZmm)

$boxZ.Controls.Add((LB "目标" 408 24 34 22))
$tbZtgt=TB 442 20 58 "0.0"; $boxZ.Controls.Add($tbZtgt)
$bZgo=MK "移动" 504 16 56 30 $green 9; $boxZ.Controls.Add($bZgo)
$bZup=MK "回零" 564 16 56 30 $gray 9; $boxZ.Controls.Add($bZup)

$boxZ.Controls.Add((LB "实测" 628 24 34 22))
$tbZmeas=TB 662 20 58 "0.0"; $boxZ.Controls.Add($tbZmeas)
$bZcal=MK "对齐" 724 16 56 30 ([System.Drawing.Color]::FromArgb(45,120,150)) 9; $boxZ.Controls.Add($bZcal)
$bZm01=MK "−0.1" 788 16 50 30 $gray 8.5; $boxZ.Controls.Add($bZm01)
$bZp01=MK "+0.1" 842 16 50 30 $gray 8.5; $boxZ.Controls.Add($bZp01)
$f.Controls.Add($boxZ)
# ===== 夹爪（舵机 TIM1_CH1/PA8）=====
$boxG=Box "夹爪（舵机 PA8 / TIM1_CH1）" 12 536 948 58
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
$box3d=Box "3D 数字孪生（拖动旋转 / 滚轮缩放）" 958 60 584 494
$pb3d=New-Object System.Windows.Forms.PictureBox
$pb3d.Location=New-Object System.Drawing.Point -ArgumentList 8,20
$pb3d.Size=New-Object System.Drawing.Size -ArgumentList 568,464
$pb3d.BackColor=[System.Drawing.Color]::FromArgb(14,15,18)
try {
    $bp = $pb3d.GetType().GetProperty("DoubleBuffered",[System.Reflection.BindingFlags]"Instance,NonPublic")
    $bp.SetValue($pb3d,$true)
} catch { }
$box3d.Controls.Add($pb3d)
$f.Controls.Add($box3d)
# ===== Z 调速（实时，含全部换算参数）=====
$boxZS=Box "Z 调速（实时生效，用于找机械极限）" 958 558 584 92

$tbZV=New-Object System.Windows.Forms.TrackBar
$tbZV.Location=New-Object System.Drawing.Point -ArgumentList 10,16
$tbZV.Size=New-Object System.Drawing.Size -ArgumentList 300,45
$tbZV.Minimum=1; $tbZV.Maximum=240; $tbZV.TickFrequency=20
$tbZV.BackColor=$C_PANEL
[void][W32.UxTheme]::SetWindowTheme($tbZV.Handle,"","")
$tbZV.Value=120
$boxZS.Controls.Add($tbZV)

$lblZV=LBN "12.0 mm/s" 320 10 110 24 12 $C_NUM
$boxZS.Controls.Add($lblZV)
$lblZP=LB "38400 步/s  360 rpm" 430 10 200 20 8.5 ([System.Drawing.Color]::FromArgb(150,200,150))
$boxZS.Controls.Add($lblZP)
$lblZT=LB "6 cm ≈ 5.0 s" 430 28 200 20 8.5 ([System.Drawing.Color]::FromArgb(150,200,150))
$boxZS.Controls.Add($lblZT)
$bZV=MK "应用" 508 52 62 30 $green 9; $boxZS.Controls.Add($bZV)
$boxZS.Controls.Add((LB "单位 mm/s（0.1~24）｜拖动后松手或点应用" 10 60 480 20 7.5 ([System.Drawing.Color]::Gray)))
$f.Controls.Add($boxZS)
# ===== 关节角度输入 =====
$boxJ=Box "关节角度输入（°，单轴独立运动）" 958 654 584 150

$boxJ.Controls.Add((LB "底座 θ1" 12 26 62 22))
$tbJ1=TB 76 22 64 "0.0"; $boxJ.Controls.Add($tbJ1)
$bJ1=MK "移动" 146 20 54 28 $green 8.5; $boxJ.Controls.Add($bJ1)

$boxJ.Controls.Add((LB "大臂 θ2" 214 26 62 22))
$tbJ2=TB 278 22 64 "0.0"; $boxJ.Controls.Add($tbJ2)
$bJ2=MK "移动" 348 20 54 28 $green 8.5; $boxJ.Controls.Add($bJ2)

$boxJ.Controls.Add((LB "小臂 θ3" 12 68 62 22))
$tbJ3=TB 76 64 64 "0.0"; $boxJ.Controls.Add($tbJ3)
$bJ3=MK "移动" 146 62 54 28 $green 8.5; $boxJ.Controls.Add($bJ3)

$bJall=MK "三轴同时到位" 214 62 188 28 ([System.Drawing.Color]::FromArgb(45,120,150)) 9; $boxJ.Controls.Add($bJall)

$chkZFast=New-Object System.Windows.Forms.CheckBox
$chkZFast.Text="Z 全速（不参与协调）"
$chkZFast.Location=New-Object System.Drawing.Point -ArgumentList 420,22
$chkZFast.Size=New-Object System.Drawing.Size -ArgumentList 150,24
$chkZFast.ForeColor=[System.Drawing.Color]::LightGray
$chkZFast.Checked=$true
$boxJ.Controls.Add($chkZFast)

$boxJ.Controls.Add((LB "限位 ±120°｜Z 全速时升降不等臂，各自按上限运行" 12 106 540 20 7.5 ([System.Drawing.Color]::Gray)))
$f.Controls.Add($boxJ)
# ===== 取点 / 路径生成 =====
$boxSmp=Box "取点 / 路径生成（可挂夹爪动作，自动直线插补）" 958 810 584 96

$bTake =MK "① 取点" 10 20 90 30 $green 9.5
$bGen  =MK "② 生成路径" 104 20 104 30 ([System.Drawing.Color]::FromArgb(45,120,150)) 9.5
$bGenClr=MK "清空" 212 20 56 30 $gray 9
$boxSmp.Controls.AddRange(@($bTake,$bGen,$bGenClr))

$cbPtGrip=New-Object System.Windows.Forms.ComboBox
$cbPtGrip.Location=New-Object System.Drawing.Point -ArgumentList 274,22
$cbPtGrip.Size=New-Object System.Drawing.Size -ArgumentList 118,24
$cbPtGrip.DropDownStyle='DropDownList'
$cbPtGrip.Font=New-Object System.Drawing.Font("Microsoft YaHei",8)
[void]$cbPtGrip.Items.AddRange(@("动作 无","动作 展开 GO","动作 收起 GC","动作 中位 GH"))
$cbPtGrip.SelectedIndex=0
$boxSmp.Controls.Add($cbPtGrip)

$boxSmp.Controls.Add((LB "步长" 398 24 30 20))
$tbGenStep=TB 430 20 44 "2.0"; $boxSmp.Controls.Add($tbGenStep)
$boxSmp.Controls.Add((LB "mm" 476 24 32 20))

$lblSmp=LB "已取 0 点 ｜ 路径 0 点" 10 58 560 22 9 ([System.Drawing.Color]::FromArgb(140,220,140))
$boxSmp.Controls.Add($lblSmp)
$f.Controls.Add($boxSmp)
$txtLog=New-Object System.Windows.Forms.TextBox
$txtLog.Location=New-Object System.Drawing.Point -ArgumentList 14,602
$txtLog.Size=New-Object System.Drawing.Size -ArgumentList 470,290
$txtLog.Multiline=$true; $txtLog.ScrollBars='Vertical'
$txtLog.BackColor=[System.Drawing.Color]::FromArgb(16,17,20)
$txtLog.ForeColor=[System.Drawing.Color]::FromArgb(140,220,140)
$txtLog.Font=New-Object System.Drawing.Font("Consolas",9)
$txtLog.ReadOnly=$true; $f.Controls.Add($txtLog)
$logBar=New-Object System.Windows.Forms.Panel
$logBar.Location=New-Object System.Drawing.Point -ArgumentList 11,602
$logBar.Size=New-Object System.Drawing.Size -ArgumentList 3,290
$logBar.BackColor=$C_ACCENT
$f.Controls.Add($logBar)
$txtLog.Text = "SCARA 控制系统 v1.1 · 就绪`r`n"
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
    if($mm -gt $Z_MAX){ $mm = $Z_MAX }
    $steps = [int][math]::Round($mm * $SPMM_Z)
    Send-Cmd ("X3 " + $steps)
    Log ("对齐固件: Z = {0:N1} mm ({1} 步)" -f $mm, $steps)
})


# ---- Z 调速滑块 ----
function ZSpeedInfo([double]$mmps){
    $steps = [int][math]::Round($mmps * $SPMM_Z)
    $rpm   = $mmps / 2.0 * 60.0
    $t6    = 60.0 / $mmps + ($mmps / ($script:A_Z / $SPMM_Z))
    return @($steps, $rpm, $t6)
}
function ZSpeedShow([double]$mmps){
    $i = ZSpeedInfo $mmps
    $lblZV.Text = ("{0:N1} mm/s" -f $mmps)
    $lblZP.Text = ("{0:N0} 步/s  {1:N0} rpm" -f $i[0], $i[1])
    $lblZT.Text = ("6 cm ≈ {0:N1} s" -f $i[2])
}
function ZSpeedApply {
    $mmps = [double]$tbZV.Value / 10.0
    $script:V_Z = $mmps
    $i = ZSpeedInfo $mmps
    if($script:sp -and $script:sp.IsOpen){
        Send-Cmd ("A" + $AX_Z + " " + $script:A_Z)
        Send-Cmd ("V" + $AX_Z + " " + $i[0])
    }
    ZSpeedShow $mmps
    Log ("Z 调速: {0:N1} mm/s = {1:N0} 步/s = {2:N0} rpm  加减速 {3:N0} 步/s²" -f $mmps, $i[0], $i[1], $script:A_Z)
}
$tbZV.Add_Scroll({ ZSpeedShow ([double]$tbZV.Value / 10.0) })
$tbZV.Add_MouseUp({ ZSpeedApply })
$bZV.Add_Click({ ZSpeedApply })
# ---- 关节单轴移动 ----
function JMove([string]$ax,[double]$deg){
    $idx=$AX_BASE; $spd=$SPD_TH1; $lim=$LIM_TH1; $cur=$script:cur.th1; $vcap=$script:V_TH1; $nm="底座 θ1"
    switch($ax){
        'arm1' { $idx=$AX_ARM1; $spd=$SPD_TH2; $lim=$LIM_TH2; $cur=$script:cur.th2; $vcap=$script:V_TH2; $nm="大臂 θ2" }
        'arm2' { $idx=$AX_ARM2; $spd=$SPD_TH3; $lim=$LIM_TH3; $cur=$script:cur.th3; $vcap=$script:V_TH3; $nm="小臂 θ3" }
        default{ $idx=$AX_BASE; $spd=$SPD_TH1; $lim=$LIM_TH1; $cur=$script:cur.th1; $vcap=$script:V_TH1; $nm="底座 θ1" }
    }
    if($deg -gt $lim){ $deg=$lim }
    if($deg -lt (-$lim)){ $deg=(-$lim) }
    $d=[int][math]::Round(($deg - $cur) * $spd)
    if($d -eq 0){ Log "$nm 已在目标角度"; return }
    $v=[int][math]::Round($vcap * $spd * ($script:pct/100.0))
    if($v -lt 20){ $v=20 }
    if($v -gt 15900){ $v=15900 }
    Send-Cmd ("V" + $idx + " " + $v)
    Send-Cmd ("M" + $idx + " " + $d)
    Log ("{0} → {1:N1}°  Δ={2} 步  V={3} 步/s" -f $nm,$deg,$d,$v)
}
$bJ1.Add_Click({ JMove 'base' ([double]$tbJ1.Text) })
$bJ2.Add_Click({ JMove 'arm1' ([double]$tbJ2.Text) })
$bJ3.Add_Click({ JMove 'arm2' ([double]$tbJ3.Text) })
$bJall.Add_Click({ MoveJoint ([double]$tbJ1.Text) ([double]$tbJ2.Text) ([double]$tbJ3.Text) $script:cur.z })
$chkZFast.Add_CheckedChanged({ $script:zFast = $chkZFast.Checked; Log ("Z 全速模式: " + $(if($script:zFast){"开（升降独立 12 mm/s）"}else{"关（与关节协调）"})) })
# Z 单轴移动：不受其它轴时间协调影响，永远按 Z 自己的速度上限跑
function ZMoveTo([double]$mm){
    if($mm -lt 0){ $mm = 0 }
    if($mm -gt $Z_MAX){ $mm = $Z_MAX }
    $cur = [double]$script:cur.z
    $d   = [int][math]::Round(($mm - $cur) * $SPMM_Z)
    if($d -eq 0){ Log "Z 已在目标位置"; return }
    $cap = [int][math]::Round($script:V_Z * $SPMM_Z * ($script:pct / 100.0))
    if($cap -lt 100){ $cap = 100 }
    if($cap -gt 38000){ $cap = 38000 }        # 固件 MAX_FREQ 40000，Z 为 3200 步/mm 需更高步率
    Send-Cmd ("A" + $AX_Z + " " + $script:A_Z)
    Send-Cmd ("V" + $AX_Z + " " + $cap)
    Send-Cmd ("M" + $AX_Z + " " + $d)
    Log ("Z → {0:N1} mm  Δ={1} 步  V={2} 步/s ({3:N1} mm/s)" -f $mm, $d, $cap, ($cap / $SPMM_Z))
}
$bZgo.Add_Click({ ZMoveTo ([double]$tbZtgt.Text) })
$bZup.Add_Click({ ZMoveTo 0 })
$bZm01.Add_Click({ ZMoveTo ([math]::Max(0, [double]$script:cur.z - 0.1)) })
$bZp01.Add_Click({ ZMoveTo ([math]::Min($Z_MAX, [double]$script:cur.z + 0.1)) })# ---------------- 运动学 ----------------
function GetR([double]$t1, [double]$t2) {
    [double]$ax = $L1*[math]::Cos((D2R $t1)) + $L2*[math]::Cos((D2R ($t1+$t2)))
    [double]$ay = $L1*[math]::Sin((D2R $t1)) + $L2*[math]::Sin((D2R ($t1+$t2)))
    return [math]::Sqrt($ax*$ax + $ay*$ay)
}
function FK([double]$t1, [double]$t2, [double]$t3) {
    # 运动链：θ1=底座(带第一臂)  θ2=第二臂相对第一臂  θ3=腕部朝向(不影响末端位置)
    [double]$a1 = (D2R $t1)
    [double]$a2 = (D2R ($t1 + $t2))
    [double]$xx = $L1*[math]::Cos($a1) + $L2*[math]::Cos($a2)
    [double]$yy = -($L1*[math]::Sin($a1) + $L2*[math]::Sin($a2))   # 俯视顺时针为正
    [double]$rr = [math]::Sqrt($xx*$xx + $yy*$yy)
    return @([double]$xx, [double]$yy, [double]$rr)
}
function FKElbow([double]$t1, [double]$t2) {
    return @([double]($L1*[math]::Cos((D2R $t1))), [double](-($L1*[math]::Sin((D2R $t1)))))
}
function FKWrist([double]$t1, [double]$t2, [double]$t3) {
    return [double]($t1 + $t2 + $t3)
}function IK2R([double]$r) {
    # 由末端半径 r 解第二臂相对角 θ2（度）；不可达返回 $null
    $c2 = ($r*$r - $L1*$L1 - $L2*$L2) / (2.0*$L1*$L2)
    if ($c2 -gt 1.0 -or $c2 -lt -1.0) { return $null }
    $a = R2D ([math]::Acos($c2))
    $best = $null; $bd = 1e9
    foreach ($t2 in @($a, (-$a))) {
        if ([math]::Abs($t2) -gt $LIM_TH2) { continue }
        $d = [math]::Abs($t2 - $script:cur.th2)
        if ($d -lt $bd) { $bd = $d; $best = $t2 }
    }
    if ($null -eq $best) { $best = $a }
    return [double]$best
}
function IKCart([double]$x, [double]$y) {
    $r = [math]::Sqrt($x*$x + $y*$y)
    $t2 = IK2R $r
    if ($null -eq $t2) { return $null }
    $s2 = [math]::Sin((D2R $t2)); $c2 = [math]::Cos((D2R $t2))
    $phi = R2D ([math]::Atan2($L2*$s2, $L1 + $L2*$c2))
    $t1 = (R2D ([math]::Atan2(-$y, $x))) - $phi
    return @([double]$t1, [double]$t2)
}
# ---------------- 运动 ----------------
function MoveJoint([double]$t1, [double]$t2, [double]$t3, [double]$z) {
    $t1 = Clamp $t1 (-$LIM_TH1) $LIM_TH1
    $t2 = Clamp $t2 (-$LIM_TH2) $LIM_TH2
    $t3 = Clamp $t3 (-$LIM_TH3) $LIM_TH3
    $z  = Clamp $z $Z_MIN $Z_MAX
    # Z 全速模式：升降单独按自己的 12 mm/s 走，不参与三关节的时间协调
    if ($script:zFast -and [math]::Abs($z - $script:cur.z) -gt 0.02) {
        try { ZMoveTo $z } catch { }
        $z = [double]$script:cur.z
    }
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

    # 轴号对应：底座=J2(V2) 大臂=J1(V1) 小臂=J4(V4) 升降=J3(V3)
    foreach ($pair in @(@($AX_BASE,$d1,$cap1),@($AX_ARM1,$d2,$cap2),@($AX_ARM2,$d3,$cap3),@($AX_Z,$d4,$cap4))) {
        $v = 0
        if ([math]::Abs($pair[1]) -gt 0) {
            $v = [int][math]::Round([math]::Abs($pair[1]) / $T)
            if ($v -lt 20) { $v = 20 }
            if ($v -gt $pair[2]) { $v = [int][math]::Round($pair[2]) }
            if ($pair[0] -eq $AX_Z) { if ($v -gt 38000) { $v = 38000 } } else { if ($v -gt 15900) { $v = 15900 } }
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
    $sol = IKCart $x $y
    if ($null -eq $sol) { Log ("ERR 目标不可达 r={0:N1}（工作半径 50~250）" -f $r); return }
    $t1 = [double]$sol[0]; $t2 = [double]$sol[1]
    # 保持腕部绝对朝向不变：θ3 = 原绝对角 − (θ1+θ2)
    $absTool = $script:cur.th1 + $script:cur.th2 + $script:cur.th3
    $t3 = $absTool - ($t1 + $t2)
    $t3 = Clamp $t3 (-$LIM_TH3) $LIM_TH3
    MoveJoint $t1 $t2 $t3 $z
}

# ---------------- 事件 ----------------
$btnConn.Add_Click({
    if ($script:sp -and $script:sp.IsOpen) {
        $script:sp.Close(); $script:sp.Dispose(); $script:sp=$null
        $btnConn.Text="连接"; $lblConn.Text="已断开"; return }
    $p=$cbPort.SelectedItem
    if(-not $p){ [System.Windows.Forms.MessageBox]::Show("未检测到串口，请点『刷新』"); return }
    $btnConn.Text="连接中…"; $btnConn.Enabled=$false; [System.Windows.Forms.Application]::DoEvents()
    if(Do-Open $p){
        $btnConn.Enabled=$true; $btnConn.Text="断开"; $lblConn.Text="已连接 $p"; Log "已连接 $p"
        Send-Cmd "MS 6"; Start-Sleep -Milliseconds 120
        Send-Cmd ("A " + $script:amax)
    } else {
        $btnConn.Enabled=$true; $btnConn.Text="连接"; Log ("打开失败: "+$script:errMsg)
        [System.Windows.Forms.MessageBox]::Show(("无法打开 {0}`r`n{1}" -f $p,$script:errMsg),"连接失败") }
})

$btnBg.Add_Click({
    if($f.BackgroundImage){
        $ans=[System.Windows.Forms.MessageBox]::Show("已设置背景图，是否清除？","背景","YesNo","Question")
        if($ans -eq 'Yes'){
            $f.BackgroundImage=$null
            $f.BackgroundImageLayout=[System.Windows.Forms.ImageLayout]::None
            foreach($bx in @($boxCur,$boxT,$boxJog,$boxP,$boxZ,$boxG,$box3d,$boxZS,$boxJ,$boxSmp)){
                if($bx){ $bx.BackColor=$C_PANEL }
            }
            if(Test-Path $script:cfgBg){ Remove-Item $script:cfgBg -Force }
            Log "背景已清除"
        }
        return
    }
    $dlg=New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title="选择背景图"
    $dlg.Filter="图片 (*.jpg;*.jpeg;*.png;*.bmp;*.gif)|*.jpg;*.jpeg;*.png;*.bmp;*.gif"
    if($dlg.ShowDialog() -eq 'OK'){
        if(ApplyBg $dlg.FileName){
            [IO.File]::WriteAllText($script:cfgBg, $dlg.FileName)
            Log ("背景图: " + [IO.Path]::GetFileName($dlg.FileName))
        } else { Log "背景图加载失败" }
    }
})
$btnStop.Add_Click({ $script:run=$false; Send-Cmd "S"; Log "*** 急停（软件停止，仅清空运动指令）***" })
$btnSet.Add_Click({
    $p=[int]$tbV.Text
    if($p -lt 10){$p=10}; if($p -gt 100){$p=100}
    $script:pct=$p
    $script:amax=[int]$tbAa.Text
    Send-Cmd ("A "+$script:amax)
    Log ("参数: 速度 {0}%（上限 底座30°/s 大臂31.5°/s 小臂31.5°/s 升降7mm/s）  A={1}" -f $p,$script:amax) })
$btnGo.Add_Click({ MoveCart ([double]$tbX.Text) ([double]$tbY.Text) ([double]$tbZ.Text) })
$btnGoJ.Add_Click({ MoveJoint ([double]$tbA1.Text) ([double]$tbA2.Text) ([double]$tbA3.Text) ([double]$tbA4.Text) })
$btnC2J.Add_Click({
    $x=[double]$tbX.Text; $y=[double]$tbY.Text; $r=[math]::Sqrt($x*$x+$y*$y)
    $sol = IKCart $x $y
    if($null -ne $sol){
        $tbA1.Text="{0:N2}" -f $sol[0]; $tbA2.Text="{0:N2}" -f $sol[1]
        $tbA3.Text="{0:N2}" -f (Clamp ((($script:cur.th1+$script:cur.th2+$script:cur.th3) - ($sol[0]+$sol[1]))) (-$LIM_TH3) $LIM_TH3)
        $tbA4.Text=$tbZ.Text
        Log ("反解: θ1={0:N2} θ2={1:N2} θ3={2:N2}" -f $tbA1.Text,$tbA2.Text,$tbA3.Text)
    } else { Log ("不可达 r={0:N1}" -f $r) } })
# ================= 点动 / 寸动（事件绑定）=================
$step = {
    $i = $cbStep.SelectedIndex
    if($i -lt 0){ return 2.0 }
    return [double]@(0.5,1,2,5,10)[$i]
}
$bT1p.Add_Click({ $s = & $step; MoveJoint ($script:cur.th1 + $s) $script:cur.th2 $script:cur.th3 $script:cur.z })
$bT1m.Add_Click({ $s = & $step; MoveJoint ($script:cur.th1 - $s) $script:cur.th2 $script:cur.th3 $script:cur.z })
$bT2p.Add_Click({ $s = & $step; MoveJoint $script:cur.th1 ($script:cur.th2 + $s) $script:cur.th3 $script:cur.z })
$bT2m.Add_Click({ $s = & $step; MoveJoint $script:cur.th1 ($script:cur.th2 - $s) $script:cur.th3 $script:cur.z })
$bT3p.Add_Click({ $s = & $step; MoveJoint $script:cur.th1 $script:cur.th2 ($script:cur.th3 + $s) $script:cur.z })
$bT3m.Add_Click({ $s = & $step; MoveJoint $script:cur.th1 $script:cur.th2 ($script:cur.th3 - $s) $script:cur.z })
$bZp.Add_Click({ $s = & $step; ZMoveTo ([math]::Min($Z_MAX, $script:cur.z + $s)) })
$bZm.Add_Click({ $s = & $step; ZMoveTo ([math]::Max($Z_MIN, $script:cur.z - $s)) })
$bHome.Add_Click({ MoveJoint 0 0 0 $script:cur.z; Log "θ1/θ2/θ3 回零位" })
$bNow.Add_Click({
    $tbA1.Text="{0:N2}" -f $script:cur.th1; $tbA2.Text="{0:N2}" -f $script:cur.th2
    $tbA3.Text="{0:N2}" -f $script:cur.th3; $tbA4.Text="{0:N1}" -f $script:cur.z
    $fk = FK $script:cur.th1 $script:cur.th2 $script:cur.th3
    $tbX.Text="{0:N1}" -f $fk[0]; $tbY.Text="{0:N1}" -f $fk[1]; $tbZ.Text="{0:N1}" -f $script:cur.z
    Log ("已填入当前位姿: θ1={0:N1} θ2={1:N1} θ3={2:N1} z={3:N1}" -f $script:cur.th1,$script:cur.th2,$script:cur.th3,$script:cur.z)
})
$bDel.Add_Click({ if($lstP.SelectedIndex -ge 0){ $i=$lstP.SelectedIndex; $script:prog.RemoveAt($i); Refresh-List } })
$bClr.Add_Click({ $script:prog.Clear(); Refresh-List; Log "轨迹已清空" })
$bUp.Add_Click({
    $i=$lstP.SelectedIndex; if($i -gt 0){
        $tmp=$script:prog[$i]; $script:prog[$i]=$script:prog[$i-1]; $script:prog[$i-1]=$tmp
        Refresh-List; $lstP.SelectedIndex=$i-1 } })
$bDn.Add_Click({
    $i=$lstP.SelectedIndex; if($i -ge 0 -and $i -lt $script:prog.Count-1){
        $tmp=$script:prog[$i]; $script:prog[$i]=$script:prog[$i+1]; $script:prog[$i+1]=$tmp
        Refresh-List; $lstP.SelectedIndex=$i+1 } })

# 生成器
$b8.Add_Click({
    $x0=[double]$tbX.Text; $y0=[double]$tbY.Text; $z0=[double]$tbZ.Text
    for($i=0;$i -lt 24;$i++){
        $tt=$i/24.0
        AddPoint ($x0 + 60*[math]::Sin(2*[math]::PI*$tt)) ($y0 + 40*[math]::Sin(2*[math]::PI*2*$tt)) $z0 ''
    }
    Log "已生成 8 字轨迹 24 点" })
$bSq.Add_Click({
    $x0=[double]$tbX.Text; $y0=[double]$tbY.Text; $z0=[double]$tbZ.Text
    foreach($q in @(@($x0,$y0),@($x0,($y0+40)),@(($x0-40),($y0+40)),@(($x0-40),$y0),@($x0,$y0))){
        AddPoint $q[0] $q[1] $z0 '' }
    Log "已生成方框轨迹 5 点" })
$bCir.Add_Click({
    $x0=[double]$tbX.Text; $y0=[double]$tbY.Text; $z0=[double]$tbZ.Text
    for($a=0;$a -lt 360;$a+=30){ AddPoint ($x0+40*[math]::Cos((D2R $a))) ($y0+40*[math]::Sin((D2R $a))) $z0 '' }
    Log "已生成圆轨迹 12 点" })

$bPrint.Add_Click({
    Log "--- 轨迹点的关节解 ---"
    foreach($p in $script:prog){
        $r=[math]::Sqrt($p.x*$p.x+$p.y*$p.y)
        $t1=R2D ([math]::Atan2($p.y,$p.x)); $sol=IK2R $r
        if($null -ne $sol){ Log ("({0:N0},{1:N0}) -> θ1={2:N1} θ2={3:N1} θ3={4:N1} {5}" -f $p.x,$p.y,$t1,$sol[0],$sol[1],$p.g) }
        else { Log ("({0:N0},{1:N0}) 不可达" -f $p.x,$p.y) } } })

# ---- 到位握手：位置稳定且到达目标才算完成 ----
function WaitArrive([double]$tx,[double]$ty,[double]$tz,[int]$timeoutMs=25000){
    $sw=[Diagnostics.Stopwatch]::StartNew()
    $last=''; $still=0
    while($sw.ElapsedMilliseconds -lt $timeoutMs){
        Start-Sleep -Milliseconds 120
        try { [System.Windows.Forms.Application]::DoEvents() } catch { }
        if(-not $script:run){ return 'abort' }
        $p = FK $script:cur.th1 $script:cur.th2 $script:cur.th3
        $dx=[math]::Abs($p[0]-$tx); $dy=[math]::Abs($p[1]-$ty); $dz=[math]::Abs($script:cur.z-$tz)
        if($dx -lt 1.5 -and $dy -lt 1.5 -and $dz -lt 0.5){ return 'ok' }
        $key = "{0:N1}|{1:N1}|{2:N1}" -f $p[0],$p[1],$script:cur.z
        if($key -eq $last){ $still++ } else { $still=0; $last=$key }
        if($still -ge 8){ return 'stall' }     # 约 1 秒不动但没到目标 = 受阻/丢步
    }
    return 'timeout'
}

# ---- 关节到位等待（按关节角，不依赖笛卡尔换算）----
function WaitArriveJ([double]$t1,[double]$t2,[double]$t3,[double]$z,[int]$timeoutMs=20000){
    $sw=[Diagnostics.Stopwatch]::StartNew(); $last=''; $still=0
    while($sw.ElapsedMilliseconds -lt $timeoutMs){
        Start-Sleep -Milliseconds 60
        try { [System.Windows.Forms.Application]::DoEvents() } catch { }
        if(-not $script:run){ return 'abort' }
        $e1=[math]::Abs($script:cur.th1-$t1); $e2=[math]::Abs($script:cur.th2-$t2)
        $e3=[math]::Abs($script:cur.th3-$t3); $e4=[math]::Abs($script:cur.z-$z)
        if($e1 -lt 0.6 -and $e2 -lt 0.6 -and $e3 -lt 0.6 -and $e4 -lt 0.35){ return 'ok' }
        $key = "{0:N1}|{1:N1}|{2:N1}|{3:N1}" -f $script:cur.th1,$script:cur.th2,$script:cur.th3,$script:cur.z
        if($key -eq $last){ $still++ } else { $still=0; $last=$key }
        if($still -ge 25){ return 'stall' }
    }
    return 'timeout'
}

# ---- 发送一个「块」：多轴按时间协调，一次下发 ----
function SendChunk([int]$d1,[int]$d2,[int]$d3,[int]$d4){
    $k = $script:pct / 100.0
    $caps = @{
        $AX_BASE = $script:V_TH1 * $SPD_TH1 * $k
        $AX_ARM1 = $script:V_TH2 * $SPD_TH2 * $k
        $AX_ARM2 = $script:V_TH3 * $SPD_TH3 * $k
        $AX_Z    = $script:V_Z   * $SPMM_Z  * $k
    }
    $ds = @{ $AX_BASE=$d1; $AX_ARM1=$d2; $AX_ARM2=$d3; $AX_Z=$d4 }
    $T = 0.05
    foreach($ax in $ds.Keys){
        if([math]::Abs($ds[$ax]) -gt 0){
            $cap = $caps[$ax]; if($cap -lt 20){ $cap = 20 }
            $tt = [math]::Abs($ds[$ax]) / $cap
            if($tt -gt $T){ $T = $tt }
        }
    }
    foreach($ax in $ds.Keys){
        if([math]::Abs($ds[$ax]) -gt 0){
            $v = [int][math]::Round([math]::Abs($ds[$ax]) / $T)
            if($v -lt 20){ $v = 20 }
            if($ax -eq $AX_Z){ if($v -gt 38000){ $v = 38000 } } else { if($v -gt 15900){ $v = 15900 } }
            Send-Cmd ("V" + $ax + " " + $v)
        }
    }
    if($d2 -ne 0){ Send-Cmd ("M1 " + $d2) }
    if($d1 -ne 0){ Send-Cmd ("M2 " + $d1) }
    if($d4 -ne 0){ Send-Cmd ("M3 " + $d4) }
    if($d3 -ne 0){ Send-Cmd ("M4 " + $d3) }
}

$bRun.Add_Click({
    $src = $script:prog
    if($script:path -and $script:path.Count -gt 0){ $src = $script:path }
    if($src.Count -eq 0){ Log "没有可运行的点"; return }

    # ---------- 1) 转成关节角序列 ----------
    $jt = New-Object System.Collections.ArrayList
    $absTool = $script:cur.th1 + $script:cur.th2 + $script:cur.th3
    $skip = 0
    foreach($q in $src){
        $rr = [math]::Sqrt($q.x*$q.x + $q.y*$q.y)
        if($rr -lt 48 -or $rr -gt 252){ [void]$jt.Add($null); $skip++; continue }
        $sol = IKCart $q.x $q.y
        if($null -eq $sol){ [void]$jt.Add($null); $skip++; continue }
        $t1=[double]$sol[0]; $t2=[double]$sol[1]
        $t3=Clamp ($absTool - ($t1+$t2)) (-$LIM_TH3) $LIM_TH3
        [void]$jt.Add([pscustomobject]@{ t1=$t1; t2=$t2; t3=$t3; z=[double]$q.z; g=$q.g })
    }
    if($skip -gt 0){ Log ("跳过 {0} 个不可达点" -f $skip) }

    $script:run = $true
    $script:chunkCount = 0; $script:badCount = 0
    Log ("=== 运行路径：{0} 点（{1}）===" -f $src.Count, $(if($src -eq $script:path){"插补路径"}else{"取点序列"}))
    $f0 = $src[0]
    $dz0 = [double]$f0.z - $script:cur.z
    Log ("起点对照：当前 z={0:N1} mm，路径首点 z={1:N1} mm，差 {2:+0.0;-0.0} mm" -f $script:cur.z, [double]$f0.z, $dz0)
    if([math]::Abs($dz0) -gt 30){ Log ("  ⚠ 起点与首点相差 {0:N0} mm，运行会先升降到首点高度" -f [math]::Abs($dz0)) }
    Log ("首点 Z 步数变化 {0} 步（正=上升）" -f ([int][math]::Round($dz0*$SPMM_Z)))

    $prevT1=$script:cur.th1; $prevT2=$script:cur.th2; $prevT3=$script:cur.th3; $prevZ=$script:cur.z
    $accD1=0; $accD2=0; $accD3=0; $accD4=0; $accN=0
    $curT1=$prevT1; $curT2=$prevT2; $curT3=$prevT3; $curZ=$prevZ

    foreach($j in $jt){
        if(-not $script:run){ break }
        if($null -eq $j){ continue }

        $s1=[int][math]::Round(($j.t1-$prevT1)*$SPD_TH1)
        $s2=[int][math]::Round(($j.t2-$prevT2)*$SPD_TH2)
        $s3=[int][math]::Round(($j.t3-$prevT3)*$SPD_TH3)
        $s4=[int][math]::Round(($j.z -$prevZ )*$SPMM_Z)
        $hasG = [bool]$j.g
        $rev = (($s1 -ne 0 -and $accD1 -ne 0 -and [math]::Sign($s1) -ne [math]::Sign($accD1)) -or
                ($s2 -ne 0 -and $accD2 -ne 0 -and [math]::Sign($s2) -ne [math]::Sign($accD2)) -or
                ($s3 -ne 0 -and $accD3 -ne 0 -and [math]::Sign($s3) -ne [math]::Sign($accD3)) -or
                ($s4 -ne 0 -and $accD4 -ne 0 -and [math]::Sign($s4) -ne [math]::Sign($accD4)))

        # 换向：先把已有块走完停稳，再继续
        if($rev -and $accN -gt 0){
            SendChunk $accD1 $accD2 $accD3 $accD4
            $script:chunkCount++
            $st = WaitArriveJ $curT1 $curT2 $curT3 $curZ 20000
            if($st -ne 'ok'){ $script:badCount++; Log ("  ⚠ 换向点未到位（{0}）" -f $st) }
            $accD1=0;$accD2=0;$accD3=0;$accD4=0;$accN=0
            if(-not $script:run){ break }
        }

        $accD1+=$s1; $accD2+=$s2; $accD3+=$s3; $accD4+=$s4; $accN++
        $prevT1=$j.t1; $prevT2=$j.t2; $prevT3=$j.t3; $prevZ=$j.z
        $curT1=$j.t1; $curT2=$j.t2; $curT3=$j.t3; $curZ=$j.z

        # 夹爪点：走到此点停稳后执行动作
        if($hasG){
            SendChunk $accD1 $accD2 $accD3 $accD4
            $script:chunkCount++
            $accD1=0;$accD2=0;$accD3=0;$accD4=0;$accN=0
            $st = WaitArriveJ $curT1 $curT2 $curT3 $curZ 20000
            if($st -ne 'ok'){ $script:badCount++; Log ("  ⚠ 夹爪点未到位（{0}）" -f $st) }
            if($script:run){
                Log ("  ★ 夹爪动作 {0}：X={1:N1} Y={2:N1} Z={3:N1}" -f $j.g,$j.t1,$j.t2,$j.t3)
                Send-Cmd $j.g
                Start-Sleep -Milliseconds 900
            }
            continue
        }

        # 满 16 点→续发下一块（不等停，靠固件队列衔接）
        if($accN -ge 16){
            SendChunk $accD1 $accD2 $accD3 $accD4
            $script:chunkCount++
            $accD1=0;$accD2=0;$accD3=0;$accD4=0;$accN=0
        }
    }

    if($accN -gt 0 -and $script:run){
        SendChunk $accD1 $accD2 $accD3 $accD4
        $script:chunkCount++
        $st = WaitArriveJ $curT1 $curT2 $curT3 $curZ 20000
        if($st -ne 'ok'){ $script:badCount++ }
    }
    $script:run=$false
    Log ("=== 结束：{0} 段连续运动，{1} 处未到位 ===" -f $script:chunkCount,$script:badCount)
})
$bStop2.Add_Click({ $script:run=$false; Send-Cmd "S"; Log "*** 轨迹停止 ***" })

# ---- 取点 / 路径生成 ----
$script:path = $null
# ---- 轨迹数据辅助 ----
function P2S($p){
    $tag = switch($p.g){ 'GO'{"展"} 'GC'{"收"} 'GH'{"中"} default{"  "} }
    return ("{0,7:N1} {1,7:N1} {2,6:N1}  {3}" -f $p.x, $p.y, $p.z, $tag)
}
function Refresh-List {
    $lstP.BeginUpdate()
    $lstP.Items.Clear()
    for($i=0;$i -lt $script:prog.Count;$i++){
        [void]$lstP.Items.Add(("{0,2}. " -f ($i+1)) + (P2S $script:prog[$i]))
    }
    $lstP.EndUpdate()
    $script:lastPose = ''
    try { Draw3D $script:cur.th1 $script:cur.th2 $script:cur.th3 $script:cur.z } catch { }
}
function AddPoint([double]$x,[double]$y,[double]$z,[string]$g){
    [void]$script:prog.Add([pscustomobject]@{ x=$x; y=$y; z=$z; g=$g })
    $script:path = $null          # 取点/改点后旧路径失效，需重新生成
    try { UpdateSmpLabel } catch { }
    Refresh-List
}
function UpdateSmpLabel {
    $pt = if($script:path){ ("{0} 点" -f $script:path.Count) } else { "未生成（请点②）" }
    $lblSmp.Text = ("已取 {0} 点 ｜ 路径 {1}" -f $script:prog.Count, $pt)
}
$bTake.Add_Click({
    $p = FK $script:cur.th1 $script:cur.th2 $script:cur.th3
    $g = switch($cbPtGrip.SelectedIndex){ 1{"GO"} 2{"GC"} 3{"GH"} default{""} }
    AddPoint $p[0] $p[1] $script:cur.z $g
    UpdateSmpLabel
    Log ("取点 {0}: X={1:N1} Y={2:N1} Z={3:N1}  r={4:N1}" -f $script:prog.Count,$p[0],$p[1],$script:cur.z,$p[2])
})
$bGen.Add_Click({
    if($script:prog.Count -lt 2){ Log "至少需要 2 个点才能生成路径"; return }
    $st = [double]$tbGenStep.Text
    if($st -lt 0.5){ $st = 0.5 }
    $path = New-Object System.Collections.ArrayList
    $total = 0.0
    for($i=0;$i -lt $script:prog.Count-1;$i++){
        $a = $script:prog[$i]; $b = $script:prog[$i+1]
        $dx=$b.x-$a.x; $dy=$b.y-$a.y; $dz=$b.z-$a.z
        $d = [math]::Sqrt($dx*$dx + $dy*$dy + $dz*$dz)
        $total += $d
        $n = [int][math]::Ceiling($d / $st); if($n -lt 1){ $n = 1 }
        for($k=0;$k -lt $n;$k++){
            $u = $k / [double]$n
            $gg = if($k -eq ($n-1)){ $b.g } else { '' }
              [void]$path.Add([pscustomobject]@{ x=$a.x+$dx*$u; y=$a.y+$dy*$u; z=$a.z+$dz*$u; g=$gg })
        }
    }
    $script:path = $path
    UpdateSmpLabel
    $script:lastPose = ''
    try { Draw3D $script:cur.th1 $script:cur.th2 $script:cur.th3 $script:cur.z } catch { }
    Log ("已生成路径 {0} 点：源点 {1} 个，总长 {2:N1} mm，步长 {3:N1} mm" -f $path.Count,$script:prog.Count,$total,$st)
})
$bGenClr.Add_Click({
    $script:prog.Clear(); $script:path = $null; Refresh-List; UpdateSmpLabel
    Log "已清空取点与路径"
})
# 存盘 / 读盘
$bSave.Add_Click({
    $dlg=New-Object System.Windows.Forms.SaveFileDialog
    $dlg.Filter="轨迹文件 (*.traj)|*.traj|文本 (*.txt)|*.txt"
    $dlg.FileName="scara_path_$(Get-Date -Format yyyyMMdd_HHmm).traj"
    if($dlg.ShowDialog() -eq 'OK'){
        $lines = $script:prog | ForEach-Object { "{0:F3}`t{1:F3}`t{2:F3}`t{3}" -f $_.x,$_.y,$_.z,$_.g }
        [IO.File]::WriteAllLines($dlg.FileName, [string[]]$lines, (New-Object System.Text.UTF8Encoding($false)))
        Log ("已存盘: {0}（{1} 点）" -f $dlg.FileName, $script:prog.Count)
    } })
$bLoad.Add_Click({
    $dlg=New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Filter="轨迹文件 (*.traj)|*.traj|文本 (*.txt)|*.txt"
    if($dlg.ShowDialog() -eq 'OK'){
        $script:prog.Clear()
        foreach($ln in [IO.File]::ReadAllLines($dlg.FileName)){
            if(-not $ln.Trim()){ continue }
            $a = $ln -split "`t"
            if($a.Count -ge 3){
                $g = if($a.Count -ge 4){ $a[3].Trim() } else { '' }
                [void]$script:prog.Add([pscustomobject]@{ x=[double]$a[0]; y=[double]$a[1]; z=[double]$a[2]; g=$g })
            }
        }
        Refresh-List
        Log ("已读盘: {0}（{1} 点）" -f $dlg.FileName, $script:prog.Count)
    } })

# ===== 3D 绘制 =====
$script:lastPose=''
function Draw3D([double]$t1,[double]$t2,[double]$t3,[double]$z){
    $w=$pb3d.Width; $h=$pb3d.Height
    if($w -le 10 -or $h -le 10){ return }
    $bmp=New-Object System.Drawing.Bitmap $w,$h
    $g=[System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode=[System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.Clear([System.Drawing.Color]::FromArgb(15,16,19))

    # ---- 视角 ----
    $az=$script:az; $el=$script:el
    $caz=[math]::Cos((D2R $az)); $saz=[math]::Sin((D2R $az))
    $cel=[math]::Cos((D2R $el)); $sel=[math]::Sin((D2R $el))
    $S=[math]::Min($w/520.0, $h/520.0) * $script:zoom
    $cx=$w*0.50; $cy=$h*0.58

    $proj = {
        param($x,$y,$zz)
        $xr = $x*$caz - $y*$saz
        $yr = $x*$saz + $y*$caz
        $sx = $cx + $xr*$S
        $sy = $cy + $yr*$sel*$S - $zz*$cel*$S
        return ,@([single]$sx,[single]$sy)
    }

    $penGrid = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(38,42,50)),1
    $penEnv  = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(45,70,95)),1
    $penEnv2 = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(60,110,70)),1
    $penBase = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(90,95,110)),2
    $penCol  = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(150,150,160)),4
    $penArm1 = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(210,145,60)),6
    $penArm2 = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(60,150,200)),6
    $penPath = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(120,200,120)),2
    $fnt  = New-Object System.Drawing.Font("Consolas",8)
    $fntT = New-Object System.Drawing.Font("Microsoft YaHei",8)
    $brW  = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::White)
    $brG  = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(140,220,140))
    $brY  = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(255,200,70))
    $brC  = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(120,200,255))

    # ---- 地面网格 ----
    $xm = -250.0; $xp = 250.0; $z0 = 0.0
    for($i=$xm;$i -le $xp;$i+=50){
        $a=& $proj $i $xm $z0; $b=& $proj $i $xp $z0
        $g.DrawLine($penGrid,$a[0],$a[1],$b[0],$b[1])
        $a=& $proj $xm $i $z0; $b=& $proj $xp $i $z0
        $g.DrawLine($penGrid,$a[0],$a[1],$b[0],$b[1])
    }

    # ---- 工作空间包络（内 50 / 外 250）----
    foreach($rr in @(50,250)){
        $pen = if($rr -eq 50){ $penEnv2 } else { $penEnv }
        $px=@(); $py=@()
        for($d=0;$d -le 360;$d+=10){
            $qx = $rr*[math]::Cos((D2R $d))
            $qy = $rr*[math]::Sin((D2R $d))
            $q=& $proj $qx $qy $z0
            $px+=$q[0]; $py+=$q[1]
        }
        $g.DrawPolygon($pen, [System.Drawing.PointF[]]@(for($k=0;$k -lt $px.Count;$k++){ New-Object System.Drawing.PointF($px[$k],$py[$k]) }))
    }

    # ---- 坐标轴 +X / +Y ----
    $penAxX = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(170,90,90)),2
    $penAxY = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(90,170,110)),2
    $o  = & $proj $z0 $z0 $z0
    $xx = & $proj 260.0 $z0 $z0
    $yy = & $proj $z0 260.0 $z0
    $g.DrawLine($penAxX, $o[0],$o[1], $xx[0],$xx[1])
    $g.DrawLine($penAxY, $o[0],$o[1], $yy[0],$yy[1])
    $g.DrawString("+X", $fntT, (New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(220,120,120))), $xx[0]+3, $xx[1]-7)
    $g.DrawString("+Y", $fntT, (New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(120,210,150))), $yy[0]+3, $yy[1]-7)
    # 图例已并入左上数据区

    # ---- 基座 ----
    $base0 = & $proj 0 0 0
    $g.DrawEllipse($penBase, $base0[0]-52*$S, $base0[1]-52*$sel*$S, 104*$S, 104*$sel*$S)

    # ---- 立柱（升降）----
    $top = & $proj 0 0 $z
    $g.DrawLine($penCol, $base0[0],$base0[1], $top[0],$top[1])

    # ---- 连杆（完整 2R：肘部与末端各自计算，不再共线）----
    $fk = FK $t1 $t2 $t3
    $tipx = [double]$fk[0]; $tipy = [double]$fk[1]; $r = [double]$fk[2]
    $ek = FKElbow $t1 $t2
    $elbx = [double]$ek[0]; $elby = [double]$ek[1]
    $e  = & $proj $elbx $elby $z
    $tp = & $proj $tipx $tipy $z
    $g.DrawLine($penArm1, $top[0],$top[1], $e[0],$e[1])
    $g.DrawLine($penArm2, $e[0],$e[1], $tp[0],$tp[1])
    $g.FillEllipse($brW, $e[0]-4, $e[1]-4, 8, 8)
    $g.FillEllipse($brY, $tp[0]-5, $tp[1]-5, 10, 10)

    # ---- 腕部 / 末端执行器朝向（θ1+θ2+θ3）----
    $wa = (D2R (FKWrist $t1 $t2 $t3))
    $glen = 40.0
    $gx = $tipx + $glen*[math]::Cos($wa)
    $gy = $tipy - $glen*[math]::Sin($wa)
    $gp = & $proj $gx $gy $z
    $penWr = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(200,110,200)),5
    $g.DrawLine($penWr, $tp[0],$tp[1], $gp[0],$gp[1])
    # 夹爪两指
    $f1 = (D2R ((FKWrist $t1 $t2 $t3) + 30)); $f2 = (D2R ((FKWrist $t1 $t2 $t3) - 30))
    $p1 = & $proj ($gx + 14*[math]::Cos($f1)) ($gy - 14*[math]::Sin($f1)) $z
    $p2 = & $proj ($gx + 14*[math]::Cos($f2)) ($gy - 14*[math]::Sin($f2)) $z
    $g.DrawLine($penWr, $gp[0],$gp[1], $p1[0],$p1[1])
    $g.DrawLine($penWr, $gp[0],$gp[1], $p2[0],$p2[1])

    # ---- 轨迹预览 ----
    try {
        $preview = if($script:path -and $script:path.Count -gt 0){ $script:path } else { $script:prog }
        if($preview -and $preview.Count -gt 0){
            $pts = New-Object System.Collections.ArrayList
            foreach($pp in $preview){
                $q = & $proj $pp.x $pp.y $pp.z
                [void]$pts.Add((New-Object System.Drawing.PointF($q[0],$q[1])))
            }
            if($pts.Count -ge 2){ $g.DrawLines($penPath, [System.Drawing.PointF[]]$pts.ToArray()) }
            foreach($q in $pts){ $g.FillEllipse($brC, $q.X-2.5, $q.Y-2.5, 5, 5) }
        }
    } catch { }

    # ---- 三轴数据（分列对齐）----
    $pos1=[int][math]::Round($t1*$SPD_TH1); $pos2=[int][math]::Round($t2*$SPD_TH2)
    $pos3=[int][math]::Round($t3*$SPD_TH3); $pos4=[int][math]::Round($z*$SPMM_Z)
    $m1=$LIM_TH1-[math]::Abs($t1); $m2=$LIM_TH2-[math]::Abs($t2); $m3=$LIM_TH3-[math]::Abs($t3)
    $mz=[math]::Min($z-$Z_MIN, $Z_MAX-$z)
    $brWt  = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(215,225,235))
    $brDim = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(125,134,150))
    $brWarn= New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(230,150,70))
    $fntTb = New-Object System.Drawing.Font("Consolas",7.5)
    # 表头
    $g.DrawString("▍轴",    $fntTb, $brDim, 8, 6)
    $g.DrawString("角度",    $fntTb, $brDim, 40, 6)
    $g.DrawString("步数",    $fntTb, $brDim, 108, 6)
    $g.DrawString("限位余量", $fntTb, $brDim, 176, 6)
    # 四行
    $rows = @(
      @("θ1", ("{0,7:N1}°" -f $t1), ("{0,8}" -f $pos1), ("{0,6:N1}°" -f $m1), $m1, 8,  22),
      @("θ2", ("{0,7:N1}°" -f $t2), ("{0,8}" -f $pos2), ("{0,6:N1}°" -f $m2), $m2, 8,  42),
      @("θ3", ("{0,7:N1}°" -f $t3), ("{0,8}" -f $pos3), ("{0,6:N1}°" -f $m3), $m3, 8,  62),
      @("z",  ("{0,7:N1}mm" -f $z), ("{0,8}" -f $pos4), ("{0,6:N1}mm" -f $mz), $mz, 5, 82)
    )
    foreach($row in $rows){
      $br = if($row[4] -lt $row[5]){ $brWarn } else { $brWt }
      $g.DrawString($row[0], $fntTb, $brDim, 10, $row[6])
      $g.DrawString($row[1], $fntTb, $br,    34, $row[6])
      $g.DrawString($row[2], $fntTb, $brWt,  98, $row[6])
      $g.DrawString($row[3], $fntTb, $br,   172, $row[6])
    }
    # 末端与腕部
    $g.DrawString(("r {0:N1}mm   X {1:N1}   Y {2:N1}" -f $r,$tipx,$tipy), $fntTb, $brG, 10, 106)
    $g.DrawString(("腕向 {0:N1}°   L1 {1:N0}   L2 {2:N0}" -f (FKWrist $t1 $t2 $t3), $script:L1, $script:L2), $fntTb, $brDim, 10, 122)
    $g.DrawString("俯视顺时针为正 (+θ → -Y)", $fntTb, $brDim, 10, 138)
    $g.DrawString(("视角 az {0:N0}° el {1:N0}° x{2:N2}" -f $az,$el,$script:zoom), $fnt, $brDim, 8, $h-20)
    $g.DrawString(("轨迹 {0} 点" -f $(if($script:path){$script:path.Count}else{$script:prog.Count})), $fnt,
                  (New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(120,200,120))), $w-80, 8)
    # ---- 标尺 ----
    $s1 = & $proj 0 0 0; $s2 = & $proj 50 0 0
    $g.DrawLine($penBase, $s1[0], $h-12, $s2[0], $h-12)
    $g.DrawString("50mm", $fnt, $brG, $s2[0]+4, $h-22)

    # ---- 四角括角（方舟式 HUD 边框）----
    $penC = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(210,232,85,43)),2
    $CL = 20
    $g.DrawLine($penC, 3, 3, 3+$CL, 3);        $g.DrawLine($penC, 3, 3, 3, 3+$CL)
    $g.DrawLine($penC, $w-4, 3, $w-4-$CL, 3);  $g.DrawLine($penC, $w-4, 3, $w-4, 3+$CL)
    $g.DrawLine($penC, 3, $h-4, 3+$CL, $h-4);  $g.DrawLine($penC, 3, $h-4, 3, $h-4-$CL)
    $g.DrawLine($penC, $w-4, $h-4, $w-4-$CL, $h-4); $g.DrawLine($penC, $w-4, $h-4, $w-4, $h-4-$CL)

    $g.Dispose()
    if($pb3d.Image){ $pb3d.Image.Dispose() }
    $pb3d.Image = $bmp
}

# ---- 3D 视角交互：拖动旋转 / 滚轮缩放 ----
$script:az = 45.0; $script:el = 32.0; $script:zoom = 1.0
$script:drag = $false; $script:dragX = 0; $script:dragY = 0
$pb3d.Add_MouseDown({
    $script:drag = $true; $script:dragX = $_.X; $script:dragY = $_.Y
    $pb3d.Cursor = [System.Windows.Forms.Cursors]::SizeAll })
$pb3d.Add_MouseUp({ $script:drag = $false; $pb3d.Cursor = [System.Windows.Forms.Cursors]::Default })
$pb3d.Add_MouseMove({
    if(-not $script:drag){ return }
    $dx = $_.X - $script:dragX; $dy = $_.Y - $script:dragY
    $script:dragX = $_.X; $script:dragY = $_.Y
    $script:az = ($script:az + $dx * 0.6) % 360
    $script:el = [math]::Max(5.0, [math]::Min(88.0, $script:el - $dy * 0.4))
    $script:lastPose = ''
    try { Draw3D $script:cur.th1 $script:cur.th2 $script:cur.th3 $script:cur.z } catch { } })
$f.Add_Shown({
    $script:lastPose = ''
    try { Draw3D $script:cur.th1 $script:cur.th2 $script:cur.th3 $script:cur.z }
    catch { [IO.File]::WriteAllText("D:\document\deepseek-harness\default-workspace\robot_design\firmware\tools\draw3d_err.txt", $_.Exception.ToString()) }
})
$pb3d.Add_MouseWheel({
    if($_.Delta -gt 0){ $script:zoom = [math]::Min(3.0, $script:zoom * 1.12) }
    else { $script:zoom = [math]::Max(0.35, $script:zoom / 1.12) }
    $script:lastPose = ''
    try { Draw3D $script:cur.th1 $script:cur.th2 $script:cur.th3 $script:cur.z } catch { } })
# 状态刷新
# ---- 单实例保护（命名互斥体，避免 WMI 查询卡顿）----
$script:mtx = New-Object System.Threading.Mutex($false, 'Global\SCARA_PANEL_MUTEX')
if(-not $script:mtx.WaitOne(0)){
    exit
}

$timer=New-Object System.Windows.Forms.Timer
$timer.Interval=50
$script:pending=0
$script:frameNo=0
$timer.Add_Tick({
    if(-not ($script:sp -and $script:sp.IsOpen)){ return }
    $buf=''
    try { while($script:sp.BytesToRead -gt 0){ $buf += [char]$script:sp.ReadByte() } } catch { }
    if($buf){
        foreach($ln in ($buf -split "`r?`n")){
            if($ln -match '^K (-?\d+) (-?\d+) (-?\d+) (-?\d+) (\d)'){
                $p1=[int]$Matches[1]; $p2=[int]$Matches[2]; $p3=[int]$Matches[3]; $p4=[int]$Matches[4]; $en=[int]$Matches[5]
                $t2=$p1/$SPD_TH2; $t1=$p2/$SPD_TH1; $z=$p3/$SPMM_Z; $t3=$p4/$SPD_TH3
                try { $p=FK $t1 $t2 $t3 } catch { $p=@(0.0,0.0,0.0) }
                $lblJ.Text=("θ1 {0,6:N1}°  θ2 {1,6:N1}°  θ3 {2,6:N1}°  z {3,6:N1}" -f $t1,$t2,$t3,$z)
                $lblC.Text=("X {0,7:N1}  Y {1,7:N1}  R {2,6:N1}  Z {3,6:N1} mm" -f $p[0],$p[1],$p[2],$z)
                $lblS.Text=("急停: 正常 (EN 硬件接地)" )
                $script:cur.th1=$t1; $script:cur.th2=$t2; $script:cur.th3=$t3; $script:cur.z=$z
                # 3D 数字孪生（姿态变化才重绘，避免每帧重建位图）
                $pose = ("{0:N1}|{1:N1}|{2:N1}|{3:N1}" -f $t1,$t2,$t3,$z)
                $script:frameNo++
                if(($pose -ne $script:lastPose) -or (($script:frameNo % 4) -eq 0)){
                    $script:lastPose = $pose
                    try { Draw3D $t1 $t2 $t3 $z } catch { }
                }
                # 数字孪生：滑块跟随实际位置
                try {
                    $zv = [int][math]::Round($z * 10)
                    if($zv -lt 0){ $zv = 0 }
                    if($zv -gt 1700){ $zv = 1700 }
                    $tbSlide.Value = $zv
                    $lblZmm.Text = ("{0:N1} mm" -f $z)
                } catch { }
                $script:pending=0
$script:frameNo=0
            }
            elseif($ln -match 'STAT'){ Log $ln }
        }
    }
    if($script:pending -lt 2){ try { $script:sp.Write("K`r`n"); $script:pending++ } catch { } }
})
$timer.Start()

$f.KeyPreview=$true
$f.Add_KeyDown({ if($_.KeyCode -eq 'Escape'){ $script:run=$false; Send-Cmd "S"; Log "*** ESC 急停（仅停止，不解锁）***" } })
$f.Add_FormClosing({ $timer.Stop(); if($script:sp -and $script:sp.IsOpen){ try { $script:sp.Close() } catch { } } })

$btnRefresh=MK "刷新" 340 8 48 30 $gray 9; $f.Controls.Add($btnRefresh)
$btnRefresh.Add_Click({
    $cbPort.Items.Clear()
    $plist=@(Ports)
    $script:portDesc=@{}
    foreach($d in $plist){ [void]$cbPort.Items.Add($d.Port); $script:portDesc[$d.Port]=$d.Desc }
    if($cbPort.Items.Count -gt 0){ $cbPort.SelectedIndex=0 }
    Log ("检测到 {0} 个串口: {1}" -f $plist.Count, (($plist | ForEach-Object { $_.Port }) -join ', '))
})
$plist=@(Ports)
$script:portDesc=@{}
foreach($d in $plist){ [void]$cbPort.Items.Add($d.Port); $script:portDesc[$d.Port]=$d.Desc }
if($cbPort.Items.Count -gt 0){ $cbPort.SelectedIndex=0 }
Log ("检测到的串口: " + $(if($plist.Count -gt 0){ (($plist | ForEach-Object { $_.Port }) -join ", ") }else{"无"}))
Log "四轴面板｜J1 θ2 1.111步/°(±120°)｜J2 θ1 13.33步/°(±120°)｜J3 z 3200步/mm(0~170)｜J4 θ3 1.111步/°(±120°)"
Log "先『连接』→ 点动或输入目标（EN 由硬件急停控制，无需软件使能）"
if(Test-Path $script:cfgBg){ [void](ApplyBg ([IO.File]::ReadAllText($script:cfgBg)).Trim()) }
[void]$f.ShowDialog()