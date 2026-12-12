#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_aiduanju.py —— 把 myzys.cc「成人AI短剧」整类抓全：
  1) 翻分类页 HTML 取缩略图（封面）
  2) 翻 WP REST 取正文里的 mp4/m3u8（剧集）
  3) 合并成 engine=static 的源，覆盖 src/myzys-aiduanju.json（@main 自动更新）
不注册、不登录、不碰人机验证，只读公开页面。
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import url2src as u2s  # noqa: E402
import publish as pub  # noqa: E402
import shard_wp  # noqa: E402

MIRRORS = ["https://fastly.jsdelivr.net", "https://gcore.jsdelivr.net",
           "https://cdn.jsdelivr.net", "https://jsd.onmicrosoft.cn"]


def crawl_covers(origin, slug, max_pages=130, budget=1800):
    """从分类列表页抓 文章URL -> 封面图"""
    cover_map = {}
    t0 = time.time()
    for page in range(1, max_pages + 1):
        if time.time() - t0 > budget:
            print("  封面：预算用完，已抓 %d 页" % (page - 1), flush=True)
            break
        url = "%s/category/%s" % (origin, slug) if page == 1 else \
              "%s/category/%s/page/%d" % (origin, slug, page)
        text, _, status, _ = u2s.http_get(url, timeout=180, referer=origin + "/")
        if not text:
            print("  封面：第 %d 页空，停" % page, flush=True)
            break
        root = u2s.parse_html(text)
        boxes = u2s.find_all(root, "posts.posts-item") or u2s.find_all(root, "div.posts-item")
        added = 0
        for box in boxes:
            links = u2s.find_all(box, "a[href]")
            if not links:
                continue
            href = urllib.parse.urljoin(url, links[0].attrs.get("href") or "")
            if not re.search(r"/\d+\.html", href):
                continue
            cov = ""
            for sel in ("img.lazyload", "img", "div.item-thumbnail img"):
                nodes = u2s.find_all(box, sel)
                if nodes:
                    cov = u2s._node_attr(nodes[0], ["data-src", "data-original", "src"])
                    if cov:
                        break
            if cov and href not in cover_map:
                cover_map[href] = urllib.parse.urljoin(origin + "/", cov)
                added += 1
        print("  封面：第 %d 页 +%d，累计 %d（%.0fs）" % (page, added, len(cover_map), time.time() - t0), flush=True)
        if not boxes:
            break
    return cover_map


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="yuyuyutyu/hg-src")
    ap.add_argument("--cat-id", type=int, default=2)
    ap.add_argument("--slug", default="aiduanju")
    ap.add_argument("--name", default="成人AI短剧")
    ap.add_argument("--want", type=int, default=1200, help="最多抓多少篇")
    ap.add_argument("--cover-pages", type=int, default=130)
    ap.add_argument("--budget", type=int, default=5400)
    ap.add_argument("--no-upload", action="store_true")
    args = ap.parse_args(argv)

    origin = "https://myzys.cc"
    t0 = time.time()
    print("[1/4] 抓封面（分类页）", flush=True)
    covers = crawl_covers(origin, args.slug, args.cover_pages, budget=min(2400, args.budget // 2))
    print("  封面数 %d" % len(covers), flush=True)

    print("[2/4] 抓剧集（REST）", flush=True)
    rows = shard_wp.wp_posts(origin, args.cat_id, args.want)
    print("  抓到 %d 篇有直链的" % len(rows), flush=True)

    print("[3/4] 合并", flush=True)
    filled = 0
    for r in rows:
        c = covers.get(r.get("url") or "")
        if c and not r.get("cover"):
            r["cover"] = c
            filled += 1
    print("  补上封面 %d / %d" % (filled, len(rows)), flush=True)

    hosts = []
    for r in rows:
        for u2 in [r.get("cover") or ""] + list(r.get("episodes") or []):
            net = urllib.parse.urlsplit(u2).netloc
            if net and net not in hosts:
                hosts.append(net)
    fname = "myzys-%s.json" % args.slug
    adapter = {
        "origin": origin, "engine": "static",
        "classes": [{"id": str(args.cat_id), "name": args.name}],
        "items": sorted(rows, key=lambda x: -int(x["id"] or 0)),
        "mediaHosts": hosts, "headers": {}, "siteTitle": args.name,
    }
    from types import SimpleNamespace
    opts = SimpleNamespace(
        update_urls=["%s/gh/%s@main/src/%s" % (m, args.repo, fname) for m in MIRRORS],
        name="梦影·%s" % args.name,
        source_id="com.url2src.myzys.%s" % args.slug,
        version=time.strftime("%Y.%m.%d"), author="url2src", sign_key="", key_id="")
    src = u2s.build_source(adapter, opts)
    src["manifest"]["network"]["publishOrigins"] = MIRRORS
    src["manifest"]["network"]["mediaOrigins"] = ["https://myzys.cc"] + ["https://" + h for h in hosts]
    body = json.dumps(src, ensure_ascii=False, indent=2).encode("utf-8")
    path = os.path.join("out_shards", fname)
    os.makedirs("out_shards", exist_ok=True)
    open(path, "wb").write(body)
    print("[4/4] 生成 %s：%d 条，%d KB，用时 %.0fs" % (fname, len(rows), len(body) // 1024, time.time() - t0), flush=True)

    if not args.no_upload:
        tok = os.environ.get("GITHUB_TOKEN")
        if not tok:
            print("  没有 GITHUB_TOKEN，未上传", flush=True)
            return 1
        gh = pub.GH(tok)
        ok, _ = gh.put_file(args.repo, "src/" + fname, body, "full: %s (%d)" % (args.name, len(rows)))
        print("  上传:", "OK" if ok else "FAIL", flush=True)
        if ok:
            u2s.http_get("https://purge.jsdelivr.net/gh/%s@main/src/%s" % (args.repo, fname), timeout=30)
    return 0


if __name__ == "__main__":
    sys.exit(main())