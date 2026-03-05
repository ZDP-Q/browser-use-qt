# FaceBookAuto 开发指令集 (GEMINI.md)

## 项目架构与核心约束

### 1. 异步交互模型 (Critical)
项目采用 **PySide6 (主线程)** + **QThread (Runtime 线程)** 的架构：
- **Runtime 线程 (`AgentRuntime`)**: 继承自 `QThread`，内部运行 `asyncio` 事件循环。
- **任务提交**: 必须通过 `AgentRuntime.submit_task(TaskRequest)`。
- **通信机制**: 严禁直接访问 UI 组件。必须通过 `log_signal` (实时日志)、`result_signal` (结果) 和 `error_signal` (错误) 进行线程间通信。

### 2. 浏览器实例管理
- **缓存机制**: `AgentRuntime` 通过 `profile_dir` 缓存 `Browser` 实例。
- **持久化**: 默认通过 `user_data_dir` 指定目录，确保 Cookie 等状态持久化。
- **重连逻辑**: Runtime 已实现 `_is_browser_closed_error` 检测。修改自动化逻辑时需保留此机制，确保浏览器意外关闭后能重新启动。

### 3. Windows 环境特殊处理
- **DPI 适配**: 必须在 `QApplication` 初始化前调用 `app_core.app._configure_qt_dpi`，否则在高分屏下 UI 会模糊。
- **日志拦截**: `runtime.py` 中的 `UILogHandler` 负责拦截全局日志并推送到 UI。若新增模块产生过多日志，需在 `_BrowserUseFilter` 中添加过滤规则。

## 开发规范

### 1. 配置扩展
- 修改 `AppConfig` 或 `LLMProfile` 时，必须更新 `app_core/models.py`。
- **兼容性**: 必须在 `app_config_from_raw` 中处理旧版本 JSON 配置的迁移逻辑。

### 2. UI 组件修改
- **样式**: 全局 QSS 定义在 `app_core/style.py`。新增组件应优先复用现有样式类（如 `QPushButton#ActionButton`）。
- **会话管理**: 每个会话（Session）的状态存储在 `MainWindow.sessions` 字典中。切换会话应同步更新侧边栏 Picker 的状态。

### 3. 性能优化
- **超时设置**: 针对重负载页面，已预设环境变量：
    - `TIMEOUT_ScreenshotEvent = "45"`
    - `TIMEOUT_BrowserStateRequestEvent = "90"`
- **Token 统计**: 任务结束后，必须从 `history.usage` 中提取 Token 消耗并记录在 Markdown 报告中。

## 常用开发指令
- **同步依赖**: `uv sync`
- **代码格式化**: `uv run ruff check --fix .`
- **运行应用**: `uv run main.py`

## 提交准则
- **忽略目录**: `.browser_profile*`, `outputs/`, `__pycache__` 严禁提交。
- **配置安全**: `app_config.json` (若存在) 包含敏感 API Key，严禁提交。
