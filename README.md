# Bluetooth Audio Codec Monitor · 蓝牙音频编解码监视器

[简体中文](#简体中文) · [English](#english)

一个面向 Windows 的桌面工具，实时查看当前已连接的蓝牙音频设备正在使用的经典蓝牙 A2DP 编解码器（SBC、AAC、aptX、aptX HD、LDAC 等），并显示设备名称、连接状态、传输协议、默认输出设备与最近捕获事件。界面提供完整的简体中文与英文文本，可随时切换。

A Windows desktop utility that shows the Bluetooth Classic A2DP codec currently used by the connected Bluetooth audio device (SBC, AAC, aptX, aptX HD, LDAC and more), together with the device name, connection state, transport, default output device and recent capture events. The UI is fully localized in Simplified Chinese and English and can switch language at runtime.

- 仓库 / Repository: <https://github.com/dwklz/BluetoothAudioCodecMonitor>
- 发布 / Releases: <https://github.com/dwklz/BluetoothAudioCodecMonitor/releases/latest>
- 许可证 / License: MIT

---

<a id="简体中文"></a>

## 简体中文

### 项目简介

**蓝牙音频编解码监视器**是一个免安装的 Windows 桌面小工具。它不安装驱动、不改系统设置、不联网，只读取本机已有的蓝牙音频状态与 Windows 事件，如实展示当前链路信息。系统无法提供的信息不会被猜测或伪造。

界面为浅色单页布局：左侧是设备与当前编解码器主视图，右侧是“最近事件”时间线和“技术详情”。程序每 1.5 秒自动刷新一次设备与默认输出状态，也可以点击右上角“刷新”立即重扫。右上角语言按钮可在“中文 / EN”之间切换，选择会被保存。

### 界面截图

真实运行状态（当前机器未连接 A2DP 设备，普通权限启动）：

![真实运行状态：空闲](docs/screenshots/real_idle.png)

演示模式界面（界面会明确标注“演示预览模式”，数据为示例，不是真实读数）：

| 已捕获 LDAC | 已捕获 SBC | 等待音频流 | 非 A2DP 连接 |
| --- | --- | --- | --- |
| ![LDAC 演示](docs/screenshots/demo_ldac.png) | ![SBC 演示](docs/screenshots/demo_sbc.png) | ![等待音频流演示](docs/screenshots/demo_waiting.png) | ![非 A2DP 演示](docs/screenshots/demo_non_a2dp.png) |

### 功能特性

- **实时编解码器检测**：通过 Windows ETW 订阅 `Microsoft-Windows-BthA2DP` 事件，或用 AltA2DP 驱动只读状态，识别当前正在使用的 A2DP 编解码器。
- **完整的设备状态**：显示当前蓝牙音频设备名称、蓝牙地址、连接状态、连接类型（经典 A2DP / HFP / LE Audio / 其他）、是否为默认输出，以及已配对但未连接的设备。
- **自动更新**：设备连接、断开、切换或编解码器变化时自动更新；每 1.5 秒重扫，支持手动刷新。
- **最近事件时间线**：记录监控启动、设备连接/断开、编解码器检测与切换、测试音结果等。
- **技术详情**：显示传输协议、编解码参数（仅 AltA2DP 提供时）、标准 Codec ID、Vendor ID、Vendor Codec ID、捕获来源、最近捕获时间、ETW 状态、A2DP 事件计数与默认输出设备。
- **AltA2DP 支持**：检测到 Alternative A2DP Driver 接管时自动切换数据源，普通权限即可读取，无需管理员权限。
- **中英文双语**：所有界面文案、历史事件与提示均随语言切换即时重译；首次启动跟随 Windows 显示语言，可在界面切换并持久化，也可用 `--lang` 临时覆盖。
- **测试音**：需要时通过默认输出播放约 0.8 秒轻音，促使 Windows 在音频流结束时汇总本次 A2DP 编解码器。
- **演示模式**：内置 8 种界面状态，无蓝牙设备也可预览。
- **隐私友好**：所有检测在本机完成，不联网、不录音、不保存播放内容、不修改系统设置。

### 安装与运行

#### 使用便携版（推荐）

1. 从 [Releases](https://github.com/dwklz/BluetoothAudioCodecMonitor/releases/latest) 下载 `BluetoothAudioCodecMonitor-portable-win-x64.zip`，解压到任意目录。
2. 双击 `BluetoothAudioCodecMonitor.exe`（免安装）。
3. 连接蓝牙耳机或音箱，并在电脑上播放声音。

运行条件：

- **AltA2DP 驱动接管 A2DP**：普通权限即可，程序自动读取驱动状态，无需管理员权限。
- **Windows 自带 A2DP 驱动，普通权限启动**：顶部出现黄色横幅，点击 **“启用实时监控”** 并在 UAC 提示中确认，程序会以管理员身份重新启动；也可直接右键 exe 选择“以管理员身份运行”。
- **Windows 自带 A2DP 驱动，已以管理员身份启动**：程序启动 ETW 监听后自动识别。

> **为什么有时需要管理员权限？**
> 使用 Windows 自带蓝牙音频驱动时，当前编解码器只能从蓝牙驱动的 ETW 实时事件中读取，而实时 ETW 会话在 Windows 上要求管理员权限。使用 AltA2DP 驱动时，编解码器状态来自该驱动的只读注册表值，普通权限即可读取。没有权限且驱动状态不可用时，程序不会伪造或猜测编解码器，只会如实显示“未启用实时监控 / 不可用”，其余可读取的信息照常显示。

#### 从源码运行

需要 Windows 10/11 x64 与 Python 3.11+（开发环境为 Python 3.13）。

```powershell
python -m pip install -r requirements.txt
python app.py
```

### 命令行参数

```text
python app.py [--lang {zh,en}] [--demo [SCENARIO]] [--screenshot PATH]
```

| 参数 | 说明 |
| --- | --- |
| `--lang {zh,en}` | 仅本次运行强制使用指定界面语言，不修改已保存的语言设置。 |
| `--demo [SCENARIO]` | 以示例数据启动界面预览；不指定场景时为 `ldac`。可用场景：`ldac`、`sbc`、`aac`、`waiting`、`starting`、`non_a2dp`、`no_device`、`error`。 |
| `--screenshot PATH` | 启动后等待窗口渲染完成，将界面保存为 PNG 并退出；便于文档截图与离线检查，通常配合 `--demo`、`--lang` 使用。 |

便携版 exe 支持相同参数，例如：

```powershell
BluetoothAudioCodecMonitor.exe --demo ldac --lang en
BluetoothAudioCodecMonitor.exe --demo waiting --lang zh --screenshot docs\screenshots\demo_waiting.png
```

### 数据来源与显示规则

| 显示项 | 来源 | 说明 |
| --- | --- | --- |
| 设备名称 | 注册表 `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render` 端点属性与 `HKLM\SYSTEM\CurrentControlSet\Enum\BTHENUM\...\FriendlyName` | 自动去掉 “Hands-Free”“耳机 (...)” 等系统包装字样。 |
| 连接状态 | 音频端点 `DeviceState == 1`（活动） | 每 1.5 秒重扫；断开/重连写入“最近事件”。 |
| 连接类型 | 端点 PnP 路径分类：经典蓝牙 A2DP（`{0000110B-…}`）、免提通话 HFP（`BTHHFENUM`）、低功耗音频 LE / 其他蓝牙 | 仅经典蓝牙 A2DP 在编解码器检测范围内。 |
| 当前编解码器（Windows 驱动） | Windows ETW 提供程序 `Microsoft-Windows-BthA2DP`（GUID `8776ad1e-5022-4451-a566-f47e708b9075`） | 通过原生 ETW/TDH API 采集。只采信两类证据：① 播放方向的 `A2dpStreaming` 摘要事件；② `AvdtpSetConfigInfo`（成功）且 12 秒内同一设备出现 `A2dpStreamingStart` 确认。配置成功但尚未出现流启动时显示“等待”，不会提前显示编解码器；能力列表与失败配置不视为正在使用。 |
| 当前编解码器（AltA2DP 驱动） | `HKLM\SYSTEM\CurrentControlSet\Services\AltA2DP\Parameters\Devices\Current\<0000+地址小写>` 中的 `Codec` / `Opened` | 仅当设备由 AltA2DP 接管、`Opened == 1` 且 `Codec` 在已校准映射中才显示；普通权限可读。 |
| 编解码参数 | AltA2DP `Current\<设备键>` 的 `LdacChannelMode` / `LdacSamplingFrequency` / `LdacSampleFormat` / `Bitrate` | 仅在编解码器来自 AltA2DP 且值在已校准映射内时显示；未校准值、`Bitrate=0` 一律省略。 |
| 标准 / 厂商 Codec ID | ETW 原始字段或 AltA2DP `Codec` 映射 | 原样展示；标准编解码器没有的 Vendor ID / Vendor Codec ID 行自动隐藏。 |
| 传输协议 | A2DP 端点判定 | 技术详情中显示“A2DP · 经典蓝牙 · 立体声输出”“A2DP · 等待编解码器事件”或“非 A2DP · …”。 |
| 采样率 / 声道数 / 比特率 | **不固定显示**（AltA2DP 除外） | Windows 不向应用公开自带 A2DP 链路的这三项协商结果，因此界面不设置固定指标卡，也不会标注“无法获取”；只有 AltA2DP 给出已校准值时，才作为“编解码参数”一行展示。 |
| 默认输出设备 | `pycaw` 读取系统当前默认播放设备 | 用于判断当前 A2DP 设备是否为默认输出，以及测试音会从哪个设备播放。 |
| ETW 状态 / A2DP 事件计数 | 监听线程自身状态 | 区分“相关 A2DP 事件”和“无法解析”的计数。 |

> 程序不订阅 `Microsoft-Windows-BTH-AudioClassDriver-Events`（`ddb6da39-…`）。实测该提供程序在播放时每秒产生约 1,500 条与编解码器无关的二进制事件，不含任何 A2DP codec 字段，还会挤占缓冲区导致丢事件。编解码器字段只来自 BthA2DP。

为了在部分 Windows 版本（驱动遥测清单未系统级注册）上也能解析字段，监听启动前会以只读方式调用 TDH 的 `TdhLoadManifestFromBinary`，把系统自带的 `btha2dp.sys` / `bthport.sys` 事件清单加载到本进程缓存；不写注册表、不改系统设置。

#### Windows 上报时机说明

实测 Windows 在音频流**结束时**（暂停、停止或切换）才通过 `A2dpStreaming` 汇总本次流的编解码器；开始播放时的 `A2dpStreamingStart` 不携带 codec 字段。因此即使音乐正在播放，只要从未暂停过，界面也可能停在“等待音频流”。暂停一次音乐，或点击“播放测试音”，即可触发汇总。这是系统事件的客观行为，程序不会凭空猜测。

### Alternative A2DP Driver（AltA2DP）支持

当设备的 A2DP 节点由 `AltA2DP` 服务（驱动 `AltA2DP.sys`）接管时，微软 `BthA2dp.sys` 不再工作，BthA2DP ETW 不会产生任何事件。程序会自动检测这种情况（读取 `HKLM\SYSTEM\CurrentControlSet\Enum\BTHENUM\{0000110B-…}\<实例>\Service` 是否为 `alta2dp`），并改从驱动公开的只读注册表状态读取：

- 路径：`HKLM\SYSTEM\CurrentControlSet\Services\AltA2DP\Parameters\Devices\Current\0000<蓝牙地址小写>`（例：`010203041D59` → `0000010203041d59`）。
- 只有 `Opened == 1`（A2DP 流已打开）才认为编解码器正在使用；`Opened == 0` 时显示等待播放，不沿用上一次的配置。
- `Codec` 位标志与编解码器身份（已在 AltA2DP 配置界面逐项选择并对照注册表校准）：

| `Codec` | 编解码器 | A2DP 标识 | 校准状态 |
| --- | --- | --- | --- |
| `1` | SBC | Standard `0x00` | 已在本机实测 |
| `2` | AAC | Standard `0x02` | 已在本机实测 |
| `4` | LDAC | Vendor `0x012D` / Codec `0x00AA` | 已在本机实测 |
| `8` | aptX | Vendor `0x004F` / Codec `0x0001` | 按 UI 位标志顺序推断，未在支持 aptX 的硬件上实测 |
| `16` | aptX HD | Vendor `0x00D7` / Codec `0x0024` | 同上，未实测 |
| `32` | aptX LL | Vendor `0x000A` / Codec `0x0002` | 同上，未实测 |

LDAC 参数只输出已校准项：`LdacChannelMode=1` → 立体声；`LdacSamplingFrequency=4` → 96 kHz、`16` → 48 kHz；`LdacSampleFormat=2` → 24 位；`Bitrate` 按 bit/s 换算为 kbps（如 `330000` → `330 kbps`，使用十进制四舍五入；`0` 不显示）。未校准的枚举值不显示。

该模式下界面徽章显示“AltA2DP 驱动监控中”，技术详情中 ETW 状态显示“未使用 ETW（AltA2DP 驱动）”；测试音按钮不参与确认，驱动状态会自动刷新。

### 已收录的编解码器映射

标准类型（Codec ID）：

| ID | 名称 |
| --- | --- |
| `0x00` | SBC（Subband Codec） |
| `0x01` | MP3 |
| `0x02` | AAC（MPEG-2/4 AAC） |
| `0x03` | USAC（MPEG-D USAC） |
| `0x04` | ATRAC |

厂商类型（标准 ID `0xFF`，按 `(Vendor ID, Vendor Codec ID)` 匹配）：

| Vendor ID | Vendor Codec ID | 名称 |
| --- | --- | --- |
| `0x004F` | `0x0001` | aptX |
| `0x00D7` | `0x0024` | aptX HD |
| `0x000A` / `0x00D7` | `0x0002` | aptX LL |
| `0x000A` | `0x0001` | FastStream |
| `0x000A` | `0x0104` / `0x0105` / `0x0106` | TWS v3 AAC / MP3 / aptX |
| `0x012D` | `0x00AA` | LDAC |
| `0x0075` | `0x0102` / `0x0103` | Samsung HD / Samsung SSC |
| `0x053A` | `0x484C` | LHDC |

未收录的 ID 一律显示为“未知编解码器”，同时在“技术详情”里保留原始十六进制 ID，不做猜测。

### 测试音

点击左下角 **“播放测试音”**，程序会通过系统默认输出设备播放约 0.8 秒、48 kHz 的轻音（440 Hz + 660 Hz 双音，幅度 0.10），用于触发 A2DP 流并让 Windows 在流结束时上报 `A2dpStreaming`。

- 按钮仅在“实时监控已启用 + 有活动 A2DP 设备 + 该设备正是默认输出”时可用，否则灰显并给出原因提示。
- 播放后 5 秒内若仍未捕获到该设备的可解析 A2DP 事件，“最近事件”会写入提醒。
- 音频临时生成在 `%LOCALAPPDATA%\BluetoothAudioCodecMonitor\negotiation_tone.wav`，播放结束后不做任何录制。

### 演示模式

不连接真实设备也可以查看各种界面状态。演示数据均明确标注“演示”，不会联网，也不会读取真实设备。

```powershell
python app.py --demo ldac
python app.py --demo waiting --lang en
```

可选场景：`ldac`（默认）、`sbc`、`aac`、`waiting`、`starting`、`non_a2dp`、`no_device`、`error`。

### “不可用 / 未知编解码器”的约定

- **不显示永远拿不到的信息**：使用 Windows 自带驱动时，采样率、声道数、比特率不由系统提供，界面不展示这三项；仅当 AltA2DP 驱动给出已校准参数时才在“编解码参数”一行显示。
- **不可用**：仅用于当前状态下暂时不适用、或监控尚未运行时的场景提示（如未连接、非 A2DP 连接、未启用实时监控）。
- **未知编解码器**：事件字段已捕获但 ID 未收录，保留原始 ID。
- 当前状态下没有值的详情行（例如标准编解码器的 Vendor ID、尚未捕获时的捕获来源/时间）自动隐藏，不显示无意义的“—”。
- 程序内部没有任何“按编解码器反推码率/采样率”的逻辑，并有自动化测试保证。

### 配置与本地文件

用户数据目录默认为 `%LOCALAPPDATA%\BluetoothAudioCodecMonitor\`，可用环境变量 `BTAC_CONFIG_DIR` 覆盖（便于测试或便携使用）。

| 文件 | 用途 |
| --- | --- |
| `settings.json` | 保存界面语言，格式为 `{"language": "zh"}` 或 `{"language": "en"}`。在界面点击语言按钮时写入。 |
| `error.log` | 仅在程序发生未捕获异常时追加错误堆栈，便于排查启动闪退。 |
| `negotiation_tone.wav` | 播放测试音时生成的临时音频文件，约 0.8 秒。 |

语言优先级：`--lang` 参数 > `settings.json` 中保存的选择 > Windows 显示语言（中文系统用 `zh`，其余用 `en`）。

### 常见问题排查

| 现象 | 可能原因与处理 |
| --- | --- |
| 顶部一直提示“未启用实时监控” | 未以管理员权限运行，且未使用 AltA2DP 驱动。点击横幅上的“启用实时监控”并在 UAC 中选择“是”，或右键以管理员身份运行。 |
| 使用了 Alternative A2DP Driver，编解码器一直不显示 | 确认耳机通过 AltA2DP 连接并正在播放（`Opened=1`），程序会自动切换为“AltA2DP 驱动监控中”，无需管理员权限；停止播放时只显示等待。若 `Codec` 为未校准值，会如实显示等待而不猜测。 |
| 已显示设备已连接、音乐也在播放，但编解码器停在“等待音频流” | Windows 在音频流结束时才上报含 codec 的 `A2dpStreaming` 摘要，开始播放的 `A2dpStreamingStart` 不带 codec 字段。暂停一次音乐或点击“播放测试音”即可确认；若仍无结果，检查耳机是否被设为默认输出。若提示“已收到 N 条相关事件，尚未确认”，说明驱动有上报但尚未出现带 codec 的流摘要/配置；若提示“无法解析”，说明驱动版本未通过 ETW 暴露编解码器字段。 |
| 已连蓝牙耳机，但显示“不支持检测 / 非 A2DP” | 当前连接只是免提通话（HFP）或低功耗音频（LE），经典蓝牙 A2DP 未连接。在 Windows 声音设置中把该设备用作“立体声输出”后重试。 |
| “默认输出设备”显示非蓝牙 A2DP | 声音当前从扬声器、HDMI 或其他设备输出，A2DP 流不会到达耳机。把默认输出切到蓝牙耳机后再播放。 |
| 连接或切换耳机后界面一两秒才更新 | 正常现象：每 1.5 秒重扫一次设备，观察与切换需等待下一次确认（配置阶段最长等待 12 秒内的流启动确认）。可点击“刷新”立即重扫。 |
| 英文界面里仍有中文 | 设备名称、蓝牙地址等原始系统数据保持原样；若界面标签出现中文，请提交 issue 并附截图。 |
| 启动时闪退 | 查看 `%LOCALAPPDATA%\BluetoothAudioCodecMonitor\error.log`。 |

### 从源码构建与测试

```powershell
python -m pip install -r requirements-dev.txt

# 单元测试、ETW 线程管线测试与界面测试（共 64 项）
python -m unittest discover -s tests -v

# 代码检查
python -m ruff check app.py core ui tests build.py scripts --select E9,F63,F7,F82,F401,F841

# 重新生成图标（可选，写入 assets/app.ico）
python scripts/make_icon.py

# 打包 exe、便携 zip 与 SHA256 校验文件
python build.py
```

构建产物：

- `dist/BluetoothAudioCodecMonitor/BluetoothAudioCodecMonitor.exe`：免安装目录版（PyInstaller `--windowed`，内置 PySide6 与依赖）。
- `dist/BluetoothAudioCodecMonitor-portable-win-x64.zip`：目录版压缩包，内含 `README.md`、`LICENSE` 与 `docs/screenshots/`。
- `dist/SHA256SUMS.txt`：便携 zip 的 SHA-256 校验值。

`build.py` 使用临时目录存放 PyInstaller 的 `work`/`spec` 中间文件，构建完成后自动清理，不在仓库根目录留下 `build/` 或 `.spec`。`dist/` 为构建产物，已被 `.gitignore` 忽略，通过 GitHub Releases 分发。

### 版本与发布流程

- 版本号唯一来源：`core/__init__.py` 中的 `__version__`（当前 `1.0.0`）；界面页脚、应用版本信息均读取该值。
- Git 标签：`v1.0.0`，与 `__version__` 一致。
- GitHub Release 标题：`Bluetooth Audio Codec Monitor v1.0.0`，附件为 `BluetoothAudioCodecMonitor-portable-win-x64.zip` 与 `SHA256SUMS.txt`。
- 发布步骤：
  1. 更新 `core/__init__.py` 的 `__version__` 与 README 中的版本说明；
  2. 运行全部测试与代码检查；
  3. 运行 `python build.py`，记录 zip 大小与 SHA-256；
  4. 提交源代码，创建与版本号一致的标签并推送；
  5. 创建 GitHub Release，上传 zip 与 `SHA256SUMS.txt`；
  6. 下载 Release 附件并核对 SHA-256，确认仓库、标签与附件一致。
- 认证信息不写入仓库、脚本或 Git 配置；发布时仅通过临时环境凭据使用。

### 目录结构

```text
app.py                  程序入口：命令行参数、语言初始化、全局异常日志
build.py                打包脚本：PyInstaller、文档复制、便携 zip、SHA-256
core/
  __init__.py           版本号 __version__
  i18n.py               中英文文本表、延迟翻译 token、语言检测与设置持久化
  codecs.py             A2DP 标准/厂商编解码器映射与未知 ID 处理
  codec_events.py       ETW 事件解析与“何时确认当前编解码器”的判定
  devices.py            注册表音频端点/蓝牙名称扫描、默认输出设备
  native_etw.py         原生 ETW/TDH 采集（ctypes）
  etw_monitor.py        后台 ETW 监听线程（QThread）
  alta2dp.py            AltA2DP 驱动注册表状态读取、Codec 与 LDAC 参数校准
  model.py              状态模型：设备、编解码器、事件历史、各显示模式
  tone.py               测试音生成与播放
  demo.py               演示模式数据
ui/
  main_window.py        主窗口、定时刷新、语言切换、测试音交互
  widgets.py            自定义卡片、徽章、编解码器主视觉、时间线等控件
  theme.py              QSS 样式表
  icons.py              矢量风格图标绘制
scripts/
  make_icon.py          生成 assets/app.ico
tests/                  核心逻辑、ETW 线程管线与界面测试
docs/screenshots/       中英文界面截图
assets/app.ico          应用图标
```

### 隐私

- 所有检测都在本机完成，不联网、不上传。
- 不录音、不保存播放内容。
- 不修改系统设置，不安装驱动或服务。
- 仅读取注册表中的音频端点信息、AltA2DP 驱动的只读状态、系统默认输出设备以及本机 ETW 事件。

### 验证范围与已知限制

- **实机验证**：开发期间在 Windows 10/11 x64 与 ROSE Ceramics X 蓝牙耳机上验证。以管理员运行原生 ETW 采集时，45~75 秒内稳定收到 19~22 条 BthA2DP 事件，成功解出 `A2dpStreaming` 的字段（`A2dpStandardCodecId=2`、`VendorId=0`、`VendorCodecId=0`、`A2dpIsSink=false`，即 AAC），并验证了“流摘要”与“配置 + 流启动”两种确认路径。
- **AltA2DP 实测**：安装 Luculent Systems Alternative A2DP Driver 1.9.1.1 并接管 A2DP 后，45 秒播放期间 BthA2DP ETW 原始事件为 0 条；驱动 `Current` 注册表持续给出 `Codec=4 / Opened=1 / Bitrate=330000 / LdacSamplingFrequency=4 / LdacSampleFormat=2`，程序据此读取 LDAC（`0xFF/0x012D/0x00AA`）与“立体声 · 96 kHz · 24 位”。SBC=1 / AAC=2 / LDAC=4 已通过配置界面逐项切换校准。
- **自动化测试**：共 64 项，覆盖结构体布局、GUID/FILETIME 转换、ETW 事件解析、线程管线、AltA2DP 枚举与参数格式化、界面状态与语言切换、历史事件重译、英文界面无中文残留，以及不渲染永不可得指标项的回归。
- **已知限制**：
  - 使用 Windows 自带驱动时，采样率、声道数、比特率未通过 ETW 暴露给应用，界面不显示这三项。
  - AltA2DP 的 aptX / aptX HD / aptX LL 枚举值（8/16/32）因测试耳机不支持而未能实测，按位标志顺序推断；LDAC 的其他参数枚举值未校准时不会显示。
  - 除已实测的 AAC 外，其他编解码器的 ID 映射由单元测试覆盖，未逐一在真实硬件上验证。
  - 不同 Windows 版本或蓝牙驱动暴露的事件字段可能不同；解析不到时会如实显示“无法解析”或等待，不会猜测。

---

<a id="english"></a>

## English

### Overview

**Bluetooth Audio Codec Monitor** is a portable Windows desktop utility that shows which Bluetooth Classic A2DP codec a connected audio device is actually using. It installs no drivers, changes no system settings, makes no network connections, and never invents values that Windows does not expose.

The single-page light UI has a device and current-codec area on the left, and a "Recent events" timeline plus "Technical details" card on the right. Device and default-output state is refreshed every 1.5 seconds, and the **Refresh** button triggers an immediate rescan. The language button in the header switches between **中文** and **EN**; the choice is persisted.

### Screenshots

Live idle state (no A2DP device connected on this machine, started with standard user rights):

![Live idle state](docs/screenshots/real_idle_en.png)

Demo states (the UI clearly labels these as sample data, not real readings):

| Captured LDAC | Captured SBC | Waiting for audio stream | Non-A2DP connection |
| --- | --- | --- | --- |
| ![LDAC demo](docs/screenshots/demo_ldac_en.png) | ![SBC demo](docs/screenshots/demo_sbc_en.png) | ![Waiting demo](docs/screenshots/demo_waiting_en.png) | ![Non-A2DP demo](docs/screenshots/demo_non_a2dp_en.png) |

### Features

- **Live codec detection** from Windows ETW events for `Microsoft-Windows-BthA2DP`, or from the read-only AltA2DP driver state when that driver owns the A2DP link.
- **Complete device status**: device name, Bluetooth address, connection state, connection kind (Bluetooth Classic A2DP / HFP / LE Audio / other), whether it is the default output, and paired-but-disconnected devices.
- **Automatic updates** when devices connect, disconnect, switch, or change codec; 1.5-second rescan plus manual refresh.
- **Recent events timeline** for monitor start, connections/disconnections, codec detection and switches, and test-tone results.
- **Technical details**: transport, codec parameters (AltA2DP only), standard codec ID, vendor ID, vendor codec ID, capture source, last capture time, ETW status, A2DP event count, and default output device.
- **AltA2DP support**: detects when Alternative A2DP Driver takes over and reads its state without administrator rights.
- **Bilingual UI**: every label, history entry, and notice is available in Simplified Chinese and English, retranslated immediately on toggle. The first launch follows the Windows display language; the in-app toggle persists; `--lang` overrides it for one run.
- **Test tone**: plays an ~0.8-second soft tone through the default output so Windows summarizes the A2DP codec when the stream ends.
- **Demo mode**: eight built-in preview states that work without any Bluetooth hardware.
- **Privacy by design**: everything runs locally; no network, no recording, no saved audio, no system changes.

### Installation and Usage

#### Portable build (recommended)

1. Download `BluetoothAudioCodecMonitor-portable-win-x64.zip` from [Releases](https://github.com/dwklz/BluetoothAudioCodecMonitor/releases/latest) and extract it anywhere.
2. Run `BluetoothAudioCodecMonitor.exe` (no installer required).
3. Connect a Bluetooth headset or speaker and start playing audio.

Permissions:

- **AltA2DP driver owns A2DP**: standard user rights are enough; the app reads the driver state and needs no elevation.
- **Microsoft A2DP driver, standard user**: a yellow banner appears at the top. Click **Enable live monitoring** and confirm the UAC prompt to relaunch elevated, or right-click the exe and choose "Run as administrator".
- **Microsoft A2DP driver, already elevated**: the ETW monitor starts automatically and identifies the codec.

> **Why is elevation sometimes needed?**
> With Microsoft's built-in Bluetooth audio driver, the active codec is only available from the Bluetooth driver's real-time ETW events, and starting a real-time ETW session requires administrator rights on Windows. With AltA2DP, the codec state comes from the driver's read-only registry values, which a standard user can read. If monitoring is unavailable, the app never guesses a codec; it reports monitoring as off/unavailable and still shows all information it can read.

#### Run from source

Requires Windows 10/11 x64 and Python 3.11+ (developed with Python 3.13).

```powershell
python -m pip install -r requirements.txt
python app.py
```

### Command Line

```text
python app.py [--lang {zh,en}] [--demo [SCENARIO]] [--screenshot PATH]
```

| Option | Description |
| --- | --- |
| `--lang {zh,en}` | Use the given UI language for this run only; does not change the saved setting. |
| `--demo [SCENARIO]` | Start with sample data; defaults to `ldac` when no scenario is given. Scenarios: `ldac`, `sbc`, `aac`, `waiting`, `starting`, `non_a2dp`, `no_device`, `error`. |
| `--screenshot PATH` | Wait for the first render, save the window as a PNG, and exit. Useful for documentation and offline checks; combine with `--demo` and `--lang`. |

The portable exe accepts the same options, for example:

```powershell
BluetoothAudioCodecMonitor.exe --demo ldac --lang en
BluetoothAudioCodecMonitor.exe --demo waiting --lang zh --screenshot docs\screenshots\demo_waiting.png
```

### Data Sources and Display Rules

| Item | Source | Notes |
| --- | --- | --- |
| Device name | Registry endpoint properties under `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render` and `HKLM\SYSTEM\CurrentControlSet\Enum\BTHENUM\...\FriendlyName` | Strips system wrappers such as "Hands-Free" and "Headphones (...)". |
| Connection state | Audio endpoint `DeviceState == 1` (active) | Rescanned every 1.5 s; connect/disconnect events go to the timeline. |
| Connection kind | Endpoint PnP path classification: Bluetooth Classic A2DP (`{0000110B-…}`), Hands-Free HFP (`BTHHFENUM`), LE Audio, other Bluetooth | Only Bluetooth Classic A2DP is in codec scope. |
| Current codec (Windows driver) | Windows ETW provider `Microsoft-Windows-BthA2DP` (GUID `8776ad1e-5022-4451-a566-f47e708b9075`) | Captured with native ETW/TDH APIs. Only two kinds of evidence are accepted: (1) a sink-direction `A2dpStreaming` summary event; (2) a successful `AvdtpSetConfigInfo` followed by an `A2dpStreamingStart` for the same device within 12 seconds. A successful configuration without a confirmed stream shows "waiting" rather than a codec; capability lists and failed configurations are not treated as active use. |
| Current codec (AltA2DP driver) | `Codec` / `Opened` under `HKLM\SYSTEM\CurrentControlSet\Services\AltA2DP\Parameters\Devices\Current\<0000+lowercase address>` | Shown only when AltA2DP owns the link, `Opened == 1`, and `Codec` is in the calibrated table. Readable without elevation. |
| Codec parameters | `LdacChannelMode` / `LdacSamplingFrequency` / `LdacSampleFormat` / `Bitrate` in the same AltA2DP key | Only calibrated values are shown; unknown enum values and `Bitrate=0` are omitted. |
| Standard / vendor codec IDs | Raw ETW fields or the AltA2DP `Codec` mapping | Shown verbatim. Rows that do not apply (for example Vendor ID for a standard codec) are hidden. |
| Transport | A2DP endpoint classification | Shows "A2DP · Bluetooth Classic · Stereo output", "A2DP · waiting for codec event", or "Non-A2DP · …". |
| Sample rate / channels / bitrate | **Not shown as fixed rows** (except AltA2DP) | Windows does not expose these A2DP negotiation results to applications, so there are no placeholder tiles and no permanent "unavailable" rows. When AltA2DP provides calibrated values, they appear in the "Codec parameters" row only. |
| Default output | Current default playback device via `pycaw` | Used to tell whether the A2DP device is the default output and where the test tone will play. |
| ETW status / A2DP event count | Monitor thread state | Separates relevant A2DP events from unparsed events. |

> The app deliberately does not subscribe to `Microsoft-Windows-BTH-AudioClassDriver-Events` (`ddb6da39-…`). In testing it produced about 1,500 codec-unrelated binary events per second during playback (roughly 60,000 in 45 seconds), contained no A2DP codec fields, and crowded the buffer causing dropped events. Codec fields come from BthA2DP only.

On Windows builds where the driver telemetry manifest is not registered system-wide, the monitor calls TDH `TdhLoadManifestFromBinary` read-only to load the inbox `btha2dp.sys` / `bthport.sys` manifests into this process before listening. It does not write the registry or change system settings.

#### When Windows reports the codec

On the tested systems, Windows reports the stream's codec through the `A2dpStreaming` summary event only when the audio stream **ends** (pause, stop, or switch). `A2dpStreamingStart` at playback start does not carry codec fields. As a result, while music is playing continuously and has never been paused, the UI may remain on "waiting for audio stream". Pausing once or clicking **Play test tone** triggers the summary. This is how the system events behave; the app does not guess.

### Alternative A2DP Driver (AltA2DP) Support

When the A2DP node is owned by the `AltA2DP` service (`AltA2DP.sys`), Microsoft's `BthA2dp.sys` is no longer active and the BthA2DP ETW provider emits no events. The app detects this condition by checking whether `HKLM\SYSTEM\CurrentControlSet\Enum\BTHENUM\{0000110B-…}\<instance>\Service` is `alta2dp`, and then reads the driver's read-only registry state:

- Path: `HKLM\SYSTEM\CurrentControlSet\Services\AltA2DP\Parameters\Devices\Current\0000<lowercase Bluetooth address>` (for example `010203041D59` → `0000010203041d59`).
- Only `Opened == 1` (A2DP stream open) counts as active codec use. `Opened == 0` shows as waiting and does not reuse the previous codec choice.
- `Codec` flag values were calibrated by selecting each codec in the AltA2DP configuration UI and reading the registry:

| `Codec` | Codec | A2DP identity | Calibration |
| --- | --- | --- | --- |
| `1` | SBC | Standard `0x00` | Verified on this machine |
| `2` | AAC | Standard `0x02` | Verified on this machine |
| `4` | LDAC | Vendor `0x012D` / Codec `0x00AA` | Verified on this machine |
| `8` | aptX | Vendor `0x004F` / Codec `0x0001` | Inferred from UI bit order; not tested with aptX hardware |
| `16` | aptX HD | Vendor `0x00D7` / Codec `0x0024` | Inferred, not tested |
| `32` | aptX LL | Vendor `0x000A` / Codec `0x0002` | Inferred, not tested |

Calibrated LDAC parameters only: `LdacChannelMode=1` → Stereo; `LdacSamplingFrequency=4` → 96 kHz, `16` → 48 kHz; `LdacSampleFormat=2` → 24-bit; `Bitrate` is converted from bit/s to kbps (for example `330000` → `330 kbps`, decimal round-half-up; `0` is omitted). Unknown enum values are never displayed.

In this mode the badge reads "AltA2DP driver monitoring", ETW status reads "not using ETW (AltA2DP driver)", and the test-tone button is not part of codec confirmation because the driver state refreshes automatically.

### Supported Codec Mappings

Standard codec IDs:

| ID | Name |
| --- | --- |
| `0x00` | SBC (Subband Codec) |
| `0x01` | MP3 |
| `0x02` | AAC (MPEG-2/4 AAC) |
| `0x03` | USAC (MPEG-D USAC) |
| `0x04` | ATRAC |

Vendor codecs (standard ID `0xFF`, matched by `(Vendor ID, Vendor Codec ID)`):

| Vendor ID | Vendor Codec ID | Name |
| --- | --- | --- |
| `0x004F` | `0x0001` | aptX |
| `0x00D7` | `0x0024` | aptX HD |
| `0x000A` / `0x00D7` | `0x0002` | aptX LL |
| `0x000A` | `0x0001` | FastStream |
| `0x000A` | `0x0104` / `0x0105` / `0x0106` | TWS v3 AAC / MP3 / aptX |
| `0x012D` | `0x00AA` | LDAC |
| `0x0075` | `0x0102` / `0x0103` | Samsung HD / Samsung SSC |
| `0x053A` | `0x484C` | LHDC |

Any unlisted ID is shown as "Unknown codec", with its raw hexadecimal IDs preserved under Technical details. Nothing is guessed.

### Test Tone

Click **Play test tone** to play an ~0.8-second, 48 kHz soft tone (440 Hz + 660 Hz, amplitude 0.10) through the system default output. This triggers an A2DP stream so Windows reports `A2dpStreaming` when it ends.

- The button is enabled only when live monitoring is active, an A2DP device is connected, and that device is the default output. Otherwise it is disabled with an explanatory hint.
- If no parseable A2DP event for that device is captured within 5 seconds, a reminder is added to Recent events.
- The temporary file is written to `%LOCALAPPDATA%\BluetoothAudioCodecMonitor\negotiation_tone.wav`; nothing is recorded.

### Demo Mode

Preview every UI state without Bluetooth hardware. Demo data is clearly labeled and never touches the network or real devices.

```powershell
python app.py --demo ldac
python app.py --demo waiting --lang en
```

Scenarios: `ldac` (default), `sbc`, `aac`, `waiting`, `starting`, `non_a2dp`, `no_device`, `error`.

### "Unavailable" and "Unknown Codec" Rules

- **No permanently unobtainable rows**: with Microsoft's driver, sample rate, channels, and bitrate are not exposed by Windows and are not shown. They appear only as a "Codec parameters" summary when calibrated AltA2DP values exist.
- **Unavailable** is used only for states where monitoring is not running or the item does not apply (no device, non-A2DP link, live monitoring off).
- **Unknown codec** means fields were captured but the ID is not in the catalog; raw IDs are kept.
- Detail rows without a value in the current state (for example Vendor ID for a standard codec, or capture source/time before the first capture) are hidden instead of showing "—".
- There is no logic that derives bitrate or sample rate from a codec name, and tests enforce this.

### Configuration and Local Files

The user data directory defaults to `%LOCALAPPDATA%\BluetoothAudioCodecMonitor\` and can be overridden with the `BTAC_CONFIG_DIR` environment variable (useful for tests or portable setups).

| File | Purpose |
| --- | --- |
| `settings.json` | Stores the UI language as `{"language": "zh"}` or `{"language": "en"}`, written when toggling the language button. |
| `error.log` | Appends uncaught exception tracebacks for troubleshooting startup crashes. |
| `negotiation_tone.wav` | Temporary ~0.8-second test tone generated when playing it. |

Language precedence: `--lang` > saved `settings.json` > Windows display language (`zh` for Chinese, otherwise `en`).

### Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Banner says live monitoring is off | Running without administrator rights and without AltA2DP. Click **Enable live monitoring** and confirm UAC, or run as administrator. |
| Using Alternative A2DP Driver, but no codec appears | Make sure the headset is connected through AltA2DP and audio is playing (`Opened=1`). The app switches to AltA2DP driver monitoring automatically and needs no elevation; when playback stops it shows waiting. Uncalibrated `Codec` values are reported as waiting, never guessed. |
| Device is connected and music plays, but codec stays on "waiting for audio stream" | Expected: Windows reports the codec-bearing `A2dpStreaming` summary at stream end, not at start. Pause once or click **Play test tone**; then check that the headset is the default output. "Received N relevant events, not confirmed yet" means events arrive but no codec summary/configuration is present yet; "unparsed" means the driver does not expose codec fields over ETW. |
| Bluetooth headset connected, but UI says "Not supported / Non-A2DP" | The link is Hands-Free (HFP) or LE Audio, not Classic A2DP. Select the device as a "Stereo" output in Windows sound settings and retry. |
| Default output is not Bluetooth A2DP | Audio is going to speakers, HDMI, or another device. Switch the default output to the Bluetooth headset and play again. |
| UI updates a second or two after connecting/switching | Normal: devices are rescanned every 1.5 seconds and a configuration must wait for stream-start confirmation (up to 12 seconds). Press **Refresh** for an immediate rescan. |
| Chinese text remains in the English UI | Raw device names and technical values stay in their original form. If a UI label shows Chinese, open an issue with a screenshot. |
| Crash at startup | Check `%LOCALAPPDATA%\BluetoothAudioCodecMonitor\error.log`. |

### Building and Testing from Source

```powershell
python -m pip install -r requirements-dev.txt

# Unit, ETW pipeline, and UI tests (64 tests)
python -m unittest discover -s tests -v

# Lint
python -m ruff check app.py core ui tests build.py scripts --select E9,F63,F7,F82,F401,F841

# Regenerate the icon (optional; writes assets/app.ico)
python scripts/make_icon.py

# Build the exe, portable zip, and SHA-256 checksum file
python build.py
```

Build outputs:

- `dist/BluetoothAudioCodecMonitor/BluetoothAudioCodecMonitor.exe` — portable directory build (PyInstaller `--windowed`, bundled PySide6 and dependencies).
- `dist/BluetoothAudioCodecMonitor-portable-win-x64.zip` — zipped directory build including `README.md`, `LICENSE`, and `docs/screenshots/`.
- `dist/SHA256SUMS.txt` — SHA-256 of the portable zip.

`build.py` keeps PyInstaller's `work` and `spec` files in a temporary directory and removes them after the build, so no `build/` directory or `.spec` file is left in the repository root. `dist/` is ignored by Git and distributed through GitHub Releases.

### Versioning and Release Process

- Single source of truth for the version: `__version__` in `core/__init__.py` (currently `1.0.0`). The footer and application version read it.
- Git tag: `v1.0.0`, matching `__version__`.
- GitHub Release title: `Bluetooth Audio Codec Monitor v1.0.0`, with assets `BluetoothAudioCodecMonitor-portable-win-x64.zip` and `SHA256SUMS.txt`.
- Release steps:
  1. Update `__version__` in `core/__init__.py` and the version notes in the README.
  2. Run all tests and lint.
  3. Run `python build.py` and record the zip size and SHA-256.
  4. Commit the source, create the matching tag, and push both.
  5. Create the GitHub Release and upload the zip and `SHA256SUMS.txt`.
  6. Download the release assets and verify their SHA-256; confirm repo, tag, and assets match.
- Credentials are never written to the repository, scripts, or Git configuration; publishing uses temporary environment credentials only.

### Repository Layout

```text
app.py                  Entry point: CLI flags, language init, global exception log
build.py                Packaging: PyInstaller, docs copy, portable zip, SHA-256
core/
  __init__.py           Version __version__
  i18n.py               Bilingual text table, deferred tokens, language detection/settings
  codecs.py             A2DP standard/vendor codec catalog and unknown-ID handling
  codec_events.py       ETW event parsing and codec-confirmation rules
  devices.py            Registry audio endpoint/Bluetooth name scan, default output
  native_etw.py         Native ETW/TDH capture (ctypes)
  etw_monitor.py        Background ETW monitor thread (QThread)
  alta2dp.py            AltA2DP registry reader, codec and LDAC calibration tables
  model.py              State model: device, codec, history, display modes
  tone.py               Test-tone generation and playback
  demo.py               Demo-mode sample data
ui/
  main_window.py        Main window, timers, language toggle, test-tone interaction
  widgets.py            Cards, badges, codec showcase, timeline and other widgets
  theme.py              QSS style sheet
  icons.py              Vector-style icon drawing
scripts/
  make_icon.py          Generates assets/app.ico
tests/                  Core logic, ETW pipeline, and UI tests
docs/screenshots/       Chinese and English UI screenshots
assets/app.ico          Application icon
```

### Privacy

- All detection runs locally; nothing is sent over the network.
- No audio is recorded or saved.
- No system settings are modified; no drivers or services are installed.
- Only the registry audio endpoint data, read-only AltA2DP driver state, default output device, and local ETW events are read.

### Validation Scope and Known Limitations

- **Real-device validation**: during development on Windows 10/11 x64 with ROSE Ceramics X Bluetooth headphones, the native ETW capture with administrator rights reliably received 19–22 BthA2DP events in 45–75 seconds and decoded `A2dpStreaming` fields (`A2dpStandardCodecId=2`, `VendorId=0`, `VendorCodecId=0`, `A2dpIsSink=false`, i.e. AAC). Both the summary path and the configuration-plus-stream-start path were exercised.
- **AltA2DP validation**: with Luculent Systems Alternative A2DP Driver 1.9.1.1 owning A2DP, 45 seconds of playback produced 0 raw BthA2DP ETW events; the driver's `Current` key consistently reported `Codec=4 / Opened=1 / Bitrate=330000 / LdacSamplingFrequency=4 / LdacSampleFormat=2`, from which the app showed LDAC (`0xFF/0x012D/0x00AA`) and "Stereo · 96 kHz · 24-bit". SBC=1 / AAC=2 / LDAC=4 were calibrated by selecting each codec in the driver UI.
- **Automated tests**: 64 tests cover struct layouts, GUID/FILETIME conversion, ETW parsing, the worker pipeline, AltA2DP mappings and parameter formatting, UI states and language switching, history retranslation, absence of Chinese in the English UI, and the rule that unobtainable metrics are not rendered.
- **Known limitations**:
  - With Microsoft's driver, sample rate, channels, and bitrate are not exposed over ETW and are not shown.
  - AltA2DP aptX / aptX HD / aptX LL flags (8/16/32) could not be tested because the test headset lacks those codecs; they are inferred from bit-flag order. Uncalibrated LDAC enum values are omitted.
  - Apart from AAC verified on hardware, codec ID mappings are covered by unit tests but not individually verified on real devices.
  - Event fields may differ across Windows versions and Bluetooth drivers; if they cannot be parsed, the app honestly shows "unparsed" or waiting rather than guessing.

---

## License

MIT © 2026 dwklz. See [LICENSE](LICENSE).
