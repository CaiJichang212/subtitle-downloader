<div align="center">
  <img src="assets/logo.svg" alt="Subtitle Downloader Logo" width="108" />
  <h1>Subtitle Downloader</h1>
  <p>
    <strong>面向电影与剧集的端到端外挂字幕下载、校验与自动重命名 Antigravity 插件</strong>
  </p>
  <p>
    <em>High-speed, zero-dependency subtitle downloader, validator &amp; video-matched installer for Antigravity.</em>
  </p>

  <p>
    <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
  </p>

  <p>
    <a href="https://github.com/CaiJichang212/subtitle-downloader/releases"><img src="https://img.shields.io/badge/Version-v1.1.0-blue?style=flat-square" alt="Version" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License" /></a>
    <a href="https://github.com/CaiJichang212/subtitle-downloader/stargazers"><img src="https://img.shields.io/github/stars/CaiJichang212/subtitle-downloader?style=flat-square&logo=github" alt="GitHub Stars" /></a>
    <a href="https://github.com/CaiJichang212/subtitle-downloader/network/members"><img src="https://img.shields.io/github/forks/CaiJichang212/subtitle-downloader?style=flat-square&logo=git" alt="GitHub Forks" /></a>
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Dependencies-Zero-0F766E?style=flat-square" alt="Zero Dependencies" />
  </p>

  <p>
    <a href="#features">核心特性</a> •
    <a href="#architecture">架构流程</a> •
    <a href="#benchmarks">效能对比</a> •
    <a href="#quick-start">快速开始</a> •
    <a href="#cli-reference">CLI 工具链</a> •
    <a href="#releases">版本演进</a> •
    <a href="#ecosystem">同系列生态</a> •
    <a href="#license">开源协议</a>
  </p>
</div>

---

> **一句话定位**：输入 `<剧名 + 目标语言 + 视频目录>` → 自动扫描缺失集数、确定性 2 轮浏览器下载、解压清洗与双语内容核验 → 一键交付 `<video_stem>.<lang>.<ext>` 对齐外挂字幕。

<a id="features"></a>
## ✨ 核心特性

- **确定性 2 轮 SubHD 浏览器配方**：首轮针对欧美剧自动采用 `<English Title> S0X` 英文优先检索（规避中文搜老剧被衍生剧淹没）并按整季合集覆盖率 + 字幕组权重 + `log10(downloads)` 综合评分；次轮直接拦截 `POST /api/sub/prepare-download` JSON 响应并批量拉取 `await dl.path()`，**6 轮盲试压缩为 1 轮（~5s）**。
- **零误报脚本卫生护栏**：彻底杜绝浏览器宿主静态关键字拦截引发的假 `BOT_CHECK_DETECTED` 人工中断（曾占端到端总耗时的 43%–50%），并规范阻塞高优透传与 ≤5 行紧凑 JSON 回传。
- **内容优先双语与简繁识别**：自动区分 `bilingual-hans` / `bilingual-hant` / `zh-Hans` / `zh-Hant`；跳过 ASS `{\p1}` 矢量绘图与 OP/ED 样式行，三段均匀采样，彻底解决欧美剧高英文占比（汉字 15%–23%）双语字幕被误判为纯英文的顽疾。
- **强健编码与压缩包引擎（零外部 Python 依赖）**：
  - 安全处理 UTF-32 / UTF-16 / UTF-8 BOM，评分区分 Big5 与 GB18030（彻底消除 Big5 繁体静默乱码），统一输出无 BOM UTF-8 + LF。
  - 自动修复 Windows CP936/GBK ZIP 中文文件名乱码、支持 2 层嵌套压缩包递归解压、独立 `.gz` 解压、zip-slip 路径穿越防护与 HTML 错误页伪装包隔离。
- **沙箱无感 CLI 与完整覆盖报告**：`subtitle-dl` 纯 Python 3.9+ 标准库实现，工作区内 100% 沙箱免审批直跑；内置 `coverage`、`still_missing_videos`、未知本地片源自动 `release_note` 与低条数预警。

---

<a id="architecture"></a>
## 📐 架构与工作流

```mermaid
flowchart LR
    S0["Stage 0 扫描目录\nsubtitle-dl scan"] --> S1["Stage 1-2 检索与评分\n英文优先 + 整季包权重"]
    S1 --> S2["Stage 3 确定性下载\nprepare-download -> dl.path()"]
    S2 --> S3["Stage 4 解压与核验\nsubtitle-dl install"]
    S3 -.->|多平台回退| S1
    S3 --> S4["对齐交付\nvideo_stem.lang.ext"]
```

---

<a id="benchmarks"></a>
## ⚡ 实战效能对比

基于《权力的游戏》第二季（10 集）与第三季（10 集）真实会话日志复盘统计：

| 指标 | v0.1 实测（S2 · 10 集） | v0.1 实测（S3 · 10 集） | v1.0 升级后目标 |
| :--- | ---: | ---: | ---: |
| **端到端总耗时** | 627s（10m 27s） | 312s（5m 12s） | **~45–75s（提速 5–10×）** |
| **假 CAPTCHA 人工等待** | 273s（43.5%） | 156s（50.0%） | **0s（触发词彻底清零）** |
| **浏览器脚本调用次数** | 8 次（13 轮 LLM） | 8 次（13 轮 LLM） | **2 次（2–3 轮 LLM）** |
| **沙箱权限失败 / 审批** | 失败退化为手写脚本 | 2 次人工审批（24s） | **0 次（插件目录沙箱直跑）** |
| **语言与编码可靠性** | `.zh.ass` 易误判 / Big5 易乱码 | 本地无片源时 `release_note` 为空 | **21 项回归单测 100% 覆盖** |

---

<a id="quick-start"></a>
## 🚀 快速开始

### 1. 环境准备
- Python **3.9+**（零第三方 Python 依赖）
- 可选系统解压工具：`unrar` / `unar` / `7z` / `bsdtar`（仅 `.rar`/`.7z` 需要，`.zip`/`.tar.*`/`.gz` 原生支持）

### 2. 安装（Antigravity 插件 + 全局 CLI 软链接）
```bash
git clone https://github.com/CaiJichang212/subtitle-downloader.git
cd subtitle-downloader

# 注册为 Antigravity 插件
ln -s "$(pwd)" ~/.gemini/config/plugins/subtitle-downloader

# 注册全局 CLI（确保 ~/.local/bin 在 PATH 中）
mkdir -p ~/.local/bin
ln -sf "$(pwd)/bin/subtitle-dl" ~/.local/bin/subtitle-dl
```

### 3. 最小运行示例
```bash
# 1. 扫描目标目录，检测缺失剧集与已有字幕语言/条数
subtitle-dl scan --target-dir "/path/to/Game.of.Thrones/Season03" --lang bilingual

# 2. 将下载好的字幕包解压、过滤、校验并按视频名自动重命名安装
subtitle-dl install \
  --inputs "/path/to/Game.of.Thrones.S03.zip" \
  --target-dir "/path/to/Game.of.Thrones/Season03" \
  --lang bilingual \
  --format ass \
  --lang-suffix bilingual \
  --only-matched
```

在 Antigravity 对话中也可直接触发：
> 「帮我给 `/path/to/权力的游戏 第三季/1视频和字幕` 下载简体中英双语 ASS 字幕并按视频名自动对齐。」

---

<a id="cli-reference"></a>
## 🔧 CLI 工具链与目录结构

<details>
<summary><strong>点击展开：全部子命令参数速查与仓库目录树</strong></summary>

| 子命令 | 关键参数 | 核心作用 |
| :--- | :--- | :--- |
| `subtitle-dl scan` | `--target-dir`, `--lang`, `--recursive`, `--allow-bilingual-fallback` | 扫描视频与已有字幕（校验非空与真实内容语言），输出 `missing_targets` 与可用解压器 |
| `subtitle-dl rank` | `--candidates`, `--target-episode`, `--missing-episodes`, `--target-count`, `--lang`, `--release-tokens`, `--format` | 对归一化候选列表打分；缺失 `>=3` 集时整季合集包优先，支持 `"11,821"`/`"1.2k"`/`"3.5万"` 下载量解析 |
| `subtitle-dl install` | `--inputs`, `--target-dir`, `--lang`, `--format`, `--rename-mode`, `--episodes`, `--only-matched`, `--lang-suffix`, `--allow-bilingual-fallback`, `--release-hint`, `--min-cues`, `--overwrite`, `--keep-all-langs`, `--dry-run` | 解压（含 CP936 ZIP / 2 层嵌套 / `.gz` / zip-slip 防护）、内容语言过滤、UTF-8 LF 归一化与自动重命名，输出 `coverage`、`still_missing_videos` 与 `release_note` |

```text
subtitle-downloader/
├── plugin.json                                     # Antigravity 插件清单
├── assets/logo.svg                                 # 插件矢量图标
├── bin/subtitle-dl                                 # 跨软链接 CLI 启动器
├── skills/subtitle-downloader/
│   ├── SKILL.md                                    # Agent 编排与 5 阶段规范
│   ├── scripts/subtitle_helper.py                  # 零依赖核心 CLI 引擎
│   └── references/
│       ├── providers/subhd.md                      # SubHD 2 轮确定性下载配方
│       ├── platform-architecture.md                # 多平台共性/异性适配器规范
│       └── error-playbook.md                       # E1–E9 实战异常排障手册
└── tests/test_subtitle_helper.py                   # 离线零依赖回归单元测试
```

</details>

---

<a id="releases"></a>
## 📈 版本演进

| 版本 | 核心里程碑 |
| :--- | :--- |
| **`v1.1`** | 修复 ASS `{\fsp}` 字距标签误杀、纯日语字幕误判双语、WebVTT 多行 `STYLE`/`NOTE` 污染与 CP1252 弯引号被 GB18030 静默乱码；新增压缩包魔数嗅探、全版本 `tar`/外部解压器 symlink 防护、非交互超时回退链与嵌套包故障隔离；修复 `rank` 错季合集误加高分、token 边界误伤与 `keep` 模式同名覆盖；单元测试扩充至 21 项 |
| **`v1.0`** | 迁移升级为标准 Antigravity 插件；新增 `subtitle-dl` 全局 CLI；重构 SubHD 2 轮确定性 XHR 配方与零误报脚本卫生护栏；修复双语/简繁/Big5/CP936/嵌套包/跨季碰撞等 20+ 项核心缺陷；补齐 14 项离线回归测试与 E1–E9 排障手册 |
| **`v0.1`** | 初始松散技能原型，实现 SubHD 基础检索下载与 `subtitle_helper.py` 雏形 |

---

<a id="ecosystem"></a>
## 🤝 同系列生态与参与贡献

- **[github-readme-writer](https://github.com/CaiJichang212/github-readme-writer)**：4 回合高 Star 开源项目双语文档与原子发布插件
- **[douban-character-kit](https://github.com/CaiJichang212/douban-character-kit)**：豆瓣演员剧照分级筛选与高清海报下载工具箱

运行本地离线回归测试：
```bash
python3 -m unittest discover -s tests -v
```

如果这个项目帮你省下了反复找字幕、修乱码和手动重命名的时间，欢迎点一颗 **Star ⭐** 支持持续迭代！

[![Star History Chart](https://api.star-history.com/svg?repos=CaiJichang212/subtitle-downloader&type=Date)](https://star-history.com/#CaiJichang212/subtitle-downloader&Date)

---

<a id="license"></a>
## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 协议开源。
