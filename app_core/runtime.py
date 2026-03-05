from __future__ import annotations

import asyncio
import inspect
import logging
import os
import queue
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, Signal

# Mitigate frequent screenshot timeout warnings on heavy pages.
os.environ.setdefault("TIMEOUT_ScreenshotEvent", "45")
os.environ.setdefault("TIMEOUT_BrowserStateRequestEvent", "90")

from browser_use import Agent, Browser, ChatOpenAI

from .models import BrowserProfile, LLMProfile, ensure_output_dir


@dataclass
class TaskRequest:
    task: str
    llm_profile: LLMProfile
    browser_profile: BrowserProfile
    max_steps: int
    max_actions_per_step: int
    max_failures: int
    markdown_output_path: str


class AgentRuntime(QThread):
    log_signal = Signal(str)
    result_signal = Signal(dict)
    error_signal = Signal(str)

    def __init__(self):
        super().__init__()
        self._task_queue: queue.Queue[TaskRequest | None] = queue.Queue()
        self._shutdown_event = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._current_agent: Agent | None = None
        self._browsers: dict[tuple[str, bool], Browser] = {}

    def run(self) -> None:
        try:
            asyncio.run(self._serve())
        except Exception as exc:
            self.error_signal.emit(str(exc))

    def submit_task(self, task_request: TaskRequest) -> None:
        self._task_queue.put(task_request)

    def shutdown(self) -> None:
        self._shutdown_event.set()
        self._task_queue.put(None)

    def request_stop_task(self) -> None:
        if self._loop and self._current_agent:
            self._loop.call_soon_threadsafe(self._current_agent.stop)
            self.log_signal.emit("INFO     [Agent] 用户请求停止任务，正在中断...")
        else:
            self.log_signal.emit("INFO     [Agent] 当前没有正在执行的任务")

    async def _serve(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.log_signal.emit("INFO     [Runtime] Browser runtime started")

        while not self._shutdown_event.is_set():
            queue_item = await asyncio.to_thread(self._task_queue.get)
            if queue_item is None:
                break

            try:
                result = await self._run_task(queue_item)
                self.result_signal.emit(result)
            except Exception as exc:
                self.error_signal.emit(str(exc))

        await self._close_all_browsers()
        self.log_signal.emit("INFO     [Runtime] Browser runtime stopped")

    async def _ensure_browser(
        self,
        browser_profile: BrowserProfile,
        force_restart: bool = False,
    ) -> Browser:
        profile_path = Path(browser_profile.profile_dir).expanduser().resolve()
        profile_path.mkdir(parents=True, exist_ok=True)
        key = self._browser_key(browser_profile)

        if force_restart and key in self._browsers:
            await self._drop_browser(key, reason="requested restart")

        if key in self._browsers:
            cached = self._browsers[key]
            if bool(getattr(cached, "is_cdp_connected", False)):
                self.log_signal.emit(
                    f"INFO     [Browser] Reusing browser profile: {browser_profile.name} ({profile_path})"
                )
                return cached

            await self._drop_browser(key, reason="disconnected by user")
            self.log_signal.emit(
                f"INFO     [Browser] Browser profile was disconnected, restarting: {browser_profile.name} ({profile_path})"
            )

        self.log_signal.emit(
            f"INFO     [Browser] Starting browser profile: {browser_profile.name} ({profile_path})"
        )
        browser = Browser(
            headless=browser_profile.headless,
            keep_alive=True,
            user_data_dir=str(profile_path),
        )
        await browser.start()
        self._browsers[key] = browser
        return browser

    @staticmethod
    def _browser_key(browser_profile: BrowserProfile) -> tuple[str, bool]:
        profile_path = Path(browser_profile.profile_dir).expanduser().resolve()
        return str(profile_path), browser_profile.headless

    async def _drop_browser(self, key: tuple[str, bool], reason: str) -> None:
        browser = self._browsers.pop(key, None)
        if not browser:
            return
        stop_fn = getattr(browser, "stop", None)
        if not callable(stop_fn):
            return
        try:
            stop_result = stop_fn()
            if inspect.isawaitable(stop_result):
                await stop_result
        except Exception as exc:
            self.log_signal.emit(f"WARNING  [Browser] Ignored browser stop error ({reason}): {exc}")

    async def _run_task(self, req: TaskRequest) -> dict:
        markdown_target = self._resolve_markdown_target(req.markdown_output_path)
        file_system_root = markdown_target.parent
        file_system_root.mkdir(parents=True, exist_ok=True)
        available_file_paths = self._collect_available_file_paths(file_system_root)

        llm = ChatOpenAI(
            model=req.llm_profile.model,
            base_url=req.llm_profile.base_url,
            api_key=req.llm_profile.api_key,
            temperature=req.llm_profile.temperature,
            remove_min_items_from_schema=True,
            remove_defaults_from_schema=True,
        )

        root_logger = logging.getLogger()
        ui_log_handler = self._create_browser_log_handler()
        root_logger.addHandler(ui_log_handler)

        self.log_signal.emit(f"INFO     [Agent] 📎 Agent files directory: {file_system_root / 'browseruse_agent_data'}")
        self.log_signal.emit(
            f"INFO     [Agent] 📁 Upload files available: {len(available_file_paths)} (from {file_system_root / 'uploads'})"
        )
        self.log_signal.emit("INFO     [Agent] Task started")

        history = None
        try:
            for attempt in range(2):
                browser = await self._ensure_browser(
                    req.browser_profile,
                    force_restart=attempt > 0,
                )
                step_callback = self._create_step_callback()
                agent = Agent(
                    task=req.task,
                    llm=llm,
                    browser=browser,
                    max_actions_per_step=req.max_actions_per_step,
                    max_failures=req.max_failures,
                    register_new_step_callback=step_callback,
                    file_system_path=str(file_system_root),
                    available_file_paths=available_file_paths,
                    display_files_in_done_text=False,
                )
                self._current_agent = agent
                try:
                    history = await agent.run(max_steps=req.max_steps)
                    break
                except Exception as exc:
                    if attempt == 0 and _is_browser_closed_error(exc):
                        self.log_signal.emit(
                            "WARNING  [Browser] Browser appears closed after task end, restarting session and retrying once"
                        )
                        continue
                    raise

            if history is None:
                raise RuntimeError("Agent did not produce history")
        finally:
            try:
                root_logger.removeHandler(ui_log_handler)
                ui_log_handler.close()
            except Exception:
                pass
            self._current_agent = None

        usage = getattr(history, "usage", None)
        usage_data = {
            "entry_count": getattr(usage, "entry_count", 0) if usage else 0,
            "prompt_tokens": getattr(usage, "total_prompt_tokens", 0) if usage else 0,
            "completion_tokens": getattr(usage, "total_completion_tokens", 0) if usage else 0,
            "total_tokens": getattr(usage, "total_tokens", 0) if usage else 0,
        }

        success = bool(getattr(history, "is_successful", lambda: None)() is True)
        done = bool(getattr(history, "is_done", lambda: None)() is True)
        errors = getattr(history, "errors", lambda: [])()
        final_result = _read_final_result(history)
        error_list = [err for err in errors if err]

        markdown_path = self._write_markdown_result(
            output_path=str(markdown_target),
            req=req,
            success=success,
            done=done,
            usage=usage_data,
            errors=error_list,
            final_result=final_result,
        )

        self.log_signal.emit(
            "INFO     [Agent] Task finished: "
            f"done={done}, success={success}, tokens={usage_data.get('total_tokens', 0)}, errors={len(error_list)}"
        )

        return {
            "success": success,
            "done": done,
            "errors": error_list,
            "usage": usage_data,
            "final_result": final_result,
            "markdown_path": str(markdown_path),
            "llm_name": req.llm_profile.name,
            "browser_name": req.browser_profile.name,
        }

    @staticmethod
    def _collect_available_file_paths(file_system_root: Path) -> list[str]:
        uploads_dir = file_system_root / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)

        allowed_suffixes = {
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".webp",
            ".bmp",
            ".pdf",
            ".txt",
            ".csv",
            ".md",
            ".doc",
            ".docx",
            ".xls",
            ".xlsx",
        }

        paths: list[str] = []
        for file_path in uploads_dir.rglob("*"):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in allowed_suffixes:
                continue
            paths.append(str(file_path.resolve()))

        return sorted(paths)

    def _resolve_markdown_target(self, output_path: str) -> Path:
        if output_path.strip():
            path = Path(output_path).expanduser()
            if path.suffix.lower() != ".md":
                path = path.with_suffix(".md")
            return path.resolve()

        output_dir = ensure_output_dir("outputs")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return (output_dir / f"task_{stamp}.md").resolve()

    def _create_step_callback(self):
        emitted_steps: set[int] = set()

        def _callback(_browser_state, model_output, step_number: int) -> None:
            if step_number in emitted_steps:
                return
            emitted_steps.add(step_number)

            eval_text = _safe_text(getattr(model_output, "evaluation_previous_goal", ""))
            next_goal = _safe_text(getattr(model_output, "next_goal", ""))
            action_text = _format_actions(getattr(model_output, "action", []))

            if next_goal:
                self.log_signal.emit(f"INFO     [Agent] 📍 Step {step_number}: {next_goal}")
            else:
                self.log_signal.emit(f"INFO     [Agent] 📍 Step {step_number}: executing")

            if eval_text:
                self.log_signal.emit(f"INFO     [Agent] 👍 Eval {step_number}: {eval_text}")

            if action_text:
                self.log_signal.emit(f"INFO     [Agent] ⚙️ Actions {step_number}: {action_text}")

        return _callback

    def _create_browser_log_handler(self) -> logging.Handler:
        class UILogHandler(logging.Handler):
            def __init__(self, owner: AgentRuntime, emit_fn):
                super().__init__(level=logging.INFO)
                self.owner = owner
                self.emit_fn = emit_fn
                self._screenshot_timeout_notified = False
                self._browser_closed_notified = False

            def emit(self, record: logging.LogRecord) -> None:
                try:
                    message = record.getMessage()
                    normalized = message.lower()
                    logger_name = (record.name or "").lower()

                    # Collapse repetitive screenshot-timeout stack traces into one friendly line.
                    if (
                        "screenshotwatchdog.on_screenshotevent" in normalized
                        or "clean screenshot failed" in normalized
                        or "clean screenshot timed out" in normalized
                    ):
                        if not self._screenshot_timeout_notified:
                            self._screenshot_timeout_notified = True
                            self.emit_fn(
                                "WARNING  [Browser] 页面较慢导致截图超时，已自动继续执行，可稍后重试关键步骤"
                            )
                        return

                    if "bubus" in logger_name and "timeout" in normalized:
                        return

                    browser_closed_patterns = (
                        "cannot navigate - browser not connected",
                        "websocket reconnection attempt",
                        "all 3 reconnection attempts failed",
                        "failed to open new tab - no browser is open",
                        "connection closed",
                    )
                    if any(item in normalized for item in browser_closed_patterns):
                        if self.owner._current_agent is None:
                            if not self._browser_closed_notified:
                                self._browser_closed_notified = True
                                self.emit_fn(
                                    "INFO     [Browser] 检测到浏览器已手动关闭，下次任务会自动重启浏览器"
                                )
                            return

                    level = f"{record.levelname:<8}"
                    channel = _normalize_channel(record.name)
                    self.emit_fn(f"{level} [{channel}] {message}")
                except Exception:
                    pass

        handler = UILogHandler(self, self.log_signal.emit)
        handler.addFilter(_BrowserUseFilter())
        return handler

    async def _close_all_browsers(self) -> None:
        for key, browser in list(self._browsers.items()):
            stop_fn = getattr(browser, "stop", None)
            if callable(stop_fn):
                stop_result = stop_fn()
                if inspect.isawaitable(stop_result):
                    await stop_result
            self._browsers.pop(key, None)

    def _write_markdown_result(
        self,
        output_path: str,
        req: TaskRequest,
        success: bool,
        done: bool,
        usage: dict,
        errors: list[str],
        final_result: str,
    ) -> Path:
        if output_path.strip():
            path = Path(output_path).expanduser()
            if path.suffix.lower() != ".md":
                path = path.with_suffix(".md")
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            output_dir = ensure_output_dir("outputs")
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = output_dir / f"task_{stamp}.md"

        markdown = [
            "# Agent Task Result",
            "",
            f"- Time: {datetime.now().isoformat(timespec='seconds')}",
            f"- LLM Profile: {req.llm_profile.name}",
            f"- Model: `{req.llm_profile.model}`",
            f"- Browser Profile: {req.browser_profile.name}",
            f"- Browser Dir: `{req.browser_profile.profile_dir}`",
            f"- Done: `{done}`",
            f"- Success: `{success}`",
            f"- Token Total: `{usage.get('total_tokens', 0)}`",
            "",
            "## Task",
            "",
            req.task,
            "",
            "## Final Result",
            "",
            final_result or "(No final result returned by agent)",
            "",
            "## Errors",
            "",
        ]

        if errors:
            for err in errors:
                markdown.append(f"- {err}")
        else:
            markdown.append("- None")

        path.write_text("\n".join(markdown), encoding="utf-8")
        return path


class _BrowserUseFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        name = (record.name or "").lower()
        message = (record.getMessage() or "").lower()

        if "bubus" in name and (
            "handler" in message and "has been running for" in message
            or "timeout error" in message
        ):
            return False

        allowed = (
            "browser_use",
            "cdp_use",
            "agent",
            "tools",
            "browser",
            "service",
        )
        return any(item in name for item in allowed)


def _normalize_channel(logger_name: str) -> str:
    lowered = (logger_name or "").lower()
    if "agent" in lowered:
        return "Agent"
    if "tool" in lowered:
        return "Tools"
    if "browser" in lowered or "cdp" in lowered:
        return "Browser"
    if "service" in lowered:
        return "Service"
    return "Runtime"


def _read_final_result(history: object) -> str:
    final_method = getattr(history, "final_result", None)
    if callable(final_method):
        try:
            data = final_method()
            if data is None:
                return ""
            return str(data)
        except Exception:
            return ""

    raw = getattr(history, "final_result", "")
    return str(raw) if raw else ""


def _safe_text(value: object) -> str:
    text = str(value).strip() if value is not None else ""
    return " ".join(text.split())


def _format_actions(actions: object) -> str:
    if not isinstance(actions, list):
        return ""

    names: list[str] = []
    for action in actions:
        payload = None
        if hasattr(action, "model_dump"):
            try:
                payload = action.model_dump(exclude_none=True, mode="json")
            except Exception:
                payload = None
        elif isinstance(action, dict):
            payload = action

        if isinstance(payload, dict) and payload:
            names.extend(str(k) for k in payload.keys())

    if not names:
        return ""

    joined = ", ".join(names)
    if len(joined) > 160:
        return f"{joined[:157]}..."
    return joined


def _is_browser_closed_error(exc: Exception) -> bool:
    text = str(exc).lower()
    markers = (
        "browser closed",
        "browser has been closed",
        "target closed",
        "connection closed",
        "websocket connection closed",
    )
    return any(marker in text for marker in markers)
