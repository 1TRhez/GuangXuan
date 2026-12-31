# 光选 · GuangXuan

Windows x64 本地选片工作台。面向需要从大量旅行照、连拍和 RAW 中挑出成片的摄影爱好者。先比较，再决定；**打 X 不删原片，按 P 不自动复制**。

**[下载 Windows x64 完整版](https://github.com/1TRhez/GuangXuan/releases/download/v2.2.0-beta.2/GuangXuan-2.2-beta2-win64.zip)** · [更新说明与校验值](https://github.com/1TRhez/GuangXuan/releases/tag/v2.2.0-beta.2) · [反馈问题](https://github.com/1TRhez/GuangXuan/issues)

## 使用 2.2 Beta 2

下载 `GuangXuan-2.2-beta2-win64.zip` 和同名 `.sha256` 校验文件，不要下载 GitHub 自动生成的 Source code。完整解压到较短的本地路径，双击 `光选.exe`，选择照片目录。建议先用一个小相册的副本试用。无需安装 Python，无需在线推理。

- **文件夹相册**：清点后即按硬盘目录层级列出相册，可展开、折叠、多选、按路径搜索。默认包含子文件夹，也可仅查看直属照片。扫描时分别显示已入库和已发现的张数。

- Windows 10/11 x64；独立窗口使用系统 [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)，不可用时尝试默认浏览器。部分机器需安装 [VC++ x64 运行库](https://aka.ms/vs/17/release/vc_redist.x64.exe)。内测版未签名。
- `←` `→` 浏览，`空格` 放大，`C` 双图比较，`P` 精选，`X` 排除，`U` 撤回标记。详见 [使用说明](使用说明.txt)。
- **技术精选、审美精选、遗珠推荐**：画质、个人偏好和差异性分开看。逐张标记参与学习，批量精选不参与。相同题材的反馈权重更高，不同题材间仍有少量共享。
- **重复比选**：主文件 SHA-256 相同、视觉近似、连拍分组。近似查找并非穷举，关联文件可能有差异。只列候选，不自动去重。
- **格式**：佳能 CR2/CR3、索尼 ARW、HEIC/HEIF/HIF、DNG、NEF/NRW、RAF、RW2、ORF、JPEG、PNG、TIFF、WebP。具体支持取决于机型和压缩方式。不是 RAW 精修或 Live Photo 视频工具。
- **图库管理**：最近图库、显示名称、同卷盘符恢复、快照、清理失效缩略图、迁移 P/X 与学习来源。换电脑需要另行复制照片和关联文件，先扫描新库，再导入 `.gxmarks`。仅补录相对路径和主文件内容匹配的未标记照片。
- **数据安全**：复制精选须确认；按原目录组织，校验内容，不覆盖冲突。快照不含原图。升级前请退出并备份 `%LOCALAPPDATA%\GuangXuan\Portable`。路径、日志、标记、图像特征、快照都属于私人数据，请勿提交到仓库或附在公开 Issue 中。

### 判断边界

光选读取预览，不承诺所有 RAW 都有全分辨率预览或完整 EXIF。题材根据画面线索和快门估计。主要人脸的闭眼、微笑由关键点模型给出线索；遮挡或侧脸是未能可靠定位时的复核提示。非人像使用纹理重心与清晰度指标，不是通用主体检测。照片不会因这些提示被自动标记。

## 从源码构建

需要标准的 Windows x64 CPython 3.12（含 Tcl/Tk、pip 和运行库，发行构建使用 3.12.14），以及系统 .NET Framework 4.x 的 x64 C# 编译器。请使用干净的解释器，避免把非标准库文件带入分发。源码包不含第三方依赖、SDK 和模型权重。先把**同版本 Windows 压缩包**放在仓库的上一级，也可将下述路径替换成其解压后的 `app\models` 目录。

```powershell
py -3.12 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: numpy==2.3.5 pillow==12.3.0
& $py -I -B -X utf8 prepare.py ..\GuangXuan-2.2-beta2-win64.zip
& $py -I -B -X utf8 build.py
```

`prepare.py` 从本地包只取三个模型，逐个校验；从 NuGet 获取并校验 WebView2 SDK，从 PyPI 安装 [固定版本依赖](requirements.txt)。也可提前将 `Microsoft.Web.WebView2.1.0.3405.78.nupkg` 放入 `.tools`。已有 `app/deps` 不会被覆盖。更新依赖需先移走旧目录。构建产物位于仓库同级的 `光选发布`，不要在生产图库或数据文件夹中构建。只改 Python 和前端时可用 `& $py -I -B -X utf8 app/desktop.py` 调试，源码树无 `window.exe` 时会走浏览器模式。

### 测试

```powershell
foreach ($t in 'test_ranking','test_feedback','test_integrity','backup_test','backup_e2e','test_product','test_folders','check_release') {
  & $py -I -B -X utf8 "tests/$t.py"
  if ($LASTEXITCODE) { throw "测试失败: $t" }
}
# 可选：使用已安装的 Edge 额外走真实页面交互。
& $py -m pip install --target .tools/playwright playwright
& $py -I -B -X utf8 tests/test_folders.py (Resolve-Path .tools/playwright).Path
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
| `app/duplicates.py` / `app/vault.py` | 重复分析、备份与复核 |
| `app/server.py` / `app/web/` | 回环地址上的临时本地服务和界面 |

## 发布和许可

仅提交源码包解压后的内容，Windows ZIP 和校验文件作为对应 GitHub Release 的附件。请核对 [第三方声明](第三方声明.txt) 与各组件许可，尤其是模型再分发、动态库及其对应源码的提供要求。原项目代码尚未指定开源许可；公开可见不等于授予自由使用、修改或再分发的许可。第三方组件不因主项目许可发生改变。
