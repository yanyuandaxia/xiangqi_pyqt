# 中国象棋 GUI

一款支持 Windows、Linux 和 macOS 的桌面象棋程序。可以双人对弈、与引擎下棋、让引擎自我对弈，也可以摆残局、阅读棋谱和分析走法。

![对局分析与走法提示](https://raw.githubusercontent.com/yanyuandaxia/xiangqi_pyqt/main/program.png)

## 安装

### 桌面版

从 [GitHub Releases](https://github.com/yanyuandaxia/xiangqi_pyqt/releases) 下载对应系统和 CPU 的压缩包，解压后运行其中的程序。新版工作流生成的桌面版包含皮卡鱼和配套权重。可用同一版本的 `SHA256SUMS.txt` 核对下载文件。

| 平台 | Intel / AMD 64 位 | ARM 64 位 |
| --- | --- | --- |
| Windows | `windows-x64.zip` | `windows-arm64.zip` |
| Linux | `linux-x64.tar.gz` | `linux-arm64.tar.gz` |
| macOS | `macos-x64.tar.gz` | `macos-arm64.tar.gz` |

表中是文件名后缀。Apple 芯片请选择 `macos-arm64`。不提供 32 位构建。Linux 使用 Ubuntu 24.04 构建，建议使用相同或更新的运行库，并安装中文字体与 Qt 所需的 XCB 组件。桌面包没有配置商业代码签名或 Apple 公证。

### Python 版

Python 版使用 Python 3.10 及以上版本、QtPy 和 PyQt6。PyPI 首次发布后可运行以下命令。

```bash
python -m pip install xiangqi-pyqt
xiangqi-pyqt
```

pip 会根据当前 Python 的操作系统和 CPU 架构选择对应的 wheel。每个 wheel 内含皮卡鱼、配套的 `pikafish.nnue` 和许可文件。安装后运行 `xiangqi-pyqt` 或 `python -m xiangqi_pyqt` 即可直接使用走法提示、人机对弈和分析，首次启动无需下载文件或配置 PATH。仍可在“设置”中指定其他象棋 UCI 引擎。

| 系统 | x86-64 | ARM64 |
| --- | --- | --- |
| Windows | `win_amd64` | `win_arm64` |
| Linux | `manylinux_2_38_x86_64` | `manylinux_2_39_aarch64` |
| macOS | `macosx_10_15_x86_64` | `macosx_11_0_arm64` |

以上为 wheel 的平台标记，系统还需满足 PyQt6 和 Qt 的运行要求。源码发行包（sdist）包含所有目标的引擎和一份共享权重，pip 从中构建时只安装当前平台所需的版本。用户设置保存在系统配置目录的 `xiangqi-pyqt/settings.json` 中。

## 对弈与分析

| 操作 | 用法 |
| --- | --- |
| 走棋 | 点击己方棋子，再点击落点。绿色圆点表示可走位置，绿色圆环表示可吃子，橙色标记表示上一着。 |
| 走法提示 · H | 引擎就绪后，即使暂停自动走棋也可以请求提示。蓝色箭头指向落点，右上方显示中文走法、坐标、走棋方评分和主变。提示不会代替玩家走棋。 |
| 自动思考 | 程序启动时暂停。人机对弈中，手动走出第一着后引擎可以应答。需要引擎先走或开始自我对弈时，点击“自动思考”。 |
| 停止思考 · Esc | 取消当前搜索、实时分析和后续自动走棋。可以手动操作棋盘，点击“自动思考”恢复。 |
| 上一步 / 下一步 · ← / → | 浏览棋谱并暂停自动走棋。回合号右对齐，红黑方与每个着法字符分列显示，数字和汉字占相同列宽。单击记录或图表中的点可跳转。浏览保留后续评分，改走时才删除原分支。 |
| 悔棋 · Ctrl+Z | 删除最近一着。人机对弈中，若引擎已应答，一并撤销上一手玩家走法。 |
| 新游戏 · Ctrl+N | 清空当前棋局，取消旧局的引擎请求。 |
| 翻转 · F | 同步翻转棋盘、胜率条和计时器。 |
| 编辑 | 选择棋子后左键放置，右键移除。支持清空、恢复初始局面、设置先行方及导入导出 FEN。取消时恢复原局。 |
| 棋谱 | 导入或导出中文纵线格式、ICCS 格式的 PGN。导入遇到无效局面或走法时保留原局。 |
| 计时 | 两方分别计时，浏览历史、编辑、整局分析和终局时暂停。 |

“设置”可分别配置红黑双方、引擎路径、线程数、思考时间和搜索深度。时间与深度可同时设置，达到任一限制即停止。0 表示该项不限，至少要指定一项限制。

“分析”支持实时分析和整局分析，也可以保存或读取包含初始局面、走法和分数的 JSON 文件。实时分析优先让出引擎供对弈使用，来不及评估的位置在图中留空。整局分析包含回看时尚未走到的后续着法。图表正分代表红方占优，负分代表黑方占优。左侧胜率条使用引擎返回的胜和负数据，双方各计一半和棋概率。

程序自动检测将死、困毙、三次重复以及连续 120 着无吃子且无兵卒移动。对长将采用重复将军局面的简化判断。

## 本地验证与打包

```bash
python -m pip install -r requirements-build.txt
python -m unittest -v
python prepare_engine.py
python main.py --smoke-test
python -m PyInstaller xiangqi.spec
```

`prepare_engine.py` 使用 7-Zip 或 bsdtar 解压经 SHA-256 校验的上游发行包。它提供 Windows x64、Linux x64 及 macOS 两种架构的引擎。Windows ARM64 和 Linux ARM64 另需按工作流中 `engines` 任务的步骤从同一版本源码编译，将结果放在 `build/engines/<平台>-arm64/pikafish[.exe]`。配套权重位于 `build/engines/pikafish.nnue`。不要混用旧权重。旧源码附带的 AVX2 引擎仅在检测到 CPU 支持时作为后备。

在 Git 仓库中准备好当前架构的引擎、权重和许可文件后，运行 `python -m pip install .` 即可安装本机版本。用 `python -m build --wheel` 可单独构建该平台的 wheel。生成完整 sdist 时需要先备齐上表中的六个目标。构建脚本会检查资源是否齐全及权重校验值，缺失时停止构建。

## GitHub Actions 发布

[构建与发布工作流](https://github.com/yanyuandaxia/xiangqi_pyqt/blob/main/.github/workflows/build-and-release.yml)提供两种触发方式。

- 从 Actions 页面手动执行 **Build and release** 时，只生成测试构件。
- 向仓库推送形如 `v1.1.0` 的三段式版本标签时，工作流提取版本号，构建包含引擎的 Python 源码包，再在六个目标系统上分别构建 wheel 和桌面包。每台运行器会安装对应 wheel，在源码目录外用内置引擎请求提示，并执行单元测试、桌面程序架构核验和真实提示测试。全部成功后才创建 GitHub Release，附带六个 wheel、一个源码包、六个桌面包和 SHA-256 清单。

### 启用 PyPI 自动发布

GitHub Release 可独立使用。需要同步发布 Python 包时，请先按 [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) 配置一次。

1. 在 GitHub 仓库的 Settings → Environments 中创建 `pypi` 环境，可按需启用审核。
2. 在 PyPI 设置待发布项目或已有项目的可信发布者。项目名填 `xiangqi-pyqt`，GitHub 所有者填 `yanyuandaxia`，仓库填 `xiangqi_pyqt`，工作流文件名填 `build-and-release.yml`，环境名填 `pypi`。
3. 在 GitHub 仓库 Settings → Secrets and variables → Actions → Variables 添加仓库变量 `PUBLISH_TO_PYPI`，值填 `true`。

启用后，正式标签对应的 GitHub Release 发布成功才会触发 PyPI 上传。上传使用同一次构建的六个 wheel 和源码包，只给发布任务授予 OIDC 权限。无需配置 PyPI API 令牌。

## 许可证

客户端采用 [GPLv3](https://github.com/yanyuandaxia/xiangqi_pyqt/blob/main/LICENSE)。桌面包和 Python 安装包均使用 [Pikafish 2026-09-06](https://github.com/official-pikafish/Pikafish/releases/tag/Pikafish-2026-09-06) 及其[对应源代码](https://github.com/official-pikafish/Pikafish/tree/4c17cee11f888ae1d48a9494f2e2239f019f0a1f)。引擎与权重的许可说明随包提供，分别见 `Copying.txt` 和 `NNUE-License.md`。权重的商业使用须遵守其单独授权条款。通过 pip 安装后，两个许可文件均在包内的 `xiangqi_pyqt/engine/` 目录中。
