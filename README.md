# Mac Control MCP

让你的 AI 完全控制你的 Mac：截屏、鼠标、键盘、打开 App、滚动、剪贴板、窗口管理。

Built for Aru。

## 功能

| 工具 | 说明 |
|------|------|
| screenshot | 截屏，返回 base64 PNG |
| mouse_move | 移动鼠标 |
| mouse_click | 点击（左键/右键/双击）|
| keyboard_type | 打字 |
| keyboard_key | 按键/组合键 (cmd+c, return) |
| scroll | 滚动 |
| open_app | 打开 App |
| open_url | 打开网页 |
| clipboard_read | 读剪贴板 |
| clipboard_write | 写剪贴板 |
| get_windows | 列出所有窗口 |
| activate_app | 切换到某个 App |
| get_frontmost | 当前最前面的 App |
| screen_size | 屏幕分辨率 |
| drag | 拖拽 |
| run_command | 执行 shell 命令 |

## 部署

```bash
git clone https://github.com/brittanyyy77/mac-control-mcp.git
cd mac-control-mcp
pip3 install flask
cp .env.example .env
# 编辑 .env 填入 token
python3 server.py
```

## 依赖

- Python 3 + Flask
- macOS（使用 screencapture、AppleScript、pbcopy/pbpaste）
- 可选：brew install cliclick（鼠标键盘控制更快，没有会用 AppleScript fallback）

## Aru 接入

在 Aru 设置里添加 MCP 服务：
- 名称：Mac 控制
- URL：http://localhost:18780/mcp
- 认证：Bearer Token
- Token：你 .env 里的 MAC_CONTROL_TOKEN

## 许可

MIT
