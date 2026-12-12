#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
shard_wp.py —— 把 WordPress 影视站按分类切成多个快照源（分片），推送到 GitHub，
源里的 updateUrls 指向 @main，之后每天覆盖同名文件即可自动更新。

用法：
    set GITHUB_TOKEN=ghp_xxx
    python shard_wp.py https://myzys.cc --repo yuyuyutyu/hg-src
    python shard_wp.py https://myzys.cc --repo yuyuyutyu/hg-src --per-cat 200 --cats 8 --budget 1200
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import url2src as u2s  # noqa: E402
import publish as pub  # noqa: E402

MIRRORS = ["https://fastly.jsdelivr.net", "https://gcore.jsdelivr.net",
           "https://cdn.jsdelivr.net", "https://jsd.onmicrosoft.cn"]


def wp_categories(origin, only=""):
    url = (origin + "/wp-json/wp/v2/categories?per_page=100"
           "&_fields=id,name,slug,count&orderby=count&order=desc")
    if only:
        url += "&slug=" + urllib.parse.quote(only.split(",")[0])
    for timeout in (150, 240):
        text, _, _, _ = u2s.http_get(url, timeout=timeout, referer=origin + "/")
        try:
            arr = json.loads(text or "[]")
        except Exception:
            arr = []
        cats = [c for c in arr if (c.get("count") or 0) > 0]
        if cats:
            if only:
                want = [x.strip() for x in only.split(",") if x.strip()]
                cats = [c for c in cats if c.get("slug") in want]
            return cats
    return []


def wp_posts(origin, cat_id, want):
    rows, page = [], 1
    while len(rows) < want and page <= 12:
        url = ("%s/wp-json/wp/v2/posts?categories=%s&per_page=100&page=%d"
               "&_fields=id,title,content,featured_media,link") % (origin, cat_id, page)
        text, _, status, _ = "", 0, 0, ""
        for _try in range(2):
            text, _, status, _ = u2s.http_get(url, timeout=240, referer=origin + "/")
            if text and text.strip().startswith("["):
                break
        if not text or not text.strip().startswith("["):
            break
        try:
            arr = json.loads(text)
        except Exception:
            break
        if not arr:
            break
        fids = [p.get("featured_media") for p in arr if p.get("featured_media")]
        covers = {}
        if fids:
            inc = ",".join(str(x) for x in fids[:100])
            mt, _, _, _ = u2s.http_get(
                "%s/wp-json/wp/v2/media?include=%s&per_page=100&_fields=id,source_url" % (origin, inc),
                timeout=90, referer=origin + "/")
            try:
                for m in json.loads(mt or "[]"):
                    covers[m.get("id")] = m.get("source_url", "")
            except Exception:
                pass
        for p in arr:
            html = ((p.get("content") or {}).get("rendered") or "")
            eps = []
            for u2 in re.findall(r"https?://[^\s\"'<>\\]+?\.(?:m3u8|mp4|flv)", html.replace("\\/", "/")):
                if u2 not in eps:
                    eps.append(u2)
            if not eps:
                continue
            title = re.sub(r"<[^>]+>", "", (p.get("title") or {}).get("rendered") or "").strip()
            rows.append({"id": p.get("id"), "title": title,
                         "cover": covers.get(p.get("featured_media"), ""),
                         "cate": str(cat_id), "url": p.get("link", ""), "episodes": eps})
            if len(rows) >= want:
                break
        page += 1
    return rows


def build(origin, cat, rows, repo, args):
    ref = "@main"
    fname = "myzys-%s.json" % cat["slug"]
    hosts = []
    for r in rows:
        for u2 in [r.get("cover") or ""] + list(r.get("episodes") or []):
            net = urllib.parse.urlsplit(u2).netloc
            if net and net not in hosts:
                hosts.append(net)
    adapter = {
        "origin": origin,
        "engine": "static",
        "classes": [{"id": str(cat["id"]), "name": cat["name"]}],
        "items": sorted(rows, key=lambda x: -int(x["id"] or 0)),
        "mediaHosts": hosts,
        "headers": {},
        "siteTitle": cat["name"],
    }
    opts = SimpleNamespace(
        update_urls=["%s/gh/%s%s/src/%s" % (m, repo, ref, fname) for m in MIRRORS],
        name="梦影·%s" % cat["name"],
        source_id="com.url2src.myzys.%s" % re.sub(r"[^a-z0-9]+", "", cat["slug"].lower()),
        version=time.strftime("%Y.%m.%d"),
        author=args.author,
        sign_key="", key_id="",
    )
    source = u2s.build_source(adapter, opts)
    source["manifest"]["network"]["publishOrigins"] = MIRRORS
    source["manifest"]["network"]["mediaOrigins"] = ["https://myzys.cc"] + ["https://" + h for h in hosts]
    return fname, json.dumps(source, ensure_ascii=False, indent=2).encode("utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="WordPress 站分片快照 → GitHub（@main 自动更新）")
    ap.add_argument("site")
    ap.add_argument("--repo", default="yuyuyutyu/hg-src")
    ap.add_argument("--dir", default="src")
    ap.add_argument("--per-cat", type=int, default=200, help="每个分类抓多少条")
    ap.add_argument("--cats", type=int, default=10, help="最多做几个分类")
    ap.add_argument("--budget", type=int, default=1500, help="总时间预算（秒）")
    ap.add_argument("--author", default="url2src")
    ap.add_argument("--out", default="out_shards")
    ap.add_argument("--token", default="")
    ap.add_argument("--only", default="", help="只做这些分类 slug（逗号分隔），如 aiduanju")
    ap.add_argument("--cat-id", default="", help="直接指定分类数字 id，跳过慢吞吞的分类查询")
    ap.add_argument("--cat-name", default="", help="配合 --cat-id 用的显示名")
    ap.add_argument("--cat-slug", default="", help="配合 --cat-id 用的文件名 slug")
    ap.add_argument("--dry", action="store_true", help="只生成不上传")
    args = ap.parse_args(argv)

    origin = u2s.normalize_origin(args.site)
    tok = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    gh = pub.GH(tok) if (tok and not args.dry) else None
    if not args.dry and not gh:
        print("没有 GITHUB_TOKEN")
        return 2
    os.makedirs(args.out, exist_ok=True)

    t0 = time.time()
    cats = wp_categories(origin, args.only)
    if args.cat_id:
        cats = [{"id": int(args.cat_id), "name": args.cat_name or ("分类" + args.cat_id),
                 "slug": args.cat_slug or ("cat" + args.cat_id), "count": 0}]
    print("分类数:", len(cats), flush=True)
    done = 0
    for cat in cats[: args.cats]:
        if time.time() - t0 > args.budget:
            print("时间预算用完，停。", flush=True)
            break
        print("[cat] %s (%s) 文章数=%s" % (cat["name"], cat["slug"], cat.get("count")), flush=True)
        try:
            rows = wp_posts(origin, cat["id"], args.per_cat)
        except Exception as e:
            print("  抓取失败:", e, flush=True)
            continue
        if len(rows) < 5:
            print("  跳过（只有 %d 条）" % len(rows), flush=True)
            continue
        fname, body = build(origin, cat, rows, args.repo, args)
        path = os.path.join(args.out, fname)
        open(path, "wb").write(body)
        print("  生成 %s (%d 条, %d KB)" % (fname, len(rows), len(body) // 1024), flush=True)
        if gh:
            ok, _ = gh.put_file(args.repo, "%s/%s" % (args.dir.strip("/"), fname), body,
                                "shard: %s (%d)" % (cat["name"], len(rows)))
            print("  上传:", "OK" if ok else "FAIL", flush=True)
            if ok:
                urllib_url = "https://purge.jsdelivr.net/gh/%s@main/%s/%s" % (args.repo, args.dir.strip("/"), fname)
                u2s.http_get(urllib_url, timeout=30)
        done += 1
    print("完成分片:", done, "用时 %.0fs" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())