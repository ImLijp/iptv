#!/usr/bin/env python3
"""每周在 GitHub 上寻找候选直播源,只写报告 candidates.md,不自动启用"""
import datetime, json, os, random, re, time
from urllib.parse import quote
import update as u

API = "https://api.github.com"
BAD = re.compile(r"成人|午夜|伦理|情色|博彩|赌|adult|xxx|18\+", re.I)

def api(path):
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    return json.loads(u.fetch(API + path, headers)[0])

def check(url):
    """返回 (可用数, 抽查数, 央视卫视条目数),不合格返回 None"""
    items = u.parse(u.fetch(url, limit=3_000_000)[0].decode("utf-8", "ignore"))
    if any(BAD.search(i["name"] + i["attrs"].get("group-title", "")) for i in items):
        return None
    cn = [i for i in items if re.search(r"CCTV|卫视", i["name"], re.I)]
    if len(cn) < 10:
        return None
    sample = random.sample(cn, min(20, len(cn)))
    with u.cf.ThreadPoolExecutor(10) as pool:
        ok = sum(t is not None for t in pool.map(u.probe, sample))
    return ok, len(sample), len(cn)

def main():
    since = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()
    repos = {}
    for q in ("iptv m3u", "直播源", "iptv cctv"):
        try:
            res = api(f"/search/repositories?q={quote(q + ' pushed:>' + since)}&sort=stars&per_page=10")
            for r in res["items"]:
                repos[r["full_name"]] = r
        except Exception as e:
            print("搜索失败:", q, e)
    repos.pop(os.getenv("GITHUB_REPOSITORY", ""), None)

    rows = []
    for name, r in list(repos.items())[:25]:
        try:
            branch = r["default_branch"]
            tree = api(f"/repos/{name}/git/trees/{quote(branch)}?recursive=1")["tree"]
            files = [f["path"] for f in tree
                     if f["path"].lower().endswith(".m3u") and f.get("size", 0) < 3_000_000]
            for path in files[:4]:
                url = f"https://raw.githubusercontent.com/{name}/{quote(branch)}/{quote(path)}"
                if url in u.CFG["sources"]:
                    continue
                got = check(url)
                if got and got[0]:
                    rows.append((got[0] / got[1], got[2], got, name, r["stargazers_count"], url))
        except Exception as e:
            print("跳过:", name, e)
        time.sleep(1)

    rows.sort(reverse=True)
    out = ["# 候选直播源", "",
           f"生成时间: {datetime.date.today()} (检测位置在境外时,结果不代表国内)", "",
           "启用前请先用 VLC 抽查几个台,确认画面内容正常,再把地址加入 config.json 的 sources。", "",
           "| 抽查可用 | 央视/卫视条目 | 仓库 | Stars | 地址 |", "|---|---|---|---|---|"]
    for _, total, (ok, n, _), name, stars, url in rows[:10]:
        out.append(f"| {ok}/{n} | {total} | {name} | {stars} | `{url}` |")
    if not rows:
        out.append("| 本次没有找到合格的源 | | | | |")
    open("candidates.md", "w", encoding="utf-8").write("\n".join(out) + "\n")

if __name__ == "__main__":
    main()
