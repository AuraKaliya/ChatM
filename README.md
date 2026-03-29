# Chat Simulator

用于视频剪辑小剧场的 PySide6 聊天模拟器骨架项目。

## 当前包含

- PySide6 桌面应用入口
- 左侧聊天预览区
- 消息、样式、成员、剧本四个面板
- 基础剧本解析与播放骨架
- 聊天区域 3 秒无新消息后淡出隐藏
- 项目 JSON 保存 / 读取
- 剧本驱动的 PNG 序列导出
- MP4 导出（需要本机安装 ffmpeg，或手动指定 ffmpeg.exe 路径）
- GIF 导出
- 成员与样式会独立保存到启动时读取的全局配置文件 `data/app_settings.json`
- DaVinci 透明素材导出模式（透明 PNG 序列 + `export_info.json`）

## 安装

```bash
pip install -e .
```

## 运行

```bash
python -m chat_simulator
```

Windows 下也可以直接运行项目根目录里的 `start_chat_simulator.bat`。

## 剧本格式

按行读取，使用 `|` 分隔：

```text
0.0|user_a|other|你到了吗
1.2|me|self|到了
4.8|user_b|other|那开始吧
```
