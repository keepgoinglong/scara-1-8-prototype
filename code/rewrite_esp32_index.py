# -*- coding: utf-8 -*-
"""rewrite_esp32_index.py -- 把 ESP32 官方索引里的 GitHub 地址改写为镜像前缀"""
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tools_bin", "esp32_index_local.json")

SRC = "https://espressif.github.io/arduino-esp32/package_esp32_index.json"
MIRROR = "https://gh-proxy.com/"


def mirror(url):
    if isinstance(url, str) and url.startswith("https://github.com/"):
        return MIRROR + url
    return url


def main():
    print("下载官方索引 ...")
    with urllib.request.urlopen(SRC, timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))

    n_rew = 0
    for pkg in data.get("packages", []):
        for pf in pkg.get("platforms", []):
            if mirror(pf.get("url")) != pf.get("url"):
                pf["url"] = mirror(pf["url"])
                n_rew += 1
            for t in pf.get("toolsDependencies", []):
                pass
        for tool in pkg.get("tools", []):
            for sysd in tool.get("systems", []):
                u = sysd.get("url")
                if mirror(u) != u:
                    sysd["url"] = mirror(u)
                    n_rew += 1

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print("已改写 %d 个下载地址" % n_rew)
    print("输出:", OUT)

    # 抽查
    for pkg in data["packages"]:
        if pkg["name"] != "esp32":
            continue
        pf = pkg["platforms"][-1]
        print("最新平台版本:", pf["version"])
        print("平台地址:", pf["url"][:110])
        if pkg.get("tools"):
            s = pkg["tools"][0]["systems"][0]
            print("工具示例:", pkg["tools"][0]["name"], "->", s["url"][:110])


if __name__ == "__main__":
    main()
