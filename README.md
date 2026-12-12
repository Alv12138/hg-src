# hg-src · HGhubX 外置视频源

清理后的正式内容：两条能用的源 + 一套生成工具。

## 源（导入即用）

| 源 | 条数 | 地址 |
|---|---|---|
| 梦影 · 成人AI短剧（多集合一） | 1132 部 | `https://fastly.jsdelivr.net/gh/yuyuyutyu/hg-src@v34/src/myzys-aiduanju.json` |
| 梦影 · 成人AI短剧（逐集，分两半） | 3614 × 2 | `https://fastly.jsdelivr.net/gh/yuyuyutyu/hg-src@v36/src/myzys-aiduanju-split-1.json`<br>`https://fastly.jsdelivr.net/gh/yuyuyutyu/hg-src@v36/src/myzys-aiduanju-split-2.json` |
| 非凡资源（苹果CMS 接口） | 31 分类 | `https://fastly.jsdelivr.net/gh/yuyuyutyu/hg-src@v27/src/api-ffzyapi-com.json` |
| 360 资源（苹果CMS 接口） | 51 分类 | `https://fastly.jsdelivr.net/gh/yuyuyutyu/hg-src@v27/src/www-360zy-com.json` |

备用 CDN：把 `fastly` 换成 `gcore` / `cdn` / `jsd.onmicrosoft.cn`，路径不变。

## 自动更新

每天 **04:30** 定时任务跑 `tools/build_aiduanju.py`：翻 myzys.cc 的 114 页分类页取封面 + 12 页 REST 取剧集 → 合并 1132 条 → 覆盖 `src/myzys-aiduanju.json`。

- `@main` 那条地址会随缓存过期（约 12 小时）自动吃到新内容
- `@v34` 是固定快照，不随更新变化

## 已知限制

宿主（HGhubX 3.8.x）的「选集」面板只渲染自家 API 返回的剧集结构，外置源喂进去的 `episodes` / `lines` / `play_lines` 等各种形状都无法显示（能读出集数，格子空白）。已穷尽字段试探，结论是这条链路对外置源关闭。

- 多集剧：点开播第 1 集；要逐集就导 `split-1/2`（每集一张卡）
- 单集剧：完全正常

## 工具（tools/）

| 文件 | 作用 |
|---|---|
| `url2src.py` + `engine.js` | 通用生成器：探测站点 → 生成外置源 JSON（maccms / xml / json / html / static 五种引擎） |
| `build_aiduanju.py` | myzys「成人AI短剧」整类抓取（封面 + 剧集）+ 上传 |
| `shard_wp.py` | 按分类切快照源（备用） |
| `split_episodes.py` | 多集拆成一集一条，自动按 2MB 上限分卷 |
| `publish.py` / `publish.ps1` / `cred.cs` | 推送到 GitHub（从 Windows 凭据管理器取 token） |
| `url2src.bat` / `publish.bat` | Windows 双击使用 |
| `tests/` | 本地 mock 站 + Node host 模拟器，26 项断言 |

## 自测

```bash
python tools/tests/run_tests.py
```