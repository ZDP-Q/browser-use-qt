# FaceBookAuto - AI 浏览器自动化工具

## 项目简介
FaceBookAuto 是一款赋能 AI 的浏览器自动化工具，利用 `browser-use` 框架结合大语言模型（LLM）和 Playwright，通过 PySide6 开发的图形界面，为用户提供便捷、直观的 AI 自动化体验。

它支持配置多个大模型（如 OpenAI, 通义千问等）和多个浏览器环境，并能实时展示 AI 的思考过程、执行步骤及最终结果。

## 核心功能
- **🤖 AI 代理驱动**: 采用 `browser-use` 框架，让 AI 能够像人类一样理解网页并进行交互。
- **🖥️ 多环境管理**: 支持保存多个浏览器 Profile，持久化 Cookie、登录信息等，实现会话独立与状态留存。
- **🛠️ 灵活模型配置**: 预设并一键切换不同的 LLM 服务（支持所有 OpenAI 兼容接口）。
- **📊 实时状态反馈**: 
    - 实时控制台日志显示 AI 执行路径。
    - 自动生成 Markdown 格式的执行报告，记录任务耗时、Token 消耗及最终产出。
- **💎 Windows 深度优化**: 针对 Windows 平台处理了高 DPI 模糊、控制台警告拦截等问题，确保顺滑体验。

## 快速入门

### 环境准备
项目使用 [uv](https://github.com/astral-sh/uv) 进行包管理。请先确保已安装 `uv`。

```bash
# 克隆项目
git clone https://github.com/your-repo/FaceBookAuto.git
cd FaceBookAuto

# 安装依赖
uv sync

# 安装 Playwright 浏览器驱动
uv run playwright install chromium
```

### 运行应用
```bash
uv run main.py
```

### 配置建议
1. 启动应用后，在侧边栏配置 **大模型 (LLM)**：支持 OpenAI 格式，推荐使用通义千问等高性能模型。
2. 配置 **浏览器环境**：指定数据目录以持久化登录状态。
3. 输入任务指令，点击“发送任务”即可开始。

### Agent 自动上传图片
1. 将待上传文件放入 `outputs/uploads/`（支持 `png/jpg/jpeg/gif/webp` 等）。
2. 在任务中明确告诉 Agent 文件名与目标，例如：

```text
打开发布页面，点击“上传图片”，并上传 outputs/uploads/post_cover.png，然后继续发布流程。
```

3. 运行时会自动把 `outputs/uploads/` 下的文件注册到 Agent 的可上传白名单，无需手动选择本地文件弹窗。

## 技术栈
- **核心框架**: `browser-use` (AI Agent)
- **GUI 框架**: `PySide6` (Qt 6)
- **自动化工具**: `Playwright`
- **并发处理**: `asyncio` + `QThread`
- **语言支持**: Python 3.13+

## 架构简述
- **UI 层 (`app_core/ui.py`)**: 响应式侧边栏和主控制台，通过信号与后台通信。
- **运行层 (`app_core/runtime.py`)**: 维护独立的线程和 `asyncio` 事件循环，管理浏览器实例的生命周期。
- **配置层 (`app_core/models.py`)**: 强类型的数据结构，支持 JSON 持久化与迁移。

## 开发与贡献
项目使用 `ruff` 维护代码规范。
```bash
# 运行检查
uv run ruff check .
# 自动修复
uv run ruff check --fix .
```

---
*注：本项目仅供学习交流使用，请遵守相关网站的服务条款。*
