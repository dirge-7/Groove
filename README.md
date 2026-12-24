<p align="center">
  <img width="110" src="app/resource/images/logo/logo.png" alt="Groove Music">
</p>

# Groove Music

基于 Python 和 PyQt5 的桌面音乐播放器。本版本在 [zhiyiYo/Groove](https://github.com/zhiyiYo/Groove) 的基础上，增加了收藏、AI 歌单、音乐资料补全和迷你播放功能。只想听本地音乐时，完成[安装与启动](#安装与启动)和[导入音乐](#导入音乐)即可，无需配置模型或密钥。

| 想做什么 | 从哪里开始 | 联网需求 |
| --- | --- | --- |
| [收藏常听的歌](#我的收藏) | 我的音乐 → 歌曲 → 右键收藏 | 离线可用 |
| [按场景生成歌单](#ai-智能歌单助手) | AI 智能歌单助手 → 模型设置 | 需要可访问的本地或远程模型服务 |
| [补齐歌词、专辑封面和歌手头像](#联网补全音乐资料) | 设置 → 媒体信息 → 联网扫描 | 查询外部音乐服务 |
| [用小窗播放或只显示歌词](#迷你播放器与桌面歌词) | 右键系统托盘中的 Groove 图标 | 本地播放和已有歌词可离线使用 |

![Groove Music 主界面](docs/source/_static/images/Groove音乐.jpg)

## 运行环境

以下步骤以 Windows 64 位和 PowerShell 为例。原项目也提供 Linux 和 macOS 的平台依赖，本版本的四项新增功能在 Windows 上验证，其他平台的托盘、窗口和解码行为可能不同。

| 组件 | 已验证版本或用途 |
| --- | --- |
| Python | 3.8.20，建议使用独立的 Conda 环境。部分依赖锁定了较早版本，使用新版 Python 可能无法安装对应的二进制包 |
| PyQt5 / Qt | 5.15.2，负责界面、Qt Multimedia 播放和 Qt SQL 数据访问 |
| SQLite | 通过 Qt 的 SQLite 驱动在本地保存音乐库和收藏，无需启动数据库服务 |
| Requests / Pillow | 2.26.0 / 8.1.0，用于网络请求和图片处理 |
| Windows 集成 | pywin32 227、pyqtkeybind 0.0.9，由依赖清单按平台安装 |

完整版本见 [requirements.txt](requirements.txt)。音频能否播放还取决于系统解码器。Windows 可使用 [LAV Filters](https://github.com/Nevcairiel/LAVFilters/releases)，Linux 需要 GStreamer 及相应格式的解码插件。

## 安装与启动

先安装 Git 和 Miniconda 或 Anaconda，打开支持 Conda 的 PowerShell。首次运行时执行以下命令。

~~~powershell
git clone https://github.com/dirge-7/Groove.git
cd Groove
conda create -n Groove python=3.8 -y
conda activate Groove
python --version
python -m pip install -r requirements.txt
python app/Groove.py
~~~

如果使用 GitHub 的 **Download ZIP**，解压后进入包含 `requirements.txt` 的目录，从创建环境那一步开始。以后在项目根目录执行下面两行即可。

~~~powershell
conda activate Groove
python app/Groove.py
~~~

程序采用单实例运行。若启动后看不到窗口，先检查任务栏右侧的托盘和折叠图标。更新代码或修改环境变量后，请先从托盘选择 **退出**，再重新启动。

## 导入音乐

1. 打开 **设置 → 本地音乐库**，选择 **添加文件夹**，选中存放音乐的目录。仓库不提供个人曲库，请准备自己的音频文件。
2. 扫描完成后，在 **我的音乐** 中切换 **歌曲、歌手、专辑**。先试播一首 MP3 或 FLAC，确认声音和进度条正常。
3. 在歌曲列表中右键选择 **添加到**，可以把歌曲加入播放列表。建议先核对歌曲名、歌手和专辑标签，这些信息会影响歌手分组、联网匹配和 AI 推荐。

## 我的收藏

在 **我的音乐 → 歌曲** 中退出多选模式，右键单首歌曲并选择 **收藏**。打开侧栏的 **我的收藏**，即可按收藏顺序查看歌曲、播放全部或添加到其他歌单。重启后收藏仍会保留。

- **取消收藏** 可以通过歌曲右键菜单或收藏页的减号按钮完成。操作只移除收藏记录，原音频和其他歌单中的条目都会保留。
- **同一文件只收藏一次**。收藏按文件路径识别，同名歌曲放在不同路径时可以分别收藏。
- **移动文件后找不到收藏** 时，先检查原路径。程序会跳过失效文件并保留记录。恢复原路径，或将新目录导入音乐库后重新收藏。

![我的收藏页面展示三首演示歌曲和播放所有、添加到、移除按钮](docs/images/features/favorites.png)

## AI 智能歌单助手

助手根据自然语言要求，从已导入的本地歌曲中选曲。请先准备兼容 OpenAI Chat Completions 的模型服务，项目不附带模型或密钥。

### 连接模型

进入 **AI 智能歌单助手 → 模型设置**，填写以下内容。

| 设置项 | 填写方法 |
| --- | --- |
| API 基础地址 | 如果本机服务的完整接口是 `http://127.0.0.1:8000/v1/chat/completions`，这里填 `http://127.0.0.1:8000/v1`。程序会自动追加 `/chat/completions` |
| 模型 | 填写服务端实际提供的模型 ID，保留原有大小写 |
| 本次会话的 API 密钥 | 远程服务须使用 HTTPS 并提供密钥。本机回环地址可使用 HTTP，服务允许匿名访问时可留空 |
| 高级设置 | 默认读取超时 45 秒，候选歌曲上限 80 首。模型响应较慢时可增加超时，曲库较大时可调整候选数量 |

点击 **测试连接**，通过后点击 **保存**。连接测试只发送简短消息。示例地址仅在本机已有服务监听相应端口时可用。

**隐私提示**　生成歌单时，所选服务会收到你的描述和候选歌曲的临时编号、歌名、歌手、专辑、流派、时长、年份等信息，不包含音频文件和本地路径。请使用可信服务。会话密钥优先于环境变量 `GROOVE_LLM_API_KEY`，不会写入应用配置。请勿将真实密钥写入源码、截图或提交记录。

### 生成、试听和保存

1. 在描述框输入你的场景、首数和时长要求。例如“上班路上听 8 首歌，总时长不超过 30 分钟，先舒缓后轻快”。
2. 点击 **生成歌单**，在预览中查看顺序、时长和推荐理由。候选上限控制模型能参考多少首歌，想听的首数写在描述里。
3. 移除不喜欢的歌曲，或调整描述后重新生成。点击 **立即播放** 试听，满意后选 **保存为歌单**，以后可以从播放列表直接打开。
4. 若结果少于指定首数，试着放宽时长限制或增加候选歌曲。重复、无效或已丢失的条目会被过滤。要求“不超过”某个时长时，时长未知的歌曲也会被排除。

下图是播放器联网调用 DeepSeek 后生成的「傍晚散步·由静到轻快」歌单。模型从本地曲库中选出 《好久不见》《小幸运》《晴天》《倔强》4 首歌，共 17 分 23 秒，符合 20 分钟以内的要求。

![DeepSeek 生成的傍晚散步歌单、逐首推荐理由和保存入口](docs/images/features/ai-playlist.png)

## 联网补全音乐资料

在 **设置 → 媒体信息** 中，根据歌曲是否已经导入选择操作。

| 使用场景 | 操作 |
| --- | --- |
| 已有曲库缺少资料 | 在 **补全音乐库缺失资源** 旁点击 **联网扫描**。可查看进度、中止任务，或在网络恢复后重新扫描 |
| 希望以后导入时自动补全 | 开启 **自动补全歌词、专辑封面和歌手头像**。此项默认关闭，已有曲库可另行手动扫描 |

扫描会优先使用已有的有效资源，缺失时才尝试联网匹配。补全结果写入本地缓存，不改写音频标签。设置中原有的自动更新封面和元数据选项独立运行。

| 资源 | 如何检查结果 | 缺失时先检查什么 |
| --- | --- | --- |
| 歌词 | 播放歌曲，查看播放页或桌面歌词 | 可在音频旁放置同名 UTF-8 歌词文件，如 `晴天.mp3` 和 `晴天.lrc` |
| 专辑封面 | 打开 **我的音乐 → 专辑** | 检查内嵌封面、同名图片或专辑目录中的 `cover.jpg`、`folder.jpg` |
| 歌手头像 | 打开 **我的音乐 → 歌手** 查看圆形头像 | 检查歌手名是否完整一致。合唱署名、别名或缺少标签都可能影响匹配 |

进度按资源任务统计。每首歌分别检查歌词和封面，头像按歌手去重。例如 6 首歌涉及 4 位不同歌手时，共有 16 项检查。查询会向第三方音乐服务发送匹配所需的歌曲或歌手信息。找不到可靠匹配时会保留空缺，可核对标签后重试。

下图是开启自动补全后导入 4 首歌曲的联网扫描结果。12 项任务中，成功补全了 4 张歌手头像、3 份歌词和 1 张专辑封面。其余 4 项因接口异常或未找到可靠匹配而失败。将鼠标悬停在扫描摘要上可查看原因。

![媒体信息设置中的自动补全开关、扫描统计和重新扫描按钮](docs/images/features/resource-scan.png)

## 迷你播放器与桌面歌词

播放一首歌后，右键单击系统托盘中的 Groove 图标。切换窗口时会保留当前播放进度和播放或暂停状态。

| 想要的效果 | 操作 |
| --- | --- |
| 缩小播放窗口 | 选择 **迷你播放器**。拖动顶部移动窗口，拖动边缘调整大小。下次打开时会恢复位置和尺寸 |
| 在小窗控制播放 | 使用中间的上一首、播放或暂停、下一首按钮。点击右下角按钮返回主窗口 |
| 边工作边看歌词 | 点击小窗左上角的 **词**，或在托盘菜单勾选 **桌面歌词** |
| 只保留歌词 | 开启桌面歌词后，点击小窗的 **仅歌词** 或托盘的 **仅显示桌面歌词** |
| 隐藏播放器和歌词 | 关闭桌面歌词，再选择 **后台播放（隐藏窗口）**。没有可用托盘时会保留最小化的任务栏入口 |
| 恢复或退出 | 单击托盘图标或选择 **显示主窗口**。要停止播放并结束进程，选择 **退出** |

| 迷你播放器开启桌面歌词后 | 从系统托盘切换模式 |
| :---: | :---: |
| ![迷你播放器左上角的词和仅歌词按钮](docs/images/features/mini-player.png) | ![托盘菜单中的显示主窗口、迷你播放器和后台播放选项](docs/images/features/tray.png) |

将鼠标移到桌面歌词上，可以看到播放控制、字号和锁定按钮。下图展示了随播放进度变化的歌词高亮。

![桌面歌词控制栏与当前行的逐字高亮效果](docs/images/features/desktop-lyrics.png)

## 常见问题

- **安装依赖时报找不到匹配版本**。执行 `python --version` 和 `python -m pip --version`，确认两者都指向刚创建的 Python 3.8 环境。
- **能看到歌曲但无法播放**。检查文件是否仍在原路径，换一首已知可用的 MP3 试听。如果只有特定格式失败，请检查系统解码器并重启播放器。
- **连接测试成功但生成失败**。确认本地曲库有可用歌曲。如果服务不支持 JSON 模式，在高级设置中取消 **请求 JSON 格式输出** 后重试。模型仍需在回复正文中返回可解析的 JSON 歌单。
- **模型返回 401、429 或超时**。分别检查密钥和访问权限、服务配额或请求频率、网络连接和读取超时。不要把带密钥的请求日志公开发布。
- **扫描后仍显示默认头像**。先确认同一歌手的标签拼写一致，再检查网络及扫描失败信息。专辑封面和歌手头像分别匹配，补齐其中一项不代表另一项也有可用图片。

## 运行新增功能测试

在项目根目录打开一个单独的 PowerShell 会话，激活已安装依赖的环境。以下命令使用 Qt 离屏模式，测试结束后关闭该会话，正常启动播放器时使用普通终端。

~~~powershell
conda activate Groove
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'app'
$env:PYTHONUTF8 = '1'
foreach ($file in 'test_favorites.py', 'test_ai_playlist.py', 'test_ai_credentials.py', 'test_resource_completion.py', 'test_window_modes.py') {
    python -m unittest discover -s tests -p $file
    if ($LASTEXITCODE) { throw $file }
}
~~~

五组测试分别覆盖收藏（5 项）、AI 歌单（7 项）、API 密钥管理（6 项）、资源补全（12 项）和窗口模式（9 项），共 39 项。收藏测试会模拟只读数据库，可能打印写入失败日志。以每组最后的 `OK` 或失败摘要为准。实际音频输出、在线服务可用性和托盘显示效果仍需在桌面环境中检查。

## 原项目资料

[原版中文说明](docs/README_zh.md) · [在线帮助](https://groove-music.readthedocs.io) · [GPLv3 许可证](LICENSE)

<details>
<summary>Original English guide and feature demos</summary>

## Features

* Play local music

  ![local music](docs/source/_static/images/本地音乐.gif)

* Create and manage custom playlist

  ![custom playlist](docs/source/_static/images/播放列表.gif)

* View and edit song meta data

  ![song meta data](docs/source/_static/images/歌曲信息.gif)

* Watch and download MV

  ![MV](docs/source/_static/images/播放和下载MV.jpg)



## Quick start
1. Create virtual environment:

    ```shell
    conda create -n Groove python=3.8
    conda activate Groove
    pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    ```

2. Download decoder:
   * For the Win32, you should install [LAV Filters](https://github.com/Nevcairiel/LAVFilters/releases/download/0.74/LAVFilters-0.74-Installer.exe).
   * For the Linux, you should install GStreamer.

3. Open Groove music:

    ```shell
    cd app
    conda activate Groove
    python Groove.py
    ```


## Document
Want to know more about Groove Music? Please read the [help document](https://groove-music.readthedocs.io) 👈

## See also

- [zhiyiYo/PyQt-Frameless-Window](https://github.com/zhiyiYo/PyQt-Frameless-Window)：A cross-platform frameless window based on pyqt5, support Win32, Linux and macOS.
- [zhiyiYo/PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)：A fluent design widgets library based on PyQt5
- [jsmolka/egg-player](https://github.com/jsmolka/egg-player)：A Groove Music like music player. The code of this repo is very elegant.

</details>

## License
Groove is licensed under GPLv3 for non-commercial usage.

Copyright © 2020 by zhiyiYo.

> *Attention*
>
> This software is only for learning and communication, the songs' and playlists' copyright belongs to each music platform.
