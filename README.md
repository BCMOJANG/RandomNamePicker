# 随机点名 · RandomNamePicker

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-blue)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)

一个常驻桌面的随机点名悬浮球：点一下就在名单里随机抽一个人，一轮内不重复，点完一轮自动重洗。

> A tiny always-on-top desktop widget for random roll-call. Click the floating ball and a name
> rolls in with a blur animation and lands on the result — nobody gets called twice until
> everyone has been called.

---

## 下载 v1.2.9

[项目主页与在线体验](https://bcmojang.github.io/RandomNamePicker/) · [GitHub Releases 备用下载](https://github.com/BCMOJANG/RandomNamePicker/releases/tag/v1.2.9) · [SHA-256 校验值](https://bcmojang.github.io/RandomNamePicker/downloads/v1.2.9/SHA256SUMS.txt)

| Windows 系统类型 | 安装版，双击安装 | 文件夹版，完整解压后运行 |
|---|---|---|
| 64 位 x64 | [下载 EXE](https://bcmojang.github.io/RandomNamePicker/downloads/v1.2.9/RandomNamePicker-x64-setup-v1.2.9.exe) | [下载 ZIP](https://bcmojang.github.io/RandomNamePicker/downloads/v1.2.9/RandomNamePicker-x64-folder.zip) |
| 32 位 x86 | [下载 EXE](https://bcmojang.github.io/RandomNamePicker/downloads/v1.2.9/RandomNamePicker-x86-setup-v1.2.9.exe) | [下载 ZIP](https://bcmojang.github.io/RandomNamePicker/downloads/v1.2.9/RandomNamePicker-x86-folder.zip) |

官网默认下载安装程序。双击安装后可以删除安装包，从开始菜单打开「随机点名」。如需桌面图标，请在安装时勾选「创建桌面快捷方式」，此项默认不勾选。首次安装默认勾选开机自启动，之后可在设置里关闭。安装目录为 `%LOCALAPPDATA%\Programs\RandomNamePicker`。旧版用户请先退出旧程序，再将原有的 names.txt、config.json 和 progress.json 复制到安装目录。新版首次创建 10 人示例名单。新版卸载时自动清理原始示例名单（含旧版 4 人名单），自定义名单可选择保留，默认保留。配置和本轮进度随程序清理。

## 特性

- **悬浮球**：无边框、置顶、半透明，可拖动；单击即抽人，右键出菜单
- **跨轮防重复**。每个非空行每轮抽取一次。只要有两个不同的姓名，新一轮的第一人就会避开上一轮的最后一人，重启后也生效。
- **自动续点**。每次点名结束后保存本轮已点记录。重启时会根据最新名单扣除已点名额，再随机排列剩余名额。
- **名单检查**。发现重名、空名单、文件丢失或读取失败时，悬浮球仍显示「点名」。悬停或右键进入「设置」查看详情。改好并保存后提示自动消失。
- **点名动画**在约 670 ms 内滚动 10 帧。**只有最终姓名显示后才计入本轮**。提前关窗会取消本次点名，同一次运行中名单不变时下次仍会抽到同一个人。
- **稳定的结果框**：按整份名单里**最长的名字**预置一次框尺寸，滚动期间不再改窗口大小 —— 既不跳也不卡；短名字有"至少 4 个字"的最小宽度
- **名单热更新**会在点名前及空闲时每 1.5 秒检查一次。暂时删掉某行或清空名单再恢复，已点过的名额仍会保留到本轮结束。
- **高 DPI 支持**：正确启用 Qt 的 HiDPI 缩放（含 125% / 150% 这类非整数缩放），可按屏幕高度自动放大，也能在设置里手动指定 75% ~ 300%
- **置顶看护**：定期把悬浮球重新压回最顶层，不会被后来出现的置顶窗口（手机助手、微信、输入法候选框等）盖住
- **开机自启动**：写入 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，**不需要管理员权限**
- **深色 / 浅色主题自适应**（跟随 Windows 应用主题，仅对话框）

## 源码运行环境

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10 / 11（用到 `winreg` 与 `ctypes` 调 Win32 API） |
| Python | 3.8 及以上 |
| 依赖 | 仅 [PyQt5](https://pypi.org/project/PyQt5/)，无其他第三方库 |

```bash
pip install PyQt5 cryptography
```

## 从源码启动

```bash
git clone https://github.com/BCMOJANG/RandomNamePicker.git
cd RandomNamePicker
pip install PyQt5 cryptography
python name_picker.py
```

源码运行需要同时保留 build_info.py 和 updater.py。

1. 首次运行会在脚本同目录生成 `names.txt`，**一行一个名字**，保存为 UTF-8 或 ANSI(GBK) 都可以
2. 屏幕右下角出现「点名」悬浮球 → 单击抽人，右键进设置
3. 想不弹控制台窗口，用 `pythonw name_picker.py` 启动

## 操作方式

| 操作 | 效果 |
|---|---|
| 单击悬浮球 | 随机点名 |
| 拖动悬浮球 | 移动位置 |
| 右键悬浮球 | 打开菜单：设置 / 退出 |
| 拖动结果窗 | 移动结果窗位置 |
| 结果窗标题栏「?」 | 打开 GitHub Pages 项目主页 |
| 「✕」、「确定」、Enter 或 Esc | 关闭结果窗。动画结束前关闭会取消本次点名 |

## 配置文件

| 文件 | 说明 |
|---|---|
| `names.txt` | 名单，一行一个。**改动会自动生效，不用重启**，也不会打断当前这一轮 |
| `progress.json` | 本轮已点过的姓名，按点名顺序保存在本机。下一轮第一次点名成功后替换上一轮记录 |
| `config.json` | `ui_scale`：界面缩放倍率。`0` = 自动（按屏幕高度，1080p 及以下为 100%），也可以填 `0.75` ~ `3.0` 之间的手动倍率 |

> 这三个文件已加入 `.gitignore`。名单和进度包含姓名，分享程序时请勿一并发送。

首次读取名单失败时程序会自动重试。如果运行中误删了 `names.txt`，在设置里点「编辑名单」会用内存中的名单恢复文件。

名单会忽略空行和姓名两端的空白。重名提示会列出最多三个重复姓名及次数。程序保留每个名额，同名同学可在姓名后加学号以便区分。

要从头开始或完全更换班级，请退出程序后删除 `progress.json`，否则新名单中的同名名额会继续沿用本轮进度。进度损坏时程序会提示并开始新一轮。保存失败时仍可继续点名，下次点名会重新尝试保存本轮全部记录。

## 设置项

右键悬浮球 → **设置**：

- **点名名单** 显示当前名单已点名额和总数。点击「编辑名单」打开 `names.txt`，保存后进度自动更新。
- **检查更新** 显示版本状态、下载百分比、文件大小和速度。发现新版后，程序会并行测速 `gh-proxy.com` 和 `v6.gh-proxy.org`，优先从较快的代理下载公开更新包，两者均不可用时尝试官方源。代理仅用于测速和下载文件，版本信息、签名和 SHA-256 均从项目官网或 GitHub Releases 获取。校验完成后，程序会等待点名结果窗关闭，再自动安装并重启。如果新版未能正常启动，更新助手会尝试恢复旧版。
- **界面缩放** —— 自动 / 75% / 100% / 125% / 150% / 200% / 250% / 300%，选中即刻生效并写入 `config.json`
- **开机自启动**会检查注册的启动命令是否指向当前程序。移动程序后，重新勾选即可更新路径。
- **关于** —— 项目主页、下载新版和反馈问题

## 实现要点（想改代码的人可以看这里）

- **抽签**使用 `Counter` 从新名单逐项扣除本轮已点名额，保留同名的多个名额，只对剩余名单洗牌。
- **动画**开始前固定抽取顺序。滚动期间暂停名单同步，最后一帧才用 `get_next_name()` 取出姓名并推进进度。
- **结果框**只在首次显示、名单内容或界面缩放变化时调用 `fit_to_pool()` 测量整份名单。
- **自绘标题栏**：结果窗用 `Qt.FramelessWindowHint` 做成无边框窗口，标题栏自己画（标题 + 问号 + 关闭按钮）。原生标题栏没法插入自定义按钮，这是让问号能贴在关闭按钮左边的唯一做法；拖动也相应改成 `mousePressEvent` / `mouseMoveEvent` 自己实现
- **高 DPI**：`AA_EnableHighDpiScaling` **必须在创建 `QApplication` 之前**设置，创建之后再设 Qt 只会打印一条 warning 然后忽略
- **置顶**：Windows 的"置顶"只在窗口创建时生效一次，之后需要定期 `SetWindowPos(hwnd, HWND_TOPMOST, ...)` 压回顶层；调用前必须给 ctypes 声明 `argtypes`，否则 64 位下句柄会被当成 32 位 int 传
- **名单监听**：1.5 秒轮询一次 `os.stat` 指纹（约 0.012 ms），指纹没变就完全不读文件
- **打包兼容**：`app_dir()` 在冻结环境（PyInstaller）下返回 **exe 所在目录** —— 打包后 `__file__` 指向临时解包目录 `_MEIxxxx`，直接用它的话名单和配置每次启动都是空的、退出就丢。名单路径、配置路径、开机自启动命令都基于 `app_dir()`

## 回归测试

安装 PyQt5 后，在项目根目录运行以下命令。测试使用临时名单和离屏窗口，模拟 Windows 置顶与注册表接口。

```bash
python -m unittest discover -s tests -v
```

## 打包成 exe

在 Windows 10 / 11 上使用 Python 3.11。打包程序与 Python 解释器的位数一致。为 32 位 Windows 打包时请使用 x86 解释器。64 位 Windows 通常使用 x64 解释器。

在 PowerShell 运行以下命令，分别构建单文件版和文件夹版。

```powershell
python -m pip install --only-binary=:all: PyQt5==5.15.11 PyInstaller==6.16.0
python -m PyInstaller name_picker.spec --clean --noconfirm
$env:NP_BUILD_ONEDIR = '1'
python -m PyInstaller name_picker.spec --clean --noconfirm
Remove-Item Env:NP_BUILD_ONEDIR
```

| 产物 | 使用方法 |
|---|---|
| `dist/随机点名.exe` | 可单独复制到其他电脑，运行时会解包到临时目录 |
| `dist/随机点名_onedir/` | 完整复制或解压文件夹，保留 `_internal`，运行 `随机点名_onedir.exe` |

两种构建都保留 PyInstaller 收集的 Qt 平台插件和图形运行库，不使用 UPX。可以通过 `$env:NP_BUILD_CONSOLE = '1'` 构建带控制台的调试版，产物名带 `_debug`。

用 `python tests/check_windows_packages.py x64`（32 位换成 `x86`）检查两份成品的实际架构，并在带空格和中文的临时路径独立启动。测试会使用 Windows Qt 平台插件，不依赖 Python 安装目录。

`names.txt`、`progress.json` 和 `config.json` 保存在 **EXE 所在目录**。请放到有写入权限的文件夹，避免放在 `C:\Program Files`。移动程序后，如需开机自启动，请在设置里重新勾选。

## 无法启动时

- 提示「此应用无法在你的电脑上运行」时，在「设置 → 系统 → 关于」检查系统类型。v1.0 的 `default.exe` 只适用于支持 x64 的系统。
- 单文件版双击后没有出现悬浮球时，试用同架构的文件夹版。请先完整解压再运行。
- 出现 DLL 或 Qt 平台插件报错时，请确认文件夹中的依赖完整。反馈时请附上系统版本、系统类型、使用的包和报错原文，删去截图中的姓名等个人信息。

## 项目页维护

`docs/` 包含网页源码，演示只使用示例姓名。网页和下载统一在 main 分支的 docs/ 维护。Pages 来源仍为 gh-pages 时，工作流会同步该目录。切换到 main 的 /docs 后直接发布。docs/downloads/ 只保留最新版，历史版本可在 GitHub Releases 获取。

正式发布前，在 GitHub Actions 中配置 Ed25519 私钥种子密文 `SIGNING_KEY`（Secret），对应公钥保存于 release-public.hex，均为 32 字节的十六进制编码。保护发布标签及签名权限。推送与 build_info.py 版本一致的 v 标签后，工作流生成两种架构的 NSIS 安装程序和 ZIP，签名 update.json 并同步 Pages 与 Releases。安装程序本身未做 Windows Authenticode 签名。

正式版优先检查 Pages，失败后尝试 GitHub Releases。自启等待 10 分钟，手动打开等待 2 分钟，另加最多 60 秒随机延迟。成功检查后间隔 24 小时，失败后按 5、15、30、60 分钟重试。设置中的检查按钮可立即检测。签名和 SHA256 验证通过后，在结果窗关闭时静默安装并重启。没有远程配置。开发版只支持手动查询。

## 已知限制

- 名单中只有一种姓名时，跨轮仍会显示相同的名字
- `names.txt` 里的重复名字会被当成多个名额，一轮内可能被点到多次
- 仅支持 Windows
- 结果窗固定显示在主屏

## 许可证

[MIT](LICENSE) © 2026 BCMOJANG

## 作者

**BCMOJANG** · <https://github.com/BCMOJANG>

有问题或建议欢迎开 [Issue](https://github.com/BCMOJANG/RandomNamePicker/issues)。
