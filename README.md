> **声明：本 Repo 存在使用 vibe coding 的内容。本项目仍处于早期状态。**
>
> **Notice: This repository contains work created with vibe coding. The project is still in its early stages.**

# ADWS — Akizuki's Desktop Workspace Solution

**A simpler desktop experience for Niri.**

开发版本 / Development: **1.38-G** · 构建 / Build: **1.38.07** · [更新记录 / Changelog](CHANGELOG.md)

版本规则：内部构建 `1.38.00` 对外显示 `1.38`；`1.38.01` 显示 `1.38-A`，`1.38.06` 显示 `1.38-F`。开发代号仅保留在构建元数据的 `codename` 字段。

[中文](#中文) · [English](#english)

开发中：系统设置的“输入与快捷键 → 快捷键”新增 VMware 虚拟机模式，可开关焦点自动切换、修改切换／恢复键。切换使用系统通知，恢复键标识仅在虚拟机模式显示。

In development: VMware mode in Settings → Input & shortcuts → Shortcuts supports focus switching and a configurable recovery shortcut. Mode changes use system notifications; the recovery badge appears only in VM mode.

## 1.38-G 更新概要

- 新增工作区、图标和混合桌面模式，普通图标自动避开图标组。固定列数的图标均匀排列，也可自动计算列数。
- 修复最后一个窗口最小化后任务栏未恢复浮动的问题。
- SDDM 支持切换 Wayland 并一键同步 Niri 显示器布局，布局变化后提示再次同步。
- 新增 Niri 开屏动画托管，可添加和预览 GIF、MP4、WebM 或本地可执行程序。

## 1.38-F 更新概要

- 独立 Rust 底栏可单独试用或设为登录默认，沿用现有主题、布局和插件。
- 桌面和图标组恢复分层右键操作，打开文件夹时跟随默认文件管理器。全新安装配备 Thunar、GVfs 和 Tumbler。
- 亮度按显示器匹配背光设备。设置可接管或撤销 SDDM 登录主题，底部的「关于 ADWS」可查看版本、贡献者、许可，以及排版后的第三方声明与更新记录。

## 1.37：统一安装与迁移

[1.37 更新说明](docs/release-1.37.md) · [安装与交付纲领、优先级及验收进度](docs/installer-roadmap.md) 是安装器改进依据。新版入口先展示变更计划，区分全新安装、已有 Niri 集成和旧机迁移：

```sh
./install.sh          # 自动检测并选择安装界面
./install.sh --gui    # 直接打开图形向导
./install.sh --tui    # 直接打开终端界面
./install.sh --mode fresh --plan
./install.sh --mode integrate
./install.sh --mode migrate --from-home /path/to/old/home
./install.sh --resume
./install.sh --verify
```

`--plan` 只读；没有匹配预编译组件时，需要明确同意源码构建。缺少默认应用时会在计划中列出拟安装的应用，安装后重新验证桌面入口，再写入默认关联。迁移清单覆盖主题、插件、字体、光标、头像及个人设置；Shell、别名和文件关联等须逐文件审核，不会执行迁入脚本或复制旧机器显示器／GPU 参数。

计划、日志、阶段进度与备份索引保存在 `${XDG_STATE_HOME:-~/.local/state}/adws/installer/`。续装复查软件包并重跑未完成或已回滚的配置步骤；包安装不会随配置回滚而卸载。没有实际通过功能验收时只报告“待验收”，不显示安装成功。截图测试需显式执行 `--verify --exercise screenshot`；窗口预览、剪贴板和启动应用须在实际操作后通过 `--verify --confirm preview --confirm clipboard --confirm launch` 确认。

配色同步、输入法会话配置、个人环境逐项审核和可校验下载入口已加入开发版本，详情见 [安装说明](docs/installation.md)。已在干净 Arch 用户空间安装依赖、构建原生组件，并用官方 Niri 运行嵌套窗口及截图；这些证据不等于干净 Arch 实机验收。完整生命周期、登录／启动主题和物理硬件验证进度见纲领与 [平台支持等级](docs/platform-support.md)，不会将尚未验证的平台宣称为完整支持。

## 独立 Rust 任务栏试运行

在 ADWS 源码目录运行以下命令。第一条构建任务栏和配套组件，第二条打开独立的 Niri 测试窗口。关闭窗口或按 Ctrl+C 即可退出。

```sh
./adws build-taskbar-preview
./adws taskbar-preview --nested
```

试运行读取现有任务栏布局、GTK 主题和已启用的 `.mplg`。四边停靠、分段、自动吸附和窗口图标跟随同一份布局。窗口图标、预览、托盘、快速调节和开始按钮复用 ADWS 现有实现，桌面与任务栏沿用同一个插件注册表，分别加载各自的组件。嵌套窗口有自己的应用窗口和会话总线，因此系统托盘展示在测试会话中注册的项目。可用 `./adws taskbar-preview --check` 检查本机布局引用，或加 `--layout`、`--config`、`--style` 测试指定文件。构建产物位于当前源码目录的 `libexec/taskbar-preview/`。

要将当前账户的底栏切换到 Rust，运行以下命令。已有的 ADWS 登录启动项会沿用这个选择。

```sh
adws taskbar-backend rust && adws taskbar --restart
```

用 `adws taskbar-backend` 查看当前选择。恢复 Waybar 底栏时运行 `adws taskbar-backend waybar && adws taskbar --restart`。

## 开发中：桌面小组件

新增可拖动、缩放和锁定的桌面组件，含时钟、日历、便签与独立桌面歌词。模组包可同时提供桌面和任务栏组件，两类布局与实例分离。设置中分别管理模组包、任务栏实例与桌面实例；桌面组件支持重复添加、复制以及按实例自定义 GTK 3 CSS。[使用与开发说明](docs/desktop-widgets.md)。

在桌面空白处右键选择「桌面模式」，或进入「设置 → 桌面与文字」。默认的「工作区模式」仅显示图标组。「图标模式」恢复传统桌面，直接在默认显示器上显示桌面文件夹中的图标。「混合模式」同时显示两者，普通图标在图标组以外的空位排列。桌面小组件有独立的显示开关。

命令行可用 `adws desktop --mode` 查看当前模式，传入 `workspace`、`icons` 或 `mixed` 即可切换。

右击桌面空白处可创建图标组、管理小组件、更换壁纸或选择默认显示器。“显示图标组”和“显示桌面小组件”分别保存。右击组标题或组内空白处，选择“新建”可在该组文件夹创建文件夹、文本文档或 Markdown 文档。“查看”和“排列图标”只作用于当前组。右击文件可选择打开方式、复制路径、重命名、移到回收站或查看属性。

截图、取色与窗口预览的运行依赖现在也由 `./install.sh` 检查和补齐（含预编译安装）。安装后会实际检查 Gst/GstApp 和 `pipewiresrc`、`pngenc` 等元素；缺失时明确列出，不再只检查 Python/GTK。依赖包括 `grim`、`slurp`、`wl-clipboard`、GStreamer Python 绑定、基础／good 插件与 PipeWire 插件；保留已有 PipeWire 会话管理器，不替换音频后端。Niri 自带截图走原生接口；其他支持的 Wayland 截图与取色使用外部工具。窗口预览还需要当前 Niri 会话提供 ScreenCast 服务及运行中的 PipeWire，安装检测不会尝试截取窗口。软件包映射已核对 [Arch](https://wiki.archlinux.org/title/GStreamer)、[Ubuntu](https://packages.ubuntu.com/noble/arm64/python3-gst-1.0) 和 [Fedora](https://packages.fedoraproject.org/pkgs/pipewire/pipewire-gstreamer/) 官方列表。

任务栏吸附与菜单圆角独立：吸附时任务栏外端变直角，分体栏内侧保留原有圆角／尖角；右键菜单始终沿用菜单圆角，不随吸附切换。悬浮任务栏仍保留四角圆润及透明外沿。

## 登录界面与 Niri 开屏动画

在「设置 → 会话与组件 → Niri 开屏动画」可以沿用原动画、预览并启用 ADWS 淡入，或关闭开屏动画。选择「沿用原配置」可恢复此前由 ADWS 接管的 KALEIDXSCOPE 启动项。

点「添加动画…」可导入 GIF、MP4、WebM，也可以选择自己的可执行程序或脚本并填写启动参数。添加后可先预览，点「应用开屏设置」后在下次登录 Niri 时播放。媒体文件会复制到个人动画库，在每块屏幕上居中等比、静音播放一次，最长 15 秒。程序使用原路径和所在目录启动，移动程序后需重新添加。要移除正在使用的动画，先选用另一项并应用。

在「设置 → SDDM 接管」打开「使用 Wayland 启动登录界面」，再点「同步 Niri 显示器布局」。SDDM 下次启动时会使用这份布局。之后调整 Niri 显示器布局时，ADWS 会提醒你再次同步；需要时可在同一页恢复系统显示配置。

## 安装 Niri（1.36）

`./install.sh` 会先识别已启用的登录管理器（SDDM、Plasma Login Manager、GDM、LightDM）。已有 Niri 及配置保持不变；缺少 Niri 时可选择系统软件源安装，或明确选择官方固定版本源码构建。安装前展示所需软件包和文件，不替换登录管理器、不切换当前会话。GDM 禁用 Wayland 或会话入口不可见时会提示具体原因。

源码构建先检查已有 Cargo／Rustup 镜像，仅中文环境且未配置镜像时提供国内源选项。未提供的可选依赖会单独说明，例如缺少 `xwayland-satellite` 时不宣称已支持 X11 应用。

## 1.35-R 正式版 / Release

修复托盘隐藏面板点击外部不关闭、状态不刷新和临时图片缺失造成的图标消失。补充真实 Niri 输入与资源清理回归。

Fix tray overflow dismissal on outside clicks, missed status updates and disappearing icons. Add real Niri input and cleanup regression coverage.

[本次更新 / Release notes](docs/release-1.35-R.md)

## 1.35 正式版 / Release

原生开始菜单、独立系统设置、可编辑任务栏和顶部栏，以及侧边栏、控制中心和新版剪贴板。完善天气与潮汐、设备报错和托盘恢复，优化启动、动效与长期运行可靠性。

Native Start, independent settings, configurable bars, sidebar and control center. Improve clipboard, weather/tides, device errors, tray recovery and runtime reliability.

[正式版更新记录 / Release notes](docs/release-1.35.md)

## 1.35-N Pre-Release

- 修复 Ubuntu 下中文路径和设置组件兼容问题。（M）
- 更新器显示后台下载进度，确认后自动校验与安装。（M）
- 新增 Waybar 模块兼容性检查，可安装/升级或构建官方兼容版本。（N）
- 可选安装 Nerd Fonts 图标字体，帮助新增依赖修复命令。（N）

Fix Ubuntu paths/settings compatibility and add background update progress with installation after confirmation. Add Waybar compatibility repair and optional Nerd Fonts icon installation, with commands documented in help.

[更新说明 / Update notes](docs/update-notes-1.35-N-2026-10-05.md)

## 1.35-L Pre-Release

汇总 1.30 之后的原生开始菜单、系统设置、组件布局与顶部 Waybar 更新。新增四套顶部栏预设、完整快捷组件、整套配置导入、备份恢复与自启选项；优化折角、字体、托盘提示和窗口切换。修复图标悬停引发的样式路径累积卡顿，新增插件独立 Watchdog 与歌词按钮配色修订。

Consolidated changes since 1.30: native Start menus, system settings, component layouts and standalone Waybar presets/controls. Add bundle import/backup restore/autostart, refine corners/fonts/tray tips and move window activation off the UI thread. Fix GTK style-path accumulation during icon hover, add independent plugin watchdogs and theme-following lyric controls.

[完整更新记录 / Update notes](docs/update-notes-1.35-L-2026-10-05.md)

## 1.34-I

- 提供不依赖 Shorin 的通用顶部 Waybar，支持新安装与临时预览；已有本机配置保留。[说明 / Guide](docs/top-waybar.md)

- 新增独立 Waybar 配置页，可调整尺寸、间距和组件排列，保留现有主题与注释。

- 开始菜单重复打开更快，闲置三分钟后释放缓存；配置和应用变化会刷新。浮入淡出使用固定布局和临时画面缓存，完整应用列表避开动画填充。
- 默认应用补充默认终端；提供当前 Kitty 和同款 Alacritty 外观预设，一键部署前自动备份。
- 壁纸新增 Matugen 安装／卸载与可选自动配色，卸载保留配色与壁纸。
- 修复管理员授权后的崩溃，授权框改为紧凑布局。（G）

Standalone Waybar configuration with backups and targeted refresh. Faster cached Start opens, default terminal selection, Kitty/Alacritty presets with backups, optional wallpaper colors and Matugen package controls, plus compact administrator authorization dialogs.

[更新记录 / Update notes](docs/update-notes-1.34-I-2026-10-05.md)

## 1.33-G

修复 Wayland 下 Shift＋右键无反应的问题；按住显示红色“结束进程”，松开恢复“关闭窗口”。（G）

Fix unresponsive Shift + right-click on Wayland: hold Shift for red End process, and release it to restore Close window. (G)

[完整累计更新 / Consolidated update notes](docs/update-notes-1.33-G-2026-10-05.md)。

## 1.33-F

汇总 1.30 之后的更新：原生开始菜单与四套主题、独立系统设置、分体任务栏与四种材质、可拖动的组件布局及实时预览、托盘／声音／亮度组件。完善 Shift 终止、登录启动项删除和配置保护，并优化启动、歌词渲染与资源清理。[完整累计更新](docs/update-notes-1.33-F-2026-10-05.md)。

Changes since 1.30 include a native Start menu with four themes, independent system settings, split panels and four materials, draggable component layouts with live preview, and tray/audio/brightness controls. Improvements cover Shift termination, confirmed login-entry deletion, configuration preservation, startup, lyric rendering and cleanup. See the [consolidated update notes](docs/update-notes-1.33-F-2026-10-05.md).

开发阶段：1.32-B 稳定性；1.32-C 系统设置；1.32-D 主题与布局；1.32-E 系统组件；1.33-E 修复；1.33-F 登录启动项删除。中间编号未单独发布，原有 1.31 A／B 记录保留在 [CHANGELOG](CHANGELOG.md)。透明材质的背景模糊由窗口管理器提供。

Intermediate numbers identify development stages, not separate releases; published 1.31 A/B history is retained in the [changelog](CHANGELOG.md). Transparent-material background blur depends on the compositor.

## 1.31 A

插件常驻运行器现已默认优先使用 Rust，负责进程与管道管理、JSON 校验、超时、断管和进程组清理。源码安装自动构建，Arch 预构建流程包含运行器。未构建时可回退 Python，也可显式选择后端。Python 仍用于启动准备和现有插件本体，语言标签据实显示插件语言；迁移范围与验证方法见 [1.31 开发记录](docs/1.31-development.md)。

The resident plugin supervisor now prefers Rust by default. Source installation builds it, and the Arch packaging pipeline includes it. Python remains available as a fallback and still prepares packages, settings and translations. Plugin language badges describe the implementation, not the supervisor. See the [1.31 development notes](docs/1.31-development.md) for scope, backend selection and verification.

安装新增灵魂拷问：SSH 或非图形会话先确认是否继续，默认取消；普通桌面终端不受影响。

Installation now asks for confirmation in SSH or non-graphical sessions, defaulting to cancel; normal desktop terminals are unaffected.

## 中文

ADWS 为 Niri 提供桌面图标、底部任务栏、统一设置和插件系统，让日常桌面操作更接近一套完整而轻量的桌面体验。

1.25 已在 Arch Linux 与 Ubuntu 的 Niri 环境完成测试。ADWS 仍依赖 Niri、Waybar 和发行版提供的系统组件，不打算取代窗口管理器或 Linux 用户空间。

### 1.30 稳定版

1.30 Released    构建日期：2026-09-28

- MNWS 正式更名为 ADWS — Akizuki’s Desktop Workspace Solution。新的名字不再限定于 Niri，但当前版本仍以 Niri 为主要支持环境。命令统一改为 adws，安装时迁移旧配置，不保留 mnws 命令别名。
- 优化了 Peek，出现更早、切换更流畅，按桌面平铺顺序排列，并增加浮入淡出效果。
- 将设置入口统一为“桌面设置”和“任务栏设置”，任务栏样式、组件布局和插件配置终于放到一起了。
- 取消了滚轮对任务栏设置控件的误调整，滚动页面时不再顺手改掉配置。
- 任务栏项目卡右键新增“打开新窗口”和“以管理员权限运行”。
- 桌面图标支持原位重命名，非法名称和重名直接提示，不再另外弹出一个平铺窗口。
- 修复了部分输入法主题下，重命名切换中文导致桌面会话卡死的问题。
- 新建文件和文件夹也使用原位编辑，默认名称为 text.txt、markdown.md 和 folder；取消不会留下空文件。
- 新增固定应用：点击启动，本桌面打开后进入活动区，关闭后回到原来的固定位置。
- 同屏其他桌面运行的固定应用显示三点角标，点击回到最近操作的窗口，Peek 可继续按桌面和平铺顺序切换；其他物理屏幕按未开启处理。
- 固定区分隔线实时跟随聚焦背景色，没有活动窗口时也会保留。（C）
- 检查更新新增 Beta 渠道，支持 adws -u --preview 和 adws --update --preview；设置中也可选择，默认仍检查稳定版。（D）
- 修复了任务栏在开启窗口预览下偶发的卡顿bug。（1.28）
- 新增旧安装的一次性迁移与配置备份；旧插件单独保存，提供适配 ADWS 的 NCMLyricsBar。
- 提供 ADWS 1.30 稳定版源码包与 Arch Linux x86_64 预构建包。
- 新增首次设置向导：没有本地配置时自动打开，也可从设置重新进入；支持动效、配色预览、默认应用和启动器，确认后统一保存。
- 新增全局配置导入和导出，使用 Config.ad-yml；导入前校验并确认覆盖范围，保留备份，写入失败时恢复原配置。
- 初始设置新增壁纸页：默认保留现有设置，选图预览后确认应用；高级选项支持 awww、swww 和 swaybg，缺少工具时可确认安装 awww。
- 设置中的技术路径收进默认折叠的“诊断信息”，支持一键复制。
- 补齐设置窗口的 Niri 浮动规则和 Wayland 标识；桌面设置、任务栏设置、时钟与初始向导不再挤进平铺布局，新安装自动生效。
- 增加了可选的任务栏和设置选项卡动效，任务栏可以放在上下左右，高度、配色和窗口双排都能自己调整。
- 时钟支持上行大时间、下行小日期、自定义格式和秒数；NCMLyricsBar 1.1.0 保留动态占位、悬停切歌与竖排显示。
- 优化了安装和更新的恢复逻辑，取消、写入失败或组件启动失败时会尝试恢复原文件；恢复不完整会保留备份并明确提示。
- 安装、更新、卸载、配置导入和首次设置保存不会再同时抢着修改配置。
- 保留用户修改过的模板、配置软链接和文件权限，旧版本已经移除的默认模板不会再被带回来。
- 修复了首次设置保存失败后界面不能继续操作的问题，任务栏刷新失败时也会说明设置是否已经保存。
- 优化了旧版迁移：先检查安装记录，重复备份不会互相覆盖，替换随附歌词插件前也会保留旧包。
- 修复了配色刷新异常后不再跟随的问题，配色文件临时消失或写入异常时保留上一套有效颜色。
- 修复了插件断管后刷屏报错、关闭输出后一直等待，以及异常数值和损坏缓存记录导致启动失败的问题。
- 插件覆盖安装改为完整写入后再替换，中途失败不会把原来的插件包写坏。（1.30 稳定版）

在“任务栏设置”的外观页中设置任务栏位置、厚度、窗口单排／双排、同应用窗口堆叠和独立配色。双排仅作用于应用窗口，其他组件仍为单排；左右竖栏对应双列。分组按钮显示窗口数量，左键切回组内最近使用的窗口，右键管理窗口；可开启悬停窗口画面预览，点击缩略图或标题可切换窗口。

窗口悬停／聚焦过渡和设置选项卡淡入淡出可分别开启，默认关闭。设置选项卡动效在重新打开设置后生效。原有歌词组件动效开关继续独立控制。窗口画面预览需要 Niri 的录屏接口及 GStreamer PipeWire/PNG 插件；不支持时保留可点击的标题列表。升级时仍建议保留安装程序生成的备份。

### 1.25 Released 历史更新

- 帮助新增版本、构建日期、更新摘要。（B）
- 防止隐藏图标后的右键失效；顺便新增终端入口与退出确认。我觉得是个好功能。（C）
- 统一组件启停、状态查询及六级日志。（D）
- 移除了Koha D
- 提升了超级牛力。（E）
- 优化了安装逻辑，修复了一箩筐的bug（1.21）
- 简化了install，并直接在程序中添加了uninstall选项。（F）
- 优化了安装逻辑，启动器我之前忘记配置了。我的错。（1.22）
- 优化了任务栏菜单。（G）
- 优化了命令行参数处理逻辑。（H）
- 添加了安装时默认自启询问。
- 语言支持完善，但是除了中文外其他系统语言默认使用英文。
- 新增检查更新，支持 `--update` / `-u`，国内优先使用 GitHub 代理。
- 您是最新的！
- 新增 Language.md，介绍语言文件与概率文案的制作方法。
- 修复了设置开关被拉成Super面筋开关的问题。
- 优化了部分发行版下的默认 include 配置兼容性。
- 定型 Plugin API v1.0，支持插件独立翻译、七类设置及运行错误隔离。
- 将网易云歌词Sample插件正式命名为 NCMLyricsBar，升级至 1.0.1，保留旧插件配置。
- 优化了歌词的系统配色，原文、译文和分隔线终于不用挤一个颜色了。
- 修复了上游 Niri 窗口数据兼容问题，补充事件容错和断线重连。
- 提供 Arch Linux x86_64 的预构建安装包，安装时不再需要现场编译 Rust 和 C。（Pre-release）
- 修改了开始按钮的默认文字，提供了自定义icon功能。
- 优化了任务栏稳定性，优化了ADWS系列命令稳定性。
- 修复了特殊情况下任务栏变为英文的bug。（Released）

### 主要功能

- **桌面图标层**：显示、选择和排列桌面文件，提供文件操作、终端入口、简化菜单与安全退出确认。
- **时钟设置**：右键时钟打开设置，支持日期、星期和秒数；按系统时间地区推荐日期格式，也可手动选择。默认上行大时间、下行小日期；支持 `YYYY-MM-DD`、`HH:mm:SS` 等自定义格式（`MM` 月份，`mm` 分钟）。左键打开控制中心，可查看日历、添加/编辑/删除本地日程，并切换快捷开关、调节音量和所有可调节显示器的亮度。日程保存在 `~/.local/share/adws/agenda.json`。
- **底部任务栏**：显示 Niri 窗口、工作区、时钟和插件；窗口较多时自动滚动，支持任务栏右键菜单。
- **统一设置**：调整桌面、任务栏、组件顺序、前中后分区和插件设置；中间分区按整条任务栏真正居中。
- **开始按钮**：支持文字、发行版图标或自定义图片；默认图和悬停图可分别设置，并保留原有左键、右键和悬停提示逻辑。
- **启动器**：内置 fuzzel 与 rofi 预设，也可以填写自定义命令。rofi 预设沿用当前配色与毛玻璃效果。
- **Plugin API v1.0**：通过 `.mplg` 安装插件，支持插件翻译、七类设置、错误隔离和稳定的混合排序。
- **NCMLyricsBar 1.1.0**：读取 Firefox、Google Chrome、Chromium、Brave、Microsoft Edge 等浏览器的网易云音乐 MPRIS 会话；支持双语歌词、3:2 字号、分隔线、同步偏移、字体、颜色与自定义歌词 API。可选的实验功能还能从其他音乐平台读取曲目信息，再用当前歌词源匹配歌词。
- **中英文界面**：中文环境显示中文，其他系统语言统一使用英文；语言包和概率文案可以扩展。
- **命令行管理**：统一启停、状态、更新、卸载和六级日志；短参数与长参数都可使用。

### 环境要求

- Linux、Niri，以及支持 CFFI v2 的 Waybar。
- Python 3.11+、PyGObject（GTK 3/Gio）、PyCairo、Pillow 和 gtk-layer-shell。首次全新安装默认配备 Thunar、GVfs 和 Tumbler；集成、迁移和更新保留当前文件管理器。桌面和图标组均使用「默认应用」中的文件管理器。
- 源码构建需要 Rust 1.87+ / Cargo、C 编译器、Make、pkg-config，以及 GTK 3、gtk-layer-shell、json-glib 开发文件。Ubuntu / Mint 软件源中的 Rust 可能过旧；安装时会校验 Rust 和 Cargo 版本，并检查未加入图形会话 PATH 的用户 rustup 工具链。

系统设置、声音与亮度面板可在 X11 下打开；桌面图标层和 Niri 任务栏需要 Wayland / Niri。X11 下启动这些组件会直接提示，不会停止已有组件；Niri / Hyprland 显示器设置不会因残留会话变量误显示。X11 测试使用隔离虚拟显示，不代表完整 X11 桌面壳支持。
- 歌词插件需要浏览器启用 MPRIS，并正在播放 `music.163.com` 的音乐；其他平台支持需要在插件设置中手动开启实验选项。

任务栏使用仓库内的 `vendor/niri-ipc`，兼容上游 Niri 窗口数据与 Shorin 最小化扩展；上游不提供最小化接口时会回退到聚焦窗口。

### 从 MNWS 升级与已知限制

升级前先运行旧版 `mnws -S` 停止桌面和底栏，再运行新版安装程序；请勿先卸载旧版或删除配置。安装会迁移旧配置、更新路径并保留备份。旧插件单独保存，随包提供适配 ADWS 的 NCMLyricsBar；其他插件需要适配。安装后使用 `adws` 命令，不提供 `mnws` 别名。旧安装目录及普通文件形式的旧入口不会自动全部删除。

本次诊断发现旧 MNWS 底栏曾在静置时占满单核，重启后恢复；根因尚未确认，不能把本版本描述为已彻底修复所有卡顿。Arch 包已在构建主机及隔离测试中验证，完整的新设备登录、安装、卸载流程仍需要反馈。

### 安装

源码安装适用于大多数发行版：

```sh
git clone --branch v1.30 https://github.com/Haisairova-Official/ADWS.git ADWS
cd ADWS
./install.sh
adws -s
```

安装程序会检查依赖、增量构建原生组件、选择启动器、安装 `adws` 命令，并询问是否让桌面和任务栏随 Niri 自启。补齐依赖前会询问；迁移和安装会更新 ADWS 所需配置，并保留备份。

Arch Linux x86_64 用户可以使用 GitHub Release 中的 `ADWS1.30_for_arch.zip`。该包包含预构建原生组件，安装时无需 Rust、Cargo 或 C 编译器。详见 [Arch 安装说明](docs/arch-install.md)。

安装目录需要保留，因为命令入口会链接到其中的程序文件。若 `~/.local/bin` 尚未进入 PATH，安装程序会提供 `/usr/local/bin` 入口。

部分 Ubuntu 环境不接受数组形式的默认 Waybar `include`。ADWS 会把单个默认 `modules.jsonc` 引用转换为配置目录中的绝对路径字符串；转换前保存 `.adws-include-bak`，自定义引用和多文件 include 不受影响。

更多细节见 [安装说明](docs/installation.md)。

### 使用

```sh
adws -s                         # 启动桌面与任务栏
adws --status                   # 查看两者状态
adws config                     # 打开统一设置
adws layout apply --restart     # 应用任务栏布局
adws -u                         # 检查稳定版，确认后安装更新
adws -u --preview               # 检查 Beta 渠道（含预发布），确认后安装
adws --uninstall                # 卸载
```

`desktop` 和 `taskbar` 可以单独管理，例如 `adws taskbar -s`、`adws desktop -S`。使用 `--debug/-d` 在当前终端运行并输出日志，`-1` 至 `-6` 控制日志级别，默认为 `-4`。

检查到新版本后，命令行询问 `Y/n`（回车同意），设置界面弹出“确定 / 取消”；取消时不会下载安装。默认检查稳定版；使用 `adws -u --preview` 或 `adws --update --preview`，或在设置的“关于”页勾选“Beta 渠道（包含预发布版本）”，可同时检查稳定版和预发布版。渠道选择仅作用于本次检查，不改变默认渠道。检查以 GitHub Release 为准，开发分支提交需要先发布为预发布版本才能被检测到。检查版本和下载安装包时，中国大陆出口 IP 均优先尝试 `ADWS_GITHUB_PROXY` 配置的代理（默认 `https://gh-proxy.com/`），失败后回退 GitHub；国外直接访问 GitHub。

更新优先使用匹配的 Arch x86_64 预构建包，没有匹配包时构建对应版本源码（需要 Rust/Cargo、C 编译器和 GTK 开发依赖）。下载、校验和构建在独立目录完成，随后备份替换，保留用户配置、固定应用、图片及桌面状态，只重启原本正在运行的 ADWS 组件。安装失败会尝试恢复旧版本；日志保存在 `~/.local/state/adws/update-*.log`，旧安装备份保存在安装目录旁的隐藏备份目录中。请使用已安装的 `adws` 命令更新，开发 Git 检出不会被覆盖。

### 插件与 Sample

```sh
adws mplg build plugins/netease-lyrics
adws mplg install plugins/org.AkiACG_Community.NCMLyricsBar_1.1.0.mplg
adws mplg list
```

插件安装后可在“组件与插件”中启用、排序并设置。布局保存在 `~/.config/adws/taskbar-layout.json`，插件保存在 `~/.local/share/adws/plugins/`。

歌词插件设置提供“启用动画（淡入淡出与宽度过渡）”，默认关闭。开启后左右控制按钮淡入淡出；宽度设为 `0` 时，歌词与按钮占位以 280 毫秒贝塞尔缓入缓出平滑伸缩。固定宽度保持不变，并遵循系统关闭动画的设置。

仓库的 [samples](samples/) 包含可直接试用的示例资源，其中 [Popcat 开始按钮](samples/start-buttons/popcat/README.md) 默认闭嘴，鼠标移入时张嘴。两张图片尺寸一致，ADWS 会按任务栏高度等比显示。

详见 [歌词插件说明](plugins/netease-lyrics/README.md)、[Plugin API v1.0](docs/mplg-spec.md)、[语言文件指南](Language.md) 与 [桌面图标层说明](src/niri-desktop-layer/README.md)。

### 卸载

```sh
adws --uninstall
```

卸载默认为取消，确认后可以选择保留配置（默认保留）。ADWS 只移除属于自己的命令入口、原生组件和自动生成的自启项；共享 Waybar 配置、桌面文件和源码目录不会被直接删除。

### 许可证

ADWS 原创代码采用 **GNU GPL v3.0 或更新版本（GPL-3.0-or-later）**。第三方组件与 Sample 保留各自的许可证、来源和版权声明，详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## English

ADWS adds desktop icons, a bottom taskbar, unified settings and a plugin system to Niri, providing a lightweight but complete everyday desktop experience.

Version 1.25 has been tested with Niri on Arch Linux and Ubuntu. ADWS still relies on Niri, Waybar and distribution-provided system components; it does not aim to replace the window manager or the Linux user space.

### 1.30 stable release

1.30 Released    Build date: 2026-09-28

- MNWS is now ADWS — Akizuki’s Desktop Workspace Solution. The new name is no longer tied to Niri, but Niri remains the primary supported environment in this release. Commands now use adws; the installer migrates existing configuration without retaining mnws command aliases.
- Improve Peek responsiveness, order windows by workspace and tile position, and add float/fade transitions.
- Unify settings into Desktop Settings and Taskbar Settings, bringing taskbar appearance, component layout and plugin configuration together.
- Prevent accidental taskbar setting changes when scrolling; the wheel now scrolls the settings page.
- Add Open new window and Run as administrator to taskbar card context menus.
- Support inline desktop renaming, with inline invalid-name and collision errors instead of a separate tiled dialog.
- Fix desktop-session freezes when switching to Chinese input during renaming with certain input method themes.
- Use inline editing for new files and folders, defaulting to text.txt, markdown.md and folder; cancelling leaves no files behind.
- Add pinned apps: click to launch, move into the active area when opened on this workspace, and return to the saved pin position when closed.
- Show a three-dot badge for pinned apps running on another workspace of the same monitor. Click to focus the most recently used window; Peek lists it first, then the rest in workspace/tile order. Other physical monitors are treated as not running here.
- Keep the pinned-area separator in sync with the focused background color, including when no windows are active. (C)
- Add a Beta update channel via adws -u --preview or adws --update --preview and a Settings option; stable releases remain the default. (D)
- Fix intermittent taskbar stalls with window previews enabled. (1.28)
- Add one-way migration with configuration backups; retain old plugins separately and include NCMLyricsBar adapted for ADWS.
- Provide ADWS 1.30 stable source and Arch Linux x86_64 prebuilt packages.
- Add first-run setup when no local configuration exists, with a manual entry in Settings. Configure animations, preview colors, choose default apps and a launcher, then save on confirmation.
- Add global configuration import and export using Config.ad-yml, with validation, overwrite confirmation, backups and rollback on write failure.
- Added a wallpaper setup page: keep existing settings by default, preview images before applying, choose awww, swww or swaybg in advanced options, and optionally install awww when no tool is detected.
- Move technical paths in Settings into a collapsed Diagnostics section with a copy button.
- Install scoped Niri floating rules and consistent Wayland app IDs for desktop settings, taskbar settings, the clock and first-run setup, including fresh installations.
- Add optional taskbar and settings-tab animations, all four panel edges, configurable thickness and colors, and two rows of application windows.
- The clock supports a larger time above a smaller date, custom formats and seconds. NCMLyricsBar 1.1.0 retains adaptive width, hover playback controls and vertical layout.
- Improve installation and update recovery: cancellation, write failures and component startup failures trigger restoration of previous files; incomplete recovery retains backups and reports the problem.
- Serialize installation, updates, removal, configuration imports and first-run setup saves to prevent conflicting changes.
- Preserve user-edited templates, configuration symlinks and file permissions; do not restore unchanged default templates removed by the new release.
- Restore an interactive wizard after save failures and distinguish saved settings from a failed taskbar refresh.
- Validate installation records before migration, prevent backup-name collisions and back up the bundled lyrics plugin before replacing it.
- Keep theme refresh active after callback failures and retain the last valid palette while stylesheet files are temporarily missing or invalid.
- Fix cascading plugin broken-pipe errors, unbounded waits after output closes, oversized numeric values and invalid cache records that prevent startup.
- Stage complete plugin packages before replacement so failed copies preserve the installed package. (1.30 stable)

The Appearance tab in Taskbar Settings provides panel edge and thickness, one or two window rows, application grouping and independent state colors. Only application windows use two rows; other components remain in one row. Vertical panels use two columns. Group buttons show a window count; left-click returns to the most recently used member and right-click manages group members. Optional live window thumbnails allow selection by image or title.

Window hover/focus transitions and settings-tab crossfades are independently optional and off by default. Reopen Settings to apply tab animation changes. The existing lyric animation switch remains independent. Window thumbnails require Niri ScreenCast and GStreamer PipeWire/PNG plugins; a clickable title list remains available otherwise. Keep the backups created during installation when upgrading.

### 1.25 Released — previous updates

- Add version, build date and update summaries to help. (B)
- Fix the context menu when icons are hidden; add a terminal entry and exit confirmation. I think it is a nice feature. (C)
- Unify component controls, status queries and six logging levels. (D)
- Remove Koha D.
- Increase Super Cow Powers. (E)
- Improve installation logic and fix a basketful of bugs. (1.21)
- Simplify install and add an uninstall option directly to the program. (F)
- Improve installation logic: I forgot to configure the launcher earlier. My mistake. (1.22)
- Improve the taskbar menu. (G)
- Improve command-line argument handling. (H)
- Add a default-yes autostart prompt during installation.
- Improve language support; all system languages other than Chinese default to English.
- Add update checks via `--update` / `-u`, preferring a GitHub proxy in mainland China.
- You're up to date!
- Add Language.md explaining translation files and weighted messages.
- Fix settings switches stretching into Super gluten-strip switches.
- Improve default include configuration compatibility on some distributions.
- Finalize Plugin API v1.0 with package translations, seven setting types and plugin error isolation.
- Officially rename the NetEase lyrics Sample plugin to NCMLyricsBar, upgrade to 1.0.1 and preserve existing settings.
- Improve system-theme lyrics colors: the original, translation and separator no longer have to share one color.
- Fix upstream Niri window-data compatibility, with event tolerance and reconnection.
- Provide a prebuilt Arch Linux x86_64 archive so installation no longer compiles Rust and C on the spot. (Pre-release)
- Change the default Start-button text and add custom icon support.
- Improve taskbar stability and the reliability of the ADWS command suite.
- Fix the taskbar unexpectedly switching to English under special circumstances. (Released)

### Highlights

- **Desktop modes:** choose a mode from the desktop context menu or in Settings → Desktop and text. Workspace mode shows icon groups, Icon mode shows individual Desktop folder items on the default display, and Mixed mode places individual icons in the free space around groups. Desktop widgets have their own visibility setting.
- **Desktop icon groups:** right-click a group to create folders, text files or Markdown documents in its directory, change its view, or arrange its icons. Right-click a file to open, rename, trash or inspect it. The desktop background menu controls groups, widgets, wallpaper and default display.
- **Clock settings:** right-click the clock to configure date, weekday and seconds. Date formats follow the system time locale recommendation or your manual choice. The default two-line layout puts larger time above a smaller date. Custom formats support `YYYY-MM-DD`, `HH:mm:SS` and more (`MM` = month, `mm` = minute). Left-click does nothing.
- **Bottom taskbar:** show Niri windows, workspaces, the clock and plugins. Window items scroll when space runs out, and the taskbar has a context menu.
- **Unified settings:** configure the desktop, taskbar, component order, front/center/back sections and plugin settings. The center section aligns with the geometric center of the whole bar.
- **Start button:** use text, a distribution logo or custom images. Separate default and hover images preserve the normal left-click, right-click and tooltip behavior.
- **Launchers:** built-in fuzzel and rofi presets, plus custom commands. The rofi preset keeps the current color scheme and blur styling.
- **Plugin API v1.0:** install `.mplg` packages with plugin translations, seven setting types, runtime error isolation and stable mixed ordering.
- **NCMLyricsBar 1.1.0:** follow NetEase Music MPRIS sessions from Firefox, Google Chrome, Chromium, Brave, Microsoft Edge and other browsers, with bilingual lyrics, a 3:2 font ratio, separator, timing offset, fonts, colors and custom API support. An opt-in experimental setting can read track metadata from other music services and match it through the selected lyrics source.
- **Chinese and English UI:** Chinese locales use Chinese; all other locales use English. Translation files and weighted UI messages are extensible.
- **Command-line management:** unified start, stop, status, update and uninstall commands, plus six logging levels.

### Requirements

- Linux, Niri and Waybar with CFFI v2 support.
- Python 3.11+, PyGObject (GTK 3/Gio), PyCairo, Pillow and gtk-layer-shell. Fresh installations default to Thunar with GVfs and Tumbler. Integration, migration and updates preserve the chosen file manager. Desktop folders and icon groups follow the file manager selected in Default Applications.
- Source builds require Rust 1.87+ / Cargo, a C compiler, Make, pkg-config and development files for GTK 3, gtk-layer-shell and json-glib. Ubuntu / Mint may ship an older Rust version; installation validates both Rust and Cargo and also checks the user’s rustup toolchain when it is absent from the graphical session PATH.

System settings and sound/brightness panels can open on X11; the desktop icon layer and Niri taskbar require Wayland / Niri. Starting these components on X11 reports that requirement before stopping existing components. Stale compositor variables do not expose Niri / Hyprland display settings. Isolated virtual-display tests do not imply support for a complete X11 desktop shell.
- Lyrics require an MPRIS-enabled browser playing music on `music.163.com`; support for other services must be enabled explicitly in plugin settings.

The bundled `vendor/niri-ipc` supports upstream Niri window data and Shorin minimization extensions. When minimization is unavailable, ADWS falls back to focusing the window.

### Upgrading from MNWS and known limitations

Stop the old desktop and bottom bar with `mnws -S` before running the new installer. Do not uninstall MNWS or delete its configuration first. The installer migrates configuration, rewrites paths and preserves backups. Legacy plugins are kept separately; an ADWS-compatible NCMLyricsBar is included, while other plugins need porting. Use `adws` afterwards; no `mnws` aliases are provided. The old installation directory and regular-file command wrappers are not all removed automatically.

The old MNWS bar was observed consuming one CPU core while idle and recovered after restarting. Its root cause remains unconfirmed; this release does not claim to eliminate all stalls. The Arch package was checked on the build host and in isolated tests; fresh-device login, installation and removal still need broader validation.

### Install

Source installation works on most distributions:

```sh
git clone --branch v1.30 https://github.com/Haisairova-Official/ADWS.git ADWS
cd ADWS
./install.sh
adws -s
```

The installer checks dependencies, builds missing components, selects a launcher, installs the `adws` command and offers to start the desktop and taskbar with Niri. It asks before installing dependencies or changing existing configuration, and preserves or backs up existing files.

Arch Linux x86_64 users can download `ADWS1.30_for_arch.zip` from the GitHub Release. It includes prebuilt native components, so Rust, Cargo and a C compiler are not required during installation. See the [Arch installation guide](docs/arch-install.md).

Keep the installation directory: command entries link to its program files. If `~/.local/bin` is not already on PATH, the installer can place entries in `/usr/local/bin`.

Some Ubuntu environments reject the default Waybar `include` in array form. ADWS converts a single default `modules.jsonc` include to an absolute string path in the configuration directory. It saves `.adws-include-bak` first and preserves custom or multi-file includes.

See [installation details](docs/installation.md) for more information.

### Usage

```sh
adws -s                         # Start desktop and taskbar
adws --status                   # Show both states
adws config                     # Open unified settings
adws layout apply --restart     # Apply the taskbar layout
adws -u                         # Check stable Releases
adws --uninstall                # Uninstall
```

Manage `desktop` and `taskbar` separately with commands such as `adws taskbar -s` and `adws desktop -S`. Run either component in the current terminal with `--debug/-d`; `-1` through `-6` select the log level, with `-4` as the default.

When an update is available, the CLI asks `Y/n` (Enter accepts), and Settings presents OK / Cancel. Cancelling does not download or install the update. Stable releases are checked by default. Use `adws -u --preview` or `adws --update --preview`, or select “Beta channel (include prereleases)” on the About page in Settings, to include prereleases. The selection applies to the current check without changing the default channel. Checks use GitHub Releases; development branch commits must first be published as prereleases to be detected. Both version checks and package downloads use `ADWS_GITHUB_PROXY` in mainland China (default `https://gh-proxy.com/`), falling back to GitHub on failure. Elsewhere they access GitHub directly.

Updates prefer a matching Arch x86_64 prebuilt package; otherwise they build the selected release from source, requiring Rust/Cargo, a C compiler and GTK development dependencies. Downloads, validation and builds finish in staging before a backed-up replacement. User settings, pins, images and desktop state are preserved; only previously running ADWS components are restarted. Failed installations attempt to restore the previous version. Logs are saved to `~/.local/state/adws/update-*.log`; installation backups are kept in hidden directories beside the installation. Run updates from the installed `adws` command; Registered source installations can update normally, even when they contain `.git`. Explicit `.adws-development` markers protect developer workspaces.

To try the independent Rust taskbar, run `./adws build-taskbar-preview`, then `./adws taskbar-preview --nested`. This opens a separate Niri window using the ADWS layout, stylesheet and panel plugins. Close the window or press Ctrl+C to finish. The nested session has its own windows and tray registrations.

### Plugins and samples

```sh
adws mplg build plugins/netease-lyrics
adws mplg install plugins/org.AkiACG_Community.NCMLyricsBar_1.1.0.mplg
adws mplg list
```

Enable, order and configure installed plugins in **Components and plugins**. Layout is stored in `~/.config/adws/taskbar-layout.json`; plugin packages are stored in `~/.local/share/adws/plugins/`.

The lyrics settings offer **Enable animations (fade and width transitions)**, off by default. Controls fade in and out; with width set to `0`, lyrics and controls resize using a 280 ms cubic Bezier ease-in-out transition. Fixed width stays unchanged. System settings that disable animations take precedence.

The [samples](samples/) directory contains ready-to-use example resources. The [Popcat Start button](samples/start-buttons/popcat/README.md) keeps its mouth closed normally and opens it on hover. Both images have identical dimensions and scale proportionally with the taskbar height.

See the [lyrics plugin guide](plugins/netease-lyrics/README.md), [Plugin API v1.0](docs/mplg-spec.md), [language-file guide](Language.md) and [desktop icon guide](src/niri-desktop-layer/README.md).

### Uninstall

```sh
adws --uninstall
```

Uninstall defaults to cancellation. After confirmation, keeping configuration defaults to Yes. ADWS removes only its own command entries, native components and generated autostart entries; shared Waybar configuration, desktop files and the source directory are not deleted directly.

### License

Original ADWS code is licensed under **GNU GPL version 3 or any later version (GPL-3.0-or-later)**. Third-party components and samples retain their own licenses, sources and copyright notices. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Development checks / 开发检查

```sh
python3 -m unittest discover -s tests
xvfb-run -a env GDK_BACKEND=x11 python3 tests/check_plugin_settings_gui.py
xvfb-run -a env GDK_BACKEND=x11 python3 tests/check_layout_order_gui.py
make -C src/panel-rows check
cargo test --locked --manifest-path src/adws-taskbar/Cargo.toml
dbus-run-session -- xvfb-run -a env GIO_USE_VFS=local GDK_BACKEND=x11 cargo test --locked --manifest-path src/adws-taskbar/Cargo.toml -- --ignored
# After ./adws build-taskbar-preview
python3 tests/check_rust_taskbar_wayland.py
```

GUI checks require Xvfb and complement testing in a real Niri session.

### Wallpaper setup / 壁纸设置

Added a wallpaper setup page: keep existing settings by default, preview images before applying, choose awww, swww or swaybg in advanced options, and optionally install awww when no tool is detected.

Existing wallpaper services are preserved unless you confirm switching. Images remain external files and are not included in Config.ad-yml; keep them at the saved path. Startup restores the chosen wallpaper only when no wallpaper service is already running.

壁纸图片保留在原路径，不打包进 Config.ad-yml。已有服务需要确认才会切换；登录时仅在没有壁纸服务运行的情况下恢复所选壁纸。


### 2026-10-05 字体与吸附修复

修复任务栏吸附动画在缺少绘制帧时停住；默认配置、生成和升级迁移加入 Nerd Symbols 字体回退，保留自定义文字字体。

### 应用缩放与侧边栏

“默认应用 → 应用缩放”可按应用指定 50%–400% 的启动缩放，支持 Qt / WPS 和 Chromium / Electron / 飞书。保存后完全退出应用再重新打开；“恢复原始启动命令”保留其他启动项修改。固定缩放不会在跨屏移动时自动变化。

桌面文件右键选择“用指定应用打开”，可选择已安装应用打开选中的文件，不改变默认关联。

运行 `adws sidebar`，或通过内置任务栏组件打开侧边栏。入口跟随按钮所在屏幕与位置，重复点击或按 Esc 收起，点击外部自动关闭。窗口动效跟随任务栏动效开关。背景采用半透明毛玻璃：使用 `launcher` layer 命名空间匹配合成器模糊规则；不支持模糊的环境保留半透明效果。动画在固定窗口表面内绘制，避免逐帧调整窗口边距；关闭后短暂复用进程和单个已隐藏窗口，任务栏通过 Rust 直接通知已运行的侧边栏，悬停入口时预先准备隐藏窗口，避免点击时启动 Python；命令行仍可通过轻量入口切换；隐藏时停止绘制，闲置 60 秒后释放窗口并退出（运行中的计时器仅保留提醒）。隐藏期间配置改变会重新加载；复用进程跟随本次调用的界面语言。支持 ext-background-effect-v1 的 Wayland 环境由 C 原生模块让退出的可见区域与模糊区域同步收回；模糊区域合并处理，打开期间保持稳定以减少重复计算；旧合成器与 X11 保留透明度动效。后台结果在动效结束后分批更新，设备说明保持单行，避免同时刷新和高度跳变。

- **通知**：读取现有 Mako / Dunst 通知服务，当前通知与折叠历史分开显示，按应用分组并支持分批展开，刷新保留折叠状态。Wi-Fi、蓝牙、音量和所有可调节显示器的亮度直接在面板操作；可见时定期同步外部变化，隐藏后停止轮询。快捷操作固定在下方。勿扰仅在通知服务提供支持时可用。
- **小组件**：添加、移除、拖动卡片标题排序，并切换紧凑或宽卡片；布局自动保存。包含媒体控制、系统监视、便签、日历、待办和计时器。待办与便签保留；日历使用统一月份网格，区分今天、选中日期与日程圆点，支持月份切换和返回今天，并列出未来七天日程；控制中心可点击近期日程直接编辑；计时器关闭侧边栏后继续，结束时发送通知。
- **天气**：手动指定城市，以卡片显示当前天气、体感、湿度、风速、紫外线、能见度、气压、降水量、日出日落、昼长、月相与月升月落，以及接下来几小时和三天预报；逐小时卡片按可用宽度排列，直接显示降雨概率，并绘制温度曲线和降雨概率柱形图；补充今日高低温、风向、阵风和云量。日出日落时间解析不受系统语言影响。读取时显示进度，失败保留上次成功结果与更新时间；数据来自 wttr.in。点击“使用当前位置”先请求系统位置服务；失败后必须单独允许才会通过 ipapi.co 查询 IP 大致位置。拒绝或失败时自动潮汐显示灰色；手动城市仍可使用。位置仅用于本次面板，清除位置会丢弃旧请求结果。

- **潮汐趋势**：使用 [Open-Meteo 海洋 API](https://open-meteo.com/en/docs/marine-weather-api) 的免费非商业公开接口，无需密钥。展示含潮汐影响的平均海平面高度模型、未来两天曲线与估算高低点，标明网格距离和时区；不是港口实测潮汐表，不用于航海。城市坐标无有效潮位时，最多追加一次批量查询，在 15/30/45 公里搜索环的候选中选择最近的有效模型网格；实际返回网格必须在原位置 50 公里内，并显示坐标、距离及“附近网格模型估算”。该标记不代表港口观测站；附近仍无有效数据时显示不可用，网络故障不触发扩展查询，无后台定时联网。指定城市后直接解析城市坐标并查询潮位，无需获取设备位置或 IP；保存的城市在打开天气页时查询，失败可手动重试。海面与潮位曲线合并，平滑曲线保留采样点和高低点，缺失数据不跨段连接；波纹在曲线下方缓慢流动，跟随动效开关。曲线上的点代表当前时刻的插值模型预报，标注查询地点的当地时间和潮位，不是实时测量；缺测或超出预报时段不显示该点。标记可见时每 30 秒更新，隐藏页面或海面滚出视口后停止绘制与计时。曲线与文字绘制资源复用，窗口缓存到期或退出时清理被分页容器解绑的页面、小组件和菜单；背景减轻多层不透明度叠加。开关动画跟随显示帧推进，使用物理像素对齐的临时画面缓存；动画结束后释放画面缓存，布局未变时切页不重复拆装卡片。切页时复用页面快照，设备状态更新推迟到动效结束；即使 Wayland 暂停发送帧回调，开关动画也会按时完成。

交互参考 Windows 通知中心与小组件面板，工具分区参考 [StatIndet/quickshell](https://github.com/StatIndet/quickshell)，实现由 ADWS 独立编写。

源码构建前检查 Cargo 用户目录、实际构建目录及其父目录的 `config`／`config.toml` 和源相关环境变量；已有源配置（包括国内镜像、自定义源、离线 vendor）直接沿用，不叠加新的源。配置无法解析时报告文件位置，修复后再继续。没有现成源配置时，仅在中文环境询问是否为本次构建使用 [RsProxy](https://rsproxy.cn/) 国内 Cargo 镜像；其他语言环境不询问。不会修改全局 Cargo 配置，系统软件包仍使用系统的软件源。

侧边栏也可在“组件与插件 → 添加组件”中作为内置任务栏组件添加。左键切换侧边栏，右键打开侧边栏设置；可拖动位置或移除，仅允许添加一个。不会自动改变已有布局。

剪贴板历史使用 ADWS 毛玻璃卡片，支持搜索、逐条删除、清空确认、回车复制和 Esc 收起。搜索覆盖已读取的最多 500 条记录，每批绘制 80 张匹配卡片，点击“显示更多”继续浏览旧记录；删除后保留相邻记录的选中位置，Ctrl+F 回到搜索。可见的 PNG/JPEG 记录在后台生成缩略图；点击“查看内容”或在记录上按空格查看文本，Delete 删除选中的记录。图片读取限制为 8 MiB / 1600 万像素，文本预览限制为 64 KiB；超限或预览失败仍可复制完整原始内容。缩略图仅在内存缓存最多 24 张，关闭时释放。标题栏的图钉可将整个窗口置顶：拖动标题可移动，失焦、复制和再次点击入口均保持打开，点击 × 关闭；取消窗口置顶恢复失焦收起。卡片图钉用于固定记录，两者独立。固定记录置顶，清空普通历史仍会保留；取消固定会先放回普通历史。固定内容保存在 `~/.local/share/adws/clipboard-pins/`（遵循 `XDG_DATA_HOME`），最多 100 条、单条 32 MiB。需要 `cliphist` 与 `wl-clipboard`。
