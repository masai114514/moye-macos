# 墨页

墨页是 macOS 手写内容生成与文档排版应用。

## 仓库内容

- `editor/`：应用内 Python 后端与 HTML、CSS、JavaScript 界面源码
- `assets/`：内置笔迹数据包与 SDT 字形资源
- [Releases](https://github.com/masai114514/moye-macos/releases)：可直接运行的 macOS 应用包

## 当前源码范围

已公开应用包中实际存在的编辑器源码和所需笔迹资源。macOS 原生启动壳 `Contents/MacOS/Moye` 目前只有编译后的 arm64 可执行文件，没有对应的 Swift/Xcode 源文件，因此仓库不包含该启动壳源码。

## 下载应用

前往 [v0.61 Release](https://github.com/masai114514/moye-macos/releases/tag/v0.61)，下载 macOS 14+、Apple silicon 版本。

## 许可

SDT 字形资源的来源和许可说明见 `editor/SDT-LICENSE.txt`。
