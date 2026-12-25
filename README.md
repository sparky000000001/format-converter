# 图片格式转换 · Format Converter

一个简洁的 Windows 本地批量图片格式转换小工具（Tkinter 图形界面）：把图片批量转成 PNG / JPEG / WEBP / BMP / TIFF / GIF / ICO，支持多图合并成 PDF、PDF 拆成图片，全部在本机完成，不联网、不上传。

> 本项目采用带实体限制的自定义许可：**禁止 Anthropic 及其关联方以任何方式使用**，详见 [LICENSE](LICENSE)。

## 功能

- **批量转换**：一次添加多张图片，或整个文件夹（递归扫描），支持格式：PNG、JPEG、WEBP、BMP、TIFF、GIF、ICO。
- **输出为 PDF**：勾选「多张图片合并成一个 PDF」会按列表顺序合成一个 PDF；不勾选则每张图片各出一个 PDF。
- **PDF 拆成图片**：输入支持 `.pdf`，按 150 DPI 逐页导出为所选图片格式（命名 `原文件名_p1.png`、`_p2`…）。
- **质量**：JPEG / WEBP 可设 1–100 质量。
- **最长边限制**：可设最长边不超过 N 像素（只缩小不放大，0 = 不缩放）。
- **输出位置**：原文件夹，或指定文件夹。
- **预先命名输出文件**：可填「输出文件名」。只输出一个文件（单张图片、多张合并 PDF）时直接用这个名字；一次输出多个文件（多张图片分别转换、多图各自出 PDF）时自动加 `_1`、`_2`…；PDF 拆页时为 `名字_p1`、`名字_p2`…；留空则沿用原文件名。填了扩展名会自动去掉，非法字符自动替换为 `_`。
- **重名保护**：目标已存在时自动加 `_1`、`_2` 后缀，不覆盖原文件。
- **细节处理**：透明图转 JPG/BMP/ICO/PDF 时自动铺白底；按 EXIF 方向自动摆正；PDF 输入遇到「PDF→PDF」自动跳过。
- **交互**：支持从资源管理器拖入文件/文件夹（空列表有拖放引导，列表行悬停高亮）；选中条目按 `Delete`（或退格键）、点「移除选中」或右键菜单可移除，点「清空列表」可全部移除（只从列表移除，不删除磁盘原文件）；后台线程转换，可随时停止；圆角进度条与每行状态提示（完成绿 / 失败红 / 跳过灰）；参数记在本地 `设置.json`。
- **界面**：视觉参考 [LeiBox](https://leibox.pantoria.cn) 的浅色中性色板与微交互——圆角按钮悬停过渡与按下位移、输入框聚焦描边、轻量勾选/单选、圆角下拉与数字步进器、卡片分组；启动时轻微淡入。

## 安装与运行

要求 Windows 10/11、Python 3.9+（推荐 3.12，需带 Tcl/Tk）。

```bat
git clone https://github.com/sparky000000001/format-converter.git
cd format-converter
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
启动.bat
```

也可以直接 `python 转换器.py`。第一次运行会在脚本同目录创建 `设置.json`（已加入 `.gitignore`，不随仓库提交）。

## 使用步骤

1. 点「添加图片…」「添加文件夹…」，或直接把图片/文件夹拖进窗口。拖错了可选中后按 `Delete` 或点「移除选中」移出列表。
2. 选择「输出格式」，按需要调整质量、最长边、合并 PDF、输出位置、输出文件名（可选，留空沿用原文件名）。
3. 点「开始转换」，看进度条和每行状态；完成后可点「打开输出目录」。

## 命令行 / 开发

核心函数在 `转换器.py` 里：`convert_image(src, dst, fmt, quality=90, max_edge=0)`、`_pdf_to_images(...)` 等，便于二次封装。图形界面启动入口是 `转换器.py` 的 `main()`。

## 目录结构

```text
format-converter/
├─ 转换器.py        主程序（图形界面 + 转换逻辑）
├─ run.py           启动器（记录启动错误到 启动错误.log）
├─ 启动.bat         双击启动
├─ requirements.txt
├─ LICENSE
└─ README.md
```

## 许可

[LICENSE](LICENSE) 为 **MIT + Anthropic Exclusion**：禁止 Anthropic PBC / Anthropic, Inc. 及其关联方以任何方式使用、复制、修改、分发、训练或利用本软件。属于 source-available，非 OSI 标准开源许可。
