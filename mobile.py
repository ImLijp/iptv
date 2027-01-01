#!/usr/bin/env python3
"""在 tv.m3u 基础上插入移动 IPv6 线路,生成父母家用的 tv-mobile.m3u"""
import re
from update import fetch, parse, pick

SOURCES = [
    "https://raw.githubusercontent.com/vbskycn/iptv/refs/heads/master/tv/iptv6.m3u",
    "https://raw.githubusercontent.com/fanmingming/live/main/tv/m3u/ipv6.m3u",
]
MAX_MOBILE = 4  # 每个频道最多几条移动线路

def main():
    # 境外机器测不了 IPv6,这里只按地址筛选,不做检测
    mobile, seen = {}, set()
    for src in SOURCES:
        try:
            items = parse(fetch(src)[0].decode("utf-8", "ignore"))
        except Exception as e:
            print("源下载失败:", src, e)
            continue
        for it in items:
            url = it["url"].split("$")[0]
            key = pick(it, {})
            if key and "//[2409:" in url and url not in seen:
                seen.add(url)
                mobile.setdefault(key, []).append({**it, "url": url})

    old = open("tv.m3u", encoding="utf-8").read()
    channels = {}
    for it in parse(old):
        name = re.sub(r" 备\d+| \(未验证\)", "", it["name"])
        group = it["attrs"].get("group-title", "自选")
        channels.setdefault((group, name), []).append(it)
    for key in mobile:
        channels.setdefault(key, [])

    out = [old.splitlines()[0]]
    for (group, name), original in channels.items():
        new = mobile.get((group, name), [])[:MAX_MOBILE]
        # 浙江官方线路在父母家已确认很快,保持排在前面
        fast = any("cztv" in i["url"] for i in original)
        lines = original + new if fast else new + original
        for n, it in enumerate(lines):
            label = name + (f" 备{n}" if n else "")
            logo = it["attrs"].get("tvg-logo", "")
            out += [f'#EXTINF:-1 tvg-name="{label}" tvg-logo="{logo}" group-title="{group}",{label}',
                    *it["opts"], it["url"]]
    open("tv-mobile.m3u", "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("含移动线路的频道:", len(mobile))

if __name__ == "__main__":
    main()
