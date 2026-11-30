# -*- coding: utf-8 -*-
"""fetch_esp32_pkgs.py -- 通过镜像预下载 ESP32 核心所需的全部工具包到 arduino-cli 缓存目录"""
import json
import os
import sys
import urllib.request
import ssl

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "tools_bin", "esp32_index_local.json")
STAGING = os.path.join(os.environ["LOCALAPPDATA"], "Arduino15", "staging", "packages")

MIRROR = "https://gh-proxy.com/"


def ver_key(v):
    parts = []
    for p in v.replace("-", ".").split("."):
        parts.append(int(p) if p.isdigit() else 0)
    return parts


def dl(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 1024:
        print("  已存在，跳过:", os.path.basename(dest))
        return True
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            last = 0
            while True:
                chunk = r.read(262144)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total and got - last > total // 10:
                    last = got
                    print("    %5.1f%%  %d/%d MB" % (got * 100.0 / total, got >> 20, total >> 20))
        os.replace(tmp, dest)
        print("  完成:", os.path.basename(dest), "%.1f MB" % (os.path.getsize(dest) / 1048576))
        return True
    except Exception as e:
        print("  失败:", os.path.basename(dest), e)
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass
        return False


def main():
    os.makedirs(STAGING, exist_ok=True)
    with open(INDEX, "r", encoding="utf-8") as f:
        data = json.load(f)

    pkg = None
    for p in data["packages"]:
        if p["name"] == "esp32":
            pkg = p
            break
    if not pkg:
        print("索引中没有 esp32 包")
        return 1

    # 选最新平台
    plats = sorted(pkg["platforms"], key=lambda x: ver_key(x["version"]))
    plat = plats[-1]
    print("目标平台版本:", plat["version"])
    print("平台包:", plat["archiveFileName"], "%.1f MB" % (int(plat["size"]) / 1048576))

    ok = 0
    total = 0

    # 1) 平台包
    total += 1
    if dl(plat["url"], os.path.join(STAGING, plat["archiveFileName"])):
        ok += 1

    # 2) 工具依赖
    tools_by_key = {}
    for t in pkg.get("tools", []):
        tools_by_key[(t["name"], t["version"])] = t

    need = []
    for dep in plat.get("toolsDependencies", []):
        key = (dep["name"], dep["version"])
        t = tools_by_key.get(key)
        if not t:
            print("  未找到工具条目:", key)
            continue
        for s in t["systems"]:
            host = s.get("host", "")
            if "x86_64-mingw32" in host or host in ("i686-mingw32", "x86_64-w64-mingw32"):
                need.append((t["name"], s))
                break

    print("需要 %d 个工具包" % len(need))
    for name, s in need:
        total += 1
        print("[%s] %s" % (name, s["archiveFileName"]))
        if dl(s["url"], os.path.join(STAGING, s["archiveFileName"])):
            ok += 1

    print()
    print("完成 %d / %d" % (ok, total))
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
