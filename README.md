![光选 GuangXuan · 越选，越懂你。Windows 本地 AI 选片工作台](docs/images/guangxuan.webp)

<p align="center">
  <strong>光选帮你从旅行照、连拍和 RAW 中挑出值得细看的那几张。</strong><br>
  照片在电脑上分析，推荐随你的选择调整。排除不删原片，精选不自动复制。
</p>

<p align="center">
  <a href="https://github.com/1TRhez/GuangXuan/releases/latest/download/GuangXuan-2.3.0-win64.zip"><img src="docs/images/download.webp" width="268" alt="下载 Windows x64 完整版"></a><br>
  <sub>2.3.0　·　Windows 10 / 11　·　约 197 MiB　·　内含模型，无需安装 Python　·　<a href="LICENSE">GPL v3</a></sub>
</p>

<p align="center">
  <a href="https://www.bilibili.com/video/BV1Ps2tzXEC2/"><strong>▶ B 站演示</strong></a>　·　<a href="#快速上手">快速上手</a>　·　<a href="使用说明.txt">使用手册</a>　·　<a href="CHANGELOG.md">更新日志</a>　·　<a href="https://github.com/1TRhez/GuangXuan/releases/download/v2.3.0/GuangXuan-2.3.0-win64.zip.sha256">SHA-256</a>　·　<a href="https://github.com/1TRhez/GuangXuan/issues">反馈问题</a>
</p>

[![光选怎么知道你喜欢哪张？点击前往 B 站观看 58 秒产品演示](docs/images/bilibili.webp)](https://www.bilibili.com/video/BV1Ps2tzXEC2/)

![光选工作台：左侧按相册和推荐类型筛选，中央查看连拍、评分与推荐依据，右上角确认备份精选](docs/images/workspace.webp)

## 2.3.0 · 瞬间复核与在线更新

本版包含 R2–R4 的人像、主体与瞬间复核，以及 GitHub 一键更新。上方截图和视频为早期版本，实际界面以新版为准。退出旧版并备份图库数据，新目录解压，打开原图库并扫描一次。详见 [使用说明](使用说明.txt)及[更新日志](CHANGELOG.md)。

- **自动检查更新**：启动器后台检查官方 GitHub 最新正式 Release，不上传照片或图库。可关闭自动检查，也可手动检查。发现新版后由你确认下载，校验 SHA-256，再安全关闭图库并启动并排安装的新版。旧程序目录保留，不覆盖照片、备份或图库设置；需要访问 GitHub，离线时选片照常可用。校验值用于发现传输损坏，不等于代码签名。

- **瞬间与风险**：连拍按主脸、次脸眼睛和局部细节等排序；瞬间分只在组内比较。前两名相差不超过 2 分时可筛出接近首选的照片。拖影提示不直接扣分，近全黑、近全白、近乎纯色和严重模糊只作为复核线索和组内减分项，不改动用户决定。
- **原片复查**：仅按需解码主文件，基于扫描框重新测量，保存一张小尺寸局部 JPEG 取样。只在同组全员均有可比的原尺寸指标时才用于排序，每张调整最多 ±4 分。单张复查不会覆盖预览评分，RAW 内嵌预览降级不参与原片比较。

## 快速上手

1. **解压启动。** 下载 [Windows 完整版 ZIP](https://github.com/1TRhez/GuangXuan/releases/download/v2.3.0/GuangXuan-2.3.0-win64.zip)，不要选 `Source code`。程序未签名，请先核对校验值。完整解压到 `D:\Apps` 等短路径，双击 `光选.exe`。
2. **选一个相册。** 第一次建议用几十张照片的副本。选择「原片图库」，点击「打开图库并扫描」。备份目录和风格参考都可以先留空。
3. **挑几张喜欢的。** 打开「技术精选」看清晰度，遇到相似的两张就按 <kbd>C</kbd> 并排比较。逐张标记后，点击「新推荐已就绪」，到「审美精选」看排序变化。

| 浏览 | 放大 / 返回 | 双图对比 | 精选 | 排除 | 清除标记 | 帮助 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| <kbd>←</kbd> <kbd>→</kbd> | <kbd>空格</kbd> | <kbd>C</kbd> | <kbd>P</kbd> | <kbd>X</kbd> | <kbd>U</kbd> | <kbd>?</kbd> |

## 夕阳飞鸟，还是月下孤帆？

![左图是暖色夕阳下的飞鸟，右图是冷色月光下的帆船](docs/images/preferences.webp)

我们用同一组 28 张演示插画做了两轮测试，每轮都从零开始。第一轮只给**另外 4 张图**打上精选或排除标记，第二轮把这 4 个选择全部反过来。飞鸟和孤帆始终没有标记，排名却对调了。

| 实测审美分 | 夕阳飞鸟 | 月下孤帆 |
| :--- | ---: | ---: |
| 还没标记时 | 65 | 65 |
| 更常保留暖调画面 | **73** | 70 |
| 反过来，更常保留冷调画面 | 64 | **71** |

两张图的技术分始终是 87 和 89。变化的是光选对个人喜好的估计。表中是这次演示的**审美分**，与工作台截图中默认显示的**综合分**不同。

<details>
<summary><strong>推荐怎么计算？</strong> 查看本地模型和三种选片方式</summary>

| 入口 | 适合什么时候看 | 依据 |
| --- | --- | --- |
| 技术精选 | 先挑一轮清晰、曝光合适的照片 | 清晰度、曝光、对比度和画面风险提示 |
| 审美精选 | 想找更符合自己喜好的照片 | 40% 画质 + 60% 偏好信号；没有反馈时使用初始估计 |
| 遗珠推荐 | 交片前再翻一次，避免漏掉不同构图 | 兼顾画质、偏好和画面差异，也会补看连拍备选 |

光选通过 ONNX Runtime 在本机运行 DINOv2，把预览图转成 384 维视觉特征，再参考你逐张给出的 <kbd>P</kbd> 和 <kbd>X</kbd> 调整推荐。同题材反馈权重更高，跨题材也有少量共享。批量标记不参与学习，没标记也不算不喜欢。

想看实现？从 [特征提取](app/vision.py)、[标记反馈](app/feedback.py) 和 [推荐排序](app/ranking.py) 开始。

</details>

## 从整理到备份

- **按原目录找照片。** 「文件夹相册」沿用硬盘目录层级，可以展开、多选、按路径搜索，或只看当前文件夹。扫描时分别显示已入库和已发现的张数，之后可增量更新。
- **把相似照片放在一起。** 「重复比选」区分主文件内容相同、视觉近似和连拍。放大后可同步查看细节。近似结果可能有遗漏；即使主文件相同，关联的 RAW 或修图记录也可能不同。光选不会自动去重。
- **确认后再复制。** 选择独立的备份目录，核对数量，点击「备份精选」。光选按原目录结构复制，按组处理配对的 RAW、JPEG 和关联文件，校验内容，遇到冲突不覆盖。完成后可再点「核验备份」。

> [!IMPORTANT]
> 「备份精选」会处理**所有相册中待备份的精选照片**，不限当前筛选。撤回标记不会删除已备份的副本。图库快照只保存数据库，不含原片。

「已排除 → 删除原片」是单独的磁盘操作。核对清单后，当前筛选的已排除照片（含折叠连拍）和列明的关联文件会移入 Windows 回收站。每次最多 1000 张，需要支持硬链接和回收站的磁盘。操作中不要移动或编辑原片；若中途停止请核对已处理文件。恢复时请在回收站还原整组文件，再扫描更新。

## 兼容性与常见问题

<details>
<summary><strong>支持哪些相机、RAW 和手机照片？</strong></summary>

| 来源 | 格式 |
| --- | --- |
| 佳能 / 索尼 / 尼康 | CR2、CR3 / ARW / NEF、NRW |
| 富士 / 松下 / 奥林巴斯 | RAF / RW2 / ORF |
| 手机及其他设备 | HEIC、HEIF、HIF、DNG（含部分 ProRAW） |
| 常用图片 | JPG、JPEG、PNG、TIFF、TIF、WebP |

具体支持取决于机型与编码。RAW 优先读取内嵌预览，1:1 指预览图尺寸，不保证有全分辨率预览或完整 EXIF。光选用于挑片，不做 RAW 精修，也不处理 Live Photo 的视频部分。支持格式预览失败时，可到「待检查」查看。

</details>

<details>
<summary><strong>闭眼、焦点和题材提示可靠吗？</strong></summary>

开发版：旧图库先点「扫描更新」重新分析。左侧「人像复核」可与相册、题材组合筛选。打开大图，在详情中点击人脸编号放大。每张最多检查 8 张脸，结合双眼眨眼系数与眼睑开合判断；结果不一致、小脸或超出上限会提示「眼睛待确认」。均睁眼只涵盖检测到的脸。主脸疑似闭眼影响技术分，次脸参与连拍比较，不自动排除。图库保存归一化脸框、眼框和判断结果，不建立身份档案。

眼部细节提示来自预览局部纹理，不是相机对焦点。侧脸、眼镜、低照度或遮挡都会影响判断。非人像的焦点提示依据纹理重心与清晰度，不一定对应你想拍的主体。请放大复核。

</details>

<details>
<summary><strong>打不开窗口，或无法完成分析？</strong></summary>

请先确认完整解压，没有单独移动 `光选.exe`。独立窗口依赖 [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)，不可用时会尝试用默认浏览器打开本机临时地址。部分电脑需要安装 [VC++ x64 运行库](https://aka.ms/vs/17/release/vc_redist.x64.exe)。若显卡兼容性有问题，可在启动器勾选「只用 CPU」。

</details>

<details>
<summary><strong>如何升级、换硬盘或迁移标记？</strong></summary>

- **升级版本：** 退出光选，备份 `%LOCALAPPDATA%\GuangXuan\Portable` 整个目录。新版另解压到新文件夹。
- **同一硬盘换了盘符：** 如果仍是同一卷、同一目录，在「图库管理」中重新关联盘符，然后重新选择并核验备份目录。这里也可以切换最近图库、修改显示名称、创建快照、清理失效缩略图。
- **换电脑或硬盘：** 先导出标记与偏好，另行复制原片和关联文件，保持相对路径。新库扫描后导入 `.gxmarks`，仅补录相对路径和主文件 SHA-256 都匹配的未标记照片。参考目录和备份目录需重新指定。

</details>

遇到问题？请在 [Issues](https://github.com/1TRhez/GuangXuan/issues) 提供 Windows 版本、光选版本、相机型号和复现步骤。请勿公开原片、私人路径、日志、缩略图、标记、图像特征或快照。

## 开发与许可

<details>
<summary><strong>从源码构建、运行测试与查看项目结构</strong></summary>

### 从源码构建

需要标准的 Windows x64 CPython 3.12（含 Tcl/Tk、pip 和运行库，发行构建使用 3.12.14），以及系统 .NET Framework 4.x 的 x64 C# 编译器。请使用干净的解释器，避免把非标准库文件带入分发。源码包不含第三方依赖、SDK 和模型权重。先把**同版本 Windows 压缩包**放在仓库的上一级，也可将下述路径替换成其解压后的 `app\models` 目录。

```powershell
py -3.12 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: numpy==2.3.5 pillow==12.3.0
& $py -I -B -X utf8 prepare.py ..\GuangXuan-2.3.0-win64.zip
& $py -I -B -X utf8 build.py
```

`prepare.py` 从本地包只取四个模型，逐个校验；从 NuGet 获取并校验 WebView2 SDK，从 PyPI 安装 [固定版本依赖](requirements.txt)。也可提前将 `Microsoft.Web.WebView2.1.0.3405.78.nupkg` 放入 `.tools`。已有 `app/deps` 不会被覆盖。更新依赖需先移走旧目录。构建产物位于仓库同级的 `光选发布`，不要在生产图库或数据文件夹中构建。只改 Python 和前端时可用 `& $py -I -B -X utf8 app/desktop.py` 调试，源码树无 `window.exe` 时会走浏览器模式。

### 测试

```powershell
foreach ($t in 'test_ranking','test_feedback','test_integrity','backup_test','backup_e2e','test_product','test_folders','test_focus','test_recycle','test_moments','test_defects','test_native_review','test_review_service','test_updater','test_update_ui','check_release') {
  & $py -I -B -X utf8 "tests/$t.py"
  if ($LASTEXITCODE) { throw "测试失败: $t" }
}
# 可选：使用已安装的 Edge 额外走真实页面交互。
& $py -m pip install --target .tools/playwright playwright
& $py -I -B -X utf8 tests/test_folders.py (Resolve-Path .tools/playwright).Path
& $py -I -B -X utf8 tests/test_subject_ui.py (Resolve-Path .tools/playwright).Path
& $py -I -B -X utf8 tests/test_stage2_ui.py (Resolve-Path .tools/playwright).Path
& $py -I -B -X utf8 tests/check_release.py (Resolve-Path .tools/playwright).Path
```

测试使用临时图库。`test_product.py` 的 RAW 关联件是模拟文件，用于验证配对和复制，不代表机型兼容性；HEIF 样本由纯色图生成。`check_release.py` 会解压成品，检查路径、内容和源码一致性，用包内解释器执行扫描、推理、标记、备份与核验。测试结束后仍应在另一台 Windows 电脑试用。

### 项目结构

| 目录或入口 | 作用 |
| --- | --- |
| `launcher.cs` / `window.cs` | 启动隔离的 Python 环境、WebView2 选片窗口 |
| `app/desktop.py` / `app/collections_gx.py` | 启动器、单实例、图库和迁移 |
| `app/library.py` / `app/indexer.py` / `app/photoio.py` | 文件分组、SQLite、增量扫描和预览 |
| `app/vision.py` / `app/insights.py` / `app/ranking.py` / `app/feedback.py` | 特征、画面提示、三路排序和偏好重算 |
| `app/subjects.py` / `app/focus.py` / `app/defects.py` / `app/moments.py` | 主体、局部清晰度、画面风险与连拍比较 |
| `app/native_review.py` / `app/review_service.py` | 原尺寸测量、取样及复查结果入库 |
| `app/duplicates.py` / `app/vault.py` | 重复分析、备份与复核 |
| `app/server.py` / `app/web/` | 回环地址上的临时本地服务和界面 |

</details>

### 发布和许可

Windows ZIP 和校验文件随 [GitHub Releases](https://github.com/1TRhez/GuangXuan/releases) 发布。仓库中的演示图使用合成素材，不随 Windows 程序分发。

光选的原创代码采用 [GNU 通用公共许可证第 3 版](LICENSE)（`GPL-3.0-only`，仅第 3 版）。你可以使用、研究、修改和再分发，也可以用于商业摄影或收费分发。程序按现状提供，在适用法律允许的范围内不提供担保。

仅在内部使用或修改，无需公开源码。对外分发受 GPL 约束的修改版时，须保留相关声明、标明修改及日期，并以 GPL v3 授权整个受约束的作品。分发二进制版本时，还须按许可证第 6 条向接收者提供完整对应源码或符合规定的获取方式。

第三方依赖、模型权重和运行库沿用各自许可，详见 [第三方声明](第三方声明.txt)。再分发时请另行核对模型、动态库及其对应源码的提供要求。
