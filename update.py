#!/usr/bin/env python3
"""抓取公开直播源 -> 检测可用性 -> 生成 tv.m3u(仅用标准库)"""
import concurrent.futures as cf
import json, os, re, sys, time, urllib.request
from urllib.parse import urljoin

UA = "Mozilla/5.0 (AppleTV) AppleCoreMedia/1.0"
CFG = json.load(open("config.json", encoding="utf-8"))
CJK = re.compile(r"[\u4e00-\u9fff]")

def fetch(url, headers=None, limit=20_000_000, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit), r.geturl()

def parse(text):
    items, info, opts = [], None, []
    for line in (l.strip() for l in text.splitlines()):
        if line.startswith("#EXTINF"):
            info, opts = line, []
        elif line.startswith("#EXTVLCOPT"):
            opts.append(line)
        elif line and not line.startswith("#") and info:
            attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', info))
            name = re.sub(r'[\w-]+="[^"]*"', "", info).split(",", 1)[-1].strip()
            items.append({"name": name, "attrs": attrs, "opts": opts, "url": line})
            info, opts = None, []
    return items

def chinese_names():
    """iptv-org 的中国频道多为英文名,用其数据库换成中文名"""
    try:
        data = json.loads(fetch("https://iptv-org.github.io/api/channels.json", limit=60_000_000)[0])
    except Exception as e:
        print("中文名数据库下载失败:", e)
        return {}
    out = {}
    for c in data:
        zh = next((n for n in c.get("alt_names") or [] if CJK.search(n)), None)
        if zh and c.get("country") in ("CN", "HK"):
            out[c["id"]] = zh
    return out

PINYIN = {"北京": "beijing|brtv", "河南": "henan", "浙江": "zhejiang", "湖南": "hunan",
          "山东": "shandong", "江苏": "jiangsu", "上海": "dragon|shanghai", "东方": "dragon",
          "安徽": "anhui", "广东": "guangdong", "河北": "hebei", "湖北": "hubei"}

def pick(it, zh):
    """白名单:only_satellite 非空时,只留央视和指定卫视"""
    key = classify(it, zh)
    wanted = CFG.get("only_satellite") or []
    if not key or not wanted or key[0] == "央视":
        return key
    if key[0] == "卫视":
        for p in wanted:
            if p in key[1] or (p in PINYIN and re.search(PINYIN[p], key[1], re.I)):
                return "卫视", p + "卫视"
    return None

EN = dict(p.split(":") for p in (
    "beijing:北京 tianjin:天津 hebei:河北 shanxi:山西 shaanxi:陕西 liaoning:辽宁 jilin:吉林 "
    "heilongjiang:黑龙江 jiangsu:江苏 zhejiang:浙江 anhui:安徽 jiangxi:江西 shandong:山东 henan:河南 "
    "hubei:湖北 hunan:湖南 guangdong:广东 guangxi:广西 hainan:海南 chongqing:重庆 sichuan:四川 "
    "guizhou:贵州 yunnan:云南 gansu:甘肃 qinghai:青海 ningxia:宁夏 xinjiang:新疆 tibet:西藏 "
    "shenzhen:深圳 bingtuan:兵团 yanbian:延边").split())

def unify(name):
    """英文卫视名换成中文,去掉 HD,便于合并重复频道"""
    m = re.match(r"(\w+) (?:Satellite (?:TV|Channel))", name, re.I)
    if m and m[1].lower() in EN:
        return EN[m[1].lower()] + "卫视"
    if name.lower() == "hunan tv":
        return "湖南卫视"
    return re.sub(r"(卫视)\s*(HD|高清)$", r"\1", name)

def classify(it, zh):
    """返回 (分组, 显示名),不需要的频道返回 None"""
    name = unify(re.sub(r"\s*[\(\[].*?[\)\]]", "", it["name"]).strip())
    cid = it["attrs"].get("tvg-id", "").split("@")[0]
    if any(k.lower() in name.lower() for k in CFG["block_keywords"]):
        return None
    m = re.match(r"CCTV[- ]?(\d{1,2})(\+|K)?(?!\d)", name, re.I)
    if m:
        return "央视", f"CCTV-{int(m[1])}{(m[2] or '').upper()}"
    for k in CFG["international"]:
        if re.search(rf"(?<![A-Za-z]){re.escape(k)}(?![A-Za-z])", name, re.I):
            return "国际", name
    show = unify(name if CJK.search(name) else zh.get(cid, name))
    country = cid.rsplit(".", 1)[-1]
    if "卫视" in show or (country == "cn" and "satellite" in name.lower()):
        return "卫视", show
    if country == "cn" or CJK.search(name):
        keys = CFG["local_keywords"]
        if not keys or any(k.lower() in (name + show).lower() for k in keys):
            return "地方", show
    return None

def probe(it):
    """真正取到视频分片才算可用,返回耗时(秒),失败返回 None"""
    headers = {}
    for o in it["opts"]:
        k, _, v = o.partition(":")[2].partition("=")
        if k == "http-user-agent": headers["User-Agent"] = v
        if k == "http-referrer": headers["Referer"] = v
    start, url = time.time(), it["url"]
    try:
        for _ in range(4):
            body, url = fetch(url, headers, limit=65536, timeout=10)
            if not body.lstrip().startswith(b"#EXTM3U"):
                ok = len(body) > 1000 and b"<html" not in body[:500].lower()
                return time.time() - start if ok else None
            lines = [l.strip() for l in body.decode("utf-8", "ignore").splitlines()]
            media = [l for l in lines if l and not l.startswith("#")]
            if not media:
                return None
            is_master = any(l.startswith("#EXT-X-STREAM-INF") for l in lines)
            url = urljoin(url, media[0] if is_master else media[-1])
    except Exception:
        return None

def order(key):
    group, name = key
    num = re.search(r"\d+", name)
    return (["央视", "卫视", "地方", "国际"].index(group),
            int(num[0]) if group == "央视" and num else 99, name)

def main():
    items = []
    for src in CFG["sources"]:
        try:
            got = parse(fetch(src)[0].decode("utf-8", "ignore"))
            print(f"{len(got):5d}  {src}")
            items += got
        except Exception as e:
            print("源下载失败:", src, e)
    zh, channels, seen = chinese_names(), {}, set()
    for it in items:
        key = pick(it, zh)
        url = it["url"].split("#")[0].rstrip("?")
        same = re.sub(r"^https?://", "", url)          # 只差 http/https 或 ? 的算同一条
        bad = ".mp4" in url.lower() or any(b in url for b in CFG.get("block_urls", []))
        if key and not bad and same not in seen:
            seen.add(same)
            channels.setdefault(key, []).append(it)

    todo = [it for v in channels.values() for it in v]
    with cf.ThreadPoolExecutor(32) as pool:
        for it, t in zip(todo, pool.map(probe, todo)):
            it["time"] = t

    keep = CFG["keep_unverified_cn"] and os.getenv("KEEP_UNVERIFIED", "1") == "1"
    result, verified, backup = [], 0, 0
    for key in sorted(channels, key=order):
        good = sorted((i for i in channels[key] if i["time"] is not None), key=lambda i: i["time"])
        picked = good[:CFG["max_per_channel"]]
        if picked:
            verified += 1
        elif keep and key[0] != "国际":
            picked = channels[key][:1]   # 境外检测不通,国内未必不通
            backup += 1
        for n, it in enumerate(picked):
            label = key[1] + (f" 备{n}" if n else "") + ("" if good else " (未验证)")
            result.append((key[0], label, it))

    # 保险:结果异常偏少时保留旧列表,并让任务报错(GitHub 会发邮件)
    prev = parse(open("tv.m3u", encoding="utf-8").read()) if os.path.exists("tv.m3u") else []
    old = sum(1 for i in prev if pick(i, zh))   # 只比较现在仍需要的频道
    if not verified or len(result) < old * 0.5:
        sys.exit(f"结果异常({len(result)} 条,原有 {old} 条),保留旧列表")

    out = [f'#EXTM3U x-tvg-url="{CFG["epg"]}"' if CFG["epg"] else "#EXTM3U"]
    def add(group, label, it):
        logo = it["attrs"].get("tvg-logo", "")
        out.extend([f'#EXTINF:-1 tvg-name="{label}" tvg-logo="{logo}" group-title="{group}",{label}',
                    *it["opts"], it["url"]])
    for it in parse(open("custom.m3u", encoding="utf-8").read()):
        add(it["attrs"].get("group-title", "自选"), it["name"], it)
    for row in result:
        add(*row)
    open("tv.m3u", "w", encoding="utf-8").write("\n".join(out) + "\n")
    status = f"更新时间(UTC): {time.strftime('%Y-%m-%d %H:%M')}\n验证可用频道: {verified}\n未验证备用: {backup}\n"
    open("status.txt", "w", encoding="utf-8").write(status)
    print(status)

if __name__ == "__main__":
    main()
