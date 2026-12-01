/*
 * ESP32C3_SCARA_Bridge.ino
 * ------------------------------------------------------------
 * ESP32-C3 SuperMini 无线桥接（配 SCARA 四轴 + 夹爪固件 f103）
 *
 * 架构：
 *   手机浏览器 ──WiFi──> ESP32-C3(热点+网页) ──UART──> STM32F103 ──脉冲──> 驱动器
 *
 * 接线（全部 3.3V 逻辑，直连）：
 *   ESP32 GPIO4 (RX)  <-  STM32 PA9  (TX1)
 *   ESP32 GPIO5 (TX)  ->  STM32 PA10 (RX1)
 *   ESP32 GND         <-> STM32 GND     （必须共地）
 *   ESP32 5V          <-  STM32 板 5V   （或各自 USB 供电，共地即可）
 *
 * 使用：
 *   1. 手机连 WiFi：SCARA-ARM / 密码 12345678
 *   2. 浏览器打开 http://192.168.4.1
 *   3. 点按钮控制，或在下方的命令行输入任意固件指令（如 M2 1600）
 *
 * Arduino IDE 设置：
 *   开发板 = "ESP32C3 Dev Module"
 *   USB CDC On Boot = Enabled
 * ------------------------------------------------------------
 */

#include <WiFi.h>
#include <WebServer.h>

// ---------------- 配置 ----------------
const char* AP_SSID = "SCARA-ARM";
const char* AP_PASS = "12345678";

#define PIN_RX 4     // 接 STM32 PA9 (TX)
#define PIN_TX 5     // 接 STM32 PA10 (RX)

HardwareSerial SerialSTM(1);
WebServer server(80);

// ---------------- 页面 ----------------
const char PAGE_HTML[] PROGMEM = R"HTML(
<!DOCTYPE html><html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>SCARA 无线控制</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:#1a1c20;color:#eee;font-family:-apple-system,"Microsoft YaHei",sans-serif}
.hd{padding:12px 14px;background:#111317;display:flex;justify-content:space-between;align-items:center}
.hd b{font-size:17px}
.st{font-family:monospace;font-size:12px;color:#7fd8ff}
.wrap{padding:10px}
.row{display:flex;gap:8px;margin-bottom:8px}
button{flex:1;padding:16px 6px;font-size:15px;border:0;border-radius:10px;color:#fff;background:#3a3f48;font-weight:600}
button:active{filter:brightness(1.4)}
.go{background:#2f7d32}.bk{background:#8a6d1f}.z{background:#2c5aa0}.red{background:#a32a2a}
.gp{background:#1f6f78}
.card{background:#22262c;border-radius:12px;padding:10px;margin-bottom:10px}
.card h4{margin:0 0 8px;font-size:13px;color:#9aa4b2;font-weight:500}
pre{background:#14161a;border-radius:8px;padding:8px;font-size:11px;max-height:110px;overflow:auto;margin:0;color:#8ee08e;white-space:pre-wrap;word-break:break-all}
input{width:100%;padding:12px;border-radius:8px;border:1px solid #333a44;background:#14161a;color:#fff;font-size:14px;margin-bottom:8px}
</style></head><body>
<div class="hd"><b>SCARA 无线控制</b><span class="st" id="st">连接中…</span></div>
<div class="wrap">

<div class="card"><h4>底座 θ1（80 步/°）</h4>
 <div class="row"><button class="bk" onclick="c('M2 -400')">θ1 − 5°</button>
 <button class="bk" onclick="c('M2 400')">θ1 + 5°</button>
 <button class="bk" onclick="c('M2 -1600')">θ1 − 20°</button>
 <button class="bk" onclick="c('M2 1600')">θ1 + 20°</button></div></div>

<div class="card"><h4>大臂 θ2（2.222 步/°）</h4>
 <div class="row"><button class="bk" onclick="c('M1 -22')">θ2 − 10°</button>
 <button class="bk" onclick="c('M1 22')">θ2 + 10°</button>
 <button class="bk" onclick="c('M1 -89')">θ2 − 40°</button>
 <button class="bk" onclick="c('M1 89')">θ2 + 40°</button></div></div>

<div class="card"><h4>小臂 θ3（2.222 步/°）</h4>
 <div class="row"><button class="bk" onclick="c('M4 -22')">θ3 − 10°</button>
 <button class="bk" onclick="c('M4 22')">θ3 + 10°</button>
 <button class="bk" onclick="c('M4 -89')">θ3 − 40°</button>
 <button class="bk" onclick="c('M4 89')">θ3 + 40°</button></div></div>

<div class="card"><h4>升降 z（1600 步/mm）</h4>
 <div class="row"><button class="z" onclick="c('M3 -8000')">z − 5 mm</button>
 <button class="z" onclick="c('M3 8000')">z + 5 mm</button>
 <button class="z" onclick="c('M3 -24000')">z − 15 mm</button>
 <button class="z" onclick="c('M3 24000')">z + 15 mm</button></div></div>

<div class="card"><h4>夹爪</h4>
 <div class="row"><button class="gp" onclick="c('GO')">展开 GO</button>
 <button class="gp" onclick="c('GC')">收起 GC</button>
 <button class="gp" onclick="c('GH')">中位 GH</button></div></div>

<div class="card"><h4>系统</h4>
 <div class="row"><button class="go" onclick="c('E 1')">使能 E1</button>
 <button class="bk" onclick="c('E 0')">失能 E0</button>
 <button class="red" onclick="c('S')">停止 S</button>
 <button class="bk" onclick="q()">状态 P</button></div></div>

<div class="card"><h4>命令行（任意固件指令）</h4>
 <input id="cmd" placeholder="例如 M2 1600 / GO / P">
 <div class="row"><button class="go" onclick="run()">发送</button>
 <button class="bk" onclick="document.getElementById('cmd').value=''">清空</button></div>
 <pre id="log">就绪</pre></div>

</div>
<script>
const log=document.getElementById('log');
function put(s){log.textContent=s;log.scrollTop=log.scrollHeight;}
function c(cmd){fetch('/cmd?c='+encodeURIComponent(cmd)).then(r=>r.text()).then(t=>put('> '+cmd+'\n'+t)).catch(e=>put('ERR '+e));}
function run(){const v=document.getElementById('cmd').value.trim();if(v)c(v);}
document.getElementById('cmd').addEventListener('keydown',e=>{if(e.key==='Enter')run();});
function q(){fetch('/cmd?c=P').then(r=>r.text()).then(t=>{document.getElementById('st').textContent=t.replace(/\s+/g,' ').slice(0,60);put('> P\n'+t);});}
setInterval(()=>{fetch('/cmd?c=P').then(r=>r.text()).then(t=>{document.getElementById('st').textContent=t.replace(/\s+/g,' ').slice(0,60);}).catch(()=>{});},2500);
q();
</script></body></html>
)HTML";

// ---------------- UART 收发 ----------------
String ask(const String& cmd, uint32_t waitMs = 260) {
  while (SerialSTM.available()) SerialSTM.read();
  SerialSTM.print(cmd);
  SerialSTM.print("\r\n");
  uint32_t t0 = millis();
  String out = "";
  while (millis() - t0 < waitMs) {
    while (SerialSTM.available()) {
      char ch = (char)SerialSTM.read();
      if (ch == '\r') continue;
      out += ch;
    }
    if (out.indexOf('\n') >= 0) break;
    delay(2);
  }
  out.trim();
  return out;
}

void handleCmd() {
  if (!server.hasArg("c")) { server.send(400, "text/plain", "missing c"); return; }
  String cmd = server.arg("c");
  cmd.trim();
  if (cmd.length() == 0) { server.send(200, "text/plain", "empty"); return; }
  String rx = ask(cmd);
  Serial.print("[TX] "); Serial.print(cmd); Serial.print("  [RX] "); Serial.println(rx);
  server.send(200, "text/plain", rx.length() ? rx : "(no reply)");
}

void handleRoot() {
  server.send_P(200, "text/html; charset=utf-8", PAGE_HTML);
}

void setup() {
  Serial.begin(115200);            // USB CDC 调试
  SerialSTM.begin(115200, SERIAL_8N1, PIN_RX, PIN_TX);

  WiFi.mode(WIFI_AP);
  WiFi.softAP(AP_SSID, AP_PASS);

  server.on("/", handleRoot);
  server.on("/cmd", handleCmd);
  server.onNotFound(handleRoot);
  server.begin();

  Serial.println();
  Serial.println("==== SCARA ESP32-C3 Bridge ====");
  Serial.print("AP: "); Serial.println(AP_SSID);
  Serial.print("URL: http://"); Serial.println(WiFi.softAPIP());
  Serial.println("UART1: RX=GPIO4  TX=GPIO5  @115200");
}

void loop() {
  server.handleClient();

  // 串口 <-> USB 透传（便于电脑端调试）
  while (SerialSTM.available()) Serial.write(SerialSTM.read());
}
