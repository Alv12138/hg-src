#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把多集条目拆成「一集一条」，彻底绕开宿主的选集组件。"""
import json
import os
import sys
import time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import url2src as u2s  # noqa: E402
import publish as pub  # noqa: E402

MIRRORS = ["https://fastly.jsdelivr.net", "https://gcore.jsdelivr.net",
           "https://cdn.jsdelivr.net", "https://jsd.onmicrosoft.cn"]


def main():
    src_path = sys.argv[1]
    out_name = sys.argv[2] if len(sys.argv) > 2 else "myzys-aiduanju-split.json"
    tag = sys.argv[3] if len(sys.argv) > 3 else ""
    repo = "yuyuyutyu/hg-src"

    d = json.load(open(src_path, encoding="utf-8"))
    code = d["code"]
    i = code.index("const CFG = ") + len("const CFG = ")
    cfg, _ = json.JSONDecoder().raw_decode(code[i:])
    items = cfg["items"]

    split = []
    for it in items:
        eps = it.get("episodes") or []
        base_id = int(it["id"])
        if len(eps) <= 1:
            split.append({"id": base_id, "title": it["title"],
                          "cover": it.get("cover", ""), "episodes": eps[:1]})
            continue
        for k, u in enumerate(eps):
            split.append({
                "id": base_id * 100 + k,
                "title": "%s · 第%d集" % (it["title"], k + 1),
                "cover": it.get("cover", ""),
                "episodes": [u],
            })
    print("原 %d 条 → 拆分后 %d 条" % (len(items), len(split)))

    def dump(rows, name):
        adapter = dict(cfg)
        adapter["items"] = rows
        opts = SimpleNamespace(
            update_urls=["%s/gh/%s@main/src/%s" % (m, repo, name) for m in MIRRORS],
            name=d["manifest"]["name"] + "（一集一条）",
            source_id=d["manifest"]["id"] + ".split",
            version=time.strftime("%Y.%m.%d"),
            author="url2src", sign_key="", key_id="")
        out = u2s.build_source(adapter, opts)
        out["manifest"]["network"] = d["manifest"]["network"]
        out["manifest"]["network"]["publishOrigins"] = MIRRORS
        return json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    # 先整包试，超过 1.7MB 就均分成多份
    whole = dump(split, out_name)
    parts = []
    if len(whole) <= 1700 * 1024:
        parts = [(out_name, whole)]
    else:
        n = 2
        while True:
            size = (len(split) + n - 1) // n
            chunks = [split[i:i + size] for i in range(0, len(split), size)]
            bodies = []
            for k, ch in enumerate(chunks):
                fname = out_name.replace(".json", "-%d.json" % (k + 1))
                bodies.append((fname, dump(ch, fname)))
            if all(len(b) <= 1700 * 1024 for _f, b in bodies) or n >= 6:
                parts = bodies
                break
            n += 1

    for fname, body in parts:
        path = os.path.join("out_shards", fname)
        open(path, "wb").write(body)
        print("生成 %s：%d 条，%d KB" % (fname, len(split), len(body) // 1024))

    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        print("没有 GITHUB_TOKEN，跳过上传")
        return 1
    gh = pub.GH(tok)
    for fname, body in parts:
        ok, _ = gh.put_file(repo, "src/" + fname, body, "split: %s" % fname)
        print("上传 %s:" % fname, "OK" if ok else "FAIL")
        if ok:
            u2s.http_get("https://purge.jsdelivr.net/gh/%s@main/src/%s" % (repo, fname), timeout=30)
    if tag:
        sha = gh.head_sha(repo, "main")
        gh.make_tag(repo, tag, sha)
    return 0


if __name__ == "__main__":
    sys.exit(main())