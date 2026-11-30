# -*- coding: utf-8 -*-
"""fetch_esp32_pkgs2.py -- 重新下载：优先取 host=x86_64-mingw32 的 Windows 变体"""
import json
import os
import sys
import urllib.request
import ssl

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "tools_bin", "esp32_index_local.json")
STAGING = os.path.join(os.environ["LOCALAPPDATA"], "Arduino15", "staging", "packages")


def dl(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 102400:
        print("  已存在:", os.path.basename(dest))
        return True
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    tmp = dest + ".part"
    try:
        with urllib.request.urlopen(req, timeout=180, context=ctx) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            last = -1
            while True:
                c = r.read(262144)
                if not c:
                    break
                f.write(c)
                got += len(c)
                pct = int(got * 100 / total) if total else 0
                if pct // 20 != last // 20:
                    last = pct
                    print("    %d%%  %d/%d MB" % (pct, got >> 20, total >> 20))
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
    pkg = next(p for p in data["packages"] if p["name"] == "esp32")

    # 选最新平台（按版本号排序）
    def key(v):
        return [int(x) if x.isdigit() else 0 for x in v.replace("-", ".").split(".")]
    plat = sorted(pkg["platforms"], key=lambda x: key(x["version"]))[-1]
    print("平台版本:", plat["version"])

    tools = {(t["name"], t["version"]): t for t in pkg["tools"]}
    ok = tot = 0

    # 平台包
    tot += 1
    print("[platform]", plat["archiveFileName"])
    if dl(plat["url"], os.path.join(STAGING, plat["archiveFileName"])):
        ok += 1

    for dep in plat["toolsDependencies"]:
        t = tools.get((dep["name"], dep["version"]))
        if not t:
            continue
        s = None
        for cand in t["systems"]:
            if cand["host"] == "x86_64-mingw32":
                s = cand
                break
        if s is None:
            for cand in t["systems"]:
                if "mingw" in cand["host"]:
                    s = cand
                    break
        if s is None:
            print("[skip]", dep["name"], "(无 Windows 版本)")
            continue
        tot += 1
        print("[%s] host=%s %s" % (dep["name"], s["host"], s["archiveFileName"]))
        if dl(s["url"], os.path.join(STAGING, s["archiveFileName"])):
            ok += 1

    print("\n完成 %d / %d" % (ok, tot))
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(main())
