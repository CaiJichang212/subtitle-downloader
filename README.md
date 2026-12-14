# Subtitle Downloader (`subtitle-downloader`)

[English README](./README_EN.md)

高可靠、低延迟的影视外挂字幕自动化下载与安装插件（Antigravity Plugin v1.0.0），覆盖 **目录扫描 → 平台搜索与合集评分 → 确定性 2 轮浏览器下载 → 压缩包解压/编码归一化/双语内容校验 → 视频对齐自动重命名** 全链路，本地 CLI（`subtitle-dl`）零外部 Python 依赖。

---

## 核心特性

- **确定性 2 轮 SubHD 浏览器配方**：首轮英文优先检索 + 整季合集评分，次轮通过 `waitForResponse('/api/sub/prepare-download')` → `page.goto` → `waitForEvent('download')` 单回合批量完成下载，彻底消除 6 轮试错与 `BOT_CHECK_DETECTED` 脚本触发词误报。
- **零审批沙箱 CLI（`subtitle-dl`）**：纯 Python 3.9+ 标准库实现，支持 `scan` / `rank` / `install` 三大子命令，离线任务无需 `BypassSandbox`。
- **内容优先双语与简繁检测**：区分 `bilingual-hans` / `bilingual-hant` / `zh-Hans` / `zh-Hant`，自动跳过 ASS `{\p1}` 矢量绘图与 OP/ED 样式行，三段均匀采样，彻底修复欧美剧高英文占比双语字幕被误判为纯英文的问题。
- **强健编码与压缩包引擎**：
  - 安全处理 UTF-32 / UTF-16 / UTF-8 BOM，评分区分 Big5 与 GB18030（避免繁体静默乱码），统一输出无 BOM UTF-8 + LF。
  - 自动修复 Windows CP936/GBK ZIP 中文文件名乱码、支持 2 层嵌套压缩包递归解压、独立 `.gz` 解压、zip-slip 路径穿越防护与 HTML 伪装错误页拦截。
- **完整剧集匹配与覆盖统计**：支持 `S03.EP01`、`Season 3 Episode 1`、`第三季第01集`、季目录 `S03/01.srt`；提供 `--episodes`、`--only-matched`、`--lang-suffix`、`--allow-bilingual-fallback`、`--release-hint`、`--min-cues` 及 `coverage` / `still_missing_videos` / `release_note` 输出。

---

## 流水线架构

```mermaid
flowchart LR
    A["Stage 0: subtitle-dl scan<br/>扫描视频与已有字幕"] --> B["Stage 1-2: 检索与选源<br/>英文优先 + 整季包评分"]
    B --> C["Stage 3: 确定性下载<br/>intercept prepare-download -> dl.path()"]
    C --> D["Stage 4: subtitle-dl install<br/>CP936/嵌套解压 + 内容校验 + UTF-8 LF"]
    D --> E["输出对齐字幕<br/>video_stem.lang.ext + coverage 报告"]
```

---

## 实测性能复盘（v0.1 → v1.0.0）

基于《权力的游戏》第二季（10 集）与第三季（10 集）真实会话日志统计：

| 指标 | v0.1 实测（S2） | v0.1 实测（S3） | v1.0.0 架构目标 |
| :--- | ---: | ---: | ---: |
| 端到端耗时 | 627s（10m 27s） | 312s（5m 12s） | **~45–75s（5–10× 提速）** |
| 假 CAPTCHA 人工等待 | 273s（43.5%） | 156s（50.0%） | **0s（脚本触发词清零）** |
| 浏览器脚本调用轮次 | 8 次（13 轮） | 8 次（13 轮） | **2 次（2–3 轮）** |
| 沙箱权限失败/审批 | 失败退化手写脚本 | 2 次审批（24s） | **0 次（插件目录沙箱直跑）** |

---

## 安装方式（软链接）

```bash
# 1. 注册为 Antigravity 插件
ln -s /Users/lzc/TNTprojectZ/AprojectZ/plugins/subtitle-downloader \
  ~/.gemini/config/plugins/subtitle-downloader

# 2. 注册全局 CLI（确保 ~/.local/bin 在 PATH 中）
ln -sf /Users/lzc/TNTprojectZ/AprojectZ/plugins/subtitle-downloader/bin/subtitle-dl \
  ~/.local/bin/subtitle-dl
```

---

## CLI 快速上手

```bash
# 1. 扫描目录缺失字幕（校验已有字幕非空与真实语言）
subtitle-dl scan --target-dir "/path/to/Show/Season03" --lang bilingual

# 2. 对候选列表进行整季合集与下载量综合评分
subtitle-dl rank --candidates candidates.json --missing-episodes S03E01-E10 --lang bilingual --format ass

# 3. 解压、过滤、校验并按视频名自动安装
subtitle-dl install \
  --inputs "/path/to/downloaded_pack.zip" \
  --target-dir "/path/to/Show/Season03" \
  --lang bilingual \
  --format ass \
  --lang-suffix bilingual \
  --only-matched
```

---

## 运行单元测试

```bash
python3 -m unittest discover -s tests -v
```
