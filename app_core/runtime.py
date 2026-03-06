from __future__ import annotations

import asyncio
import inspect
import logging
import os
import queue
import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QThread, Signal

# Move these to the very top and increase significantly for concurrent heavy loads.
os.environ.setdefault("TIMEOUT_ScreenshotEvent", "120")
os.environ.setdefault("TIMEOUT_BrowserStateRequestEvent", "180")
os.environ.setdefault("TIMEOUT_NavigationCompleteEvent", "120")
os.environ.setdefault("BROWSER_USE_AX_TREE_TIMEOUT", "60")

from browser_use import Agent, Browser, ChatGoogle, ChatOpenAI
from browser_use.browser.profile import BrowserProfile as BuseProfile
from browser_use.browser.session import BrowserSession

from .models import BrowserProfile, LLMProfile, ensure_output_dir


def _patch_browser_use_switch_tab_race() -> None:
    current_handler = BrowserSession.on_SwitchTabEvent
    if getattr(current_handler, "_facebookauto_switch_tab_patch", False):
        return

    async def on_SwitchTabEvent(self, event):
        if not getattr(self, "agent_focus_target_id", None):
            for _ in range(10):
                await asyncio.sleep(0.05)
                if getattr(self, "agent_focus_target_id", None):
                    self.logger.debug("[FaceBookAuto] Agent focus recovered before SwitchTabEvent retry")
                    break

        return await current_handler(self, event)

    on_SwitchTabEvent._facebookauto_switch_tab_patch = True
    BrowserSession.on_SwitchTabEvent = on_SwitchTabEvent


_patch_browser_use_switch_tab_race()


@dataclass
class TaskRequest:
    session_id: str
    task: str
    llm_profile: LLMProfile
    browser_profile: BrowserProfile
    max_steps: int
    max_actions_per_step: int
    max_failures: int


class AgentRuntime(QThread):
    log_signal = Signal(str, str)
    result_signal = Signal(str, dict)
    error_signal = Signal(str, str)

    def __init__(self):
        super().__init__()
        self._task_queue: queue.Queue[TaskRequest | None] = queue.Queue()
        self._shutdown_event = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._running_agents: dict[str, Agent] = {}
        self._pending_tasks: dict[str, asyncio.Task] = {} # Map session_id to task
        self._profile_locks: dict[tuple[str, bool], asyncio.Lock] = {}
        self._browsers: dict[tuple[str, bool], Browser] = {}

    def run(self) -> None:
        try:
            asyncio.run(self._serve())
        except Exception as exc:
            self.error_signal.emit("global", str(exc))

    def submit_task(self, task_request: TaskRequest) -> None:
        self._task_queue.put(task_request)

    def shutdown(self) -> None:
        self._shutdown_event.set()
        self._task_queue.put(None)

    def request_stop_task(self, session_id: str) -> None:
        if self._loop and session_id in self._running_agents:
            agent = self._running_agents[session_id]
            self._loop.call_soon_threadsafe(agent.stop)
            # Also cancel the wrapping task to be faster
            if session_id in self._pending_tasks:
                self._loop.call_soon_threadsafe(self._pending_tasks[session_id].cancel)
            self.log_signal.emit(session_id, "INFO     [Agent] 用户请求停止任务，正在中断...")
        else:
            self.log_signal.emit(session_id, "INFO     [Agent] 当前没有正在执行的任务")

    async def _serve(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.log_signal.emit("global", "INFO     [Runtime] Browser runtime started")

        while not self._shutdown_event.is_set():
            try:
                queue_item = await asyncio.to_thread(self._task_queue.get)
                if queue_item is None:
                    break

                task = asyncio.create_task(self._run_task_safe(queue_item))
                sid = queue_item.session_id
                self._pending_tasks[sid] = task
                task.add_done_callback(lambda t, s=sid: self._pending_tasks.pop(s, None))
            except Exception:
                break

        # Shutdown sequence: FORCE CANCEL
        if self._pending_tasks:
            self.log_signal.emit("global", f"INFO     [Runtime] Cancelling {len(self._pending_tasks)} active tasks...")
            for t in self._pending_tasks.values():
                t.cancel()
            await asyncio.gather(*self._pending_tasks.values(), return_exceptions=True)

        await self._close_all_browsers()
        await asyncio.sleep(0.5)
        self.log_signal.emit("global", "INFO     [Runtime] Browser runtime stopped")

    async def _run_task_safe(self, req: TaskRequest) -> None:
        try:
            result = await self._run_task(req)
            self.result_signal.emit(req.session_id, result)
        except asyncio.CancelledError:
            self.log_signal.emit(req.session_id, "INFO     [Agent] 任务已取消")
        except Exception as exc:
            self.error_signal.emit(req.session_id, str(exc))

    async def _create_browser(
        self,
        browser_profile: BrowserProfile,
        session_id: str,
    ) -> Browser:
        profile_path = Path(browser_profile.profile_dir).expanduser().resolve()
        profile_path.mkdir(parents=True, exist_ok=True)

        self.log_signal.emit(
            session_id,
            f"INFO     [Browser] Starting browser profile: {browser_profile.name} ({profile_path})"
        )
        
        buse_profile = BuseProfile(
            headless=browser_profile.headless,
            user_data_dir=str(profile_path),
            args=["--start-maximized"],
            no_viewport=True,
        )
        
        browser = Browser(browser_profile=buse_profile)
        await browser.start()
        return browser

    @staticmethod
    def _browser_key(browser_profile: BrowserProfile) -> tuple[str, bool]:
        profile_path = Path(browser_profile.profile_dir).expanduser().resolve()
        return str(profile_path), browser_profile.headless

    async def _stop_browser(self, browser: Browser | None) -> None:
        if not browser:
            return
        stop_fn = getattr(browser, "stop", None)
        if callable(stop_fn):
            try:
                res = stop_fn()
                if inspect.isawaitable(res):
                    await res
            except Exception:
                pass

    def _get_profile_lock(self, browser_profile: BrowserProfile) -> asyncio.Lock:
        key = self._browser_key(browser_profile)
        lock = self._profile_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._profile_locks[key] = lock
        return lock

    async def _run_task(self, req: TaskRequest) -> dict:
        file_system_root = self._session_output_root(req.session_id)
        available_file_paths = self._collect_available_file_paths(file_system_root)

        # LLM Factory: Support multiple providers
        if req.llm_profile.provider == "google":
            llm = ChatGoogle(
                model=req.llm_profile.model,
                api_key=req.llm_profile.api_key,
                temperature=req.llm_profile.temperature,
            )
        else:
            llm = ChatOpenAI(
                model=req.llm_profile.model,
                base_url=req.llm_profile.base_url,
                api_key=req.llm_profile.api_key,
                temperature=req.llm_profile.temperature,
                remove_min_items_from_schema=True,
                remove_defaults_from_schema=True,
            )

        ui_log_handler = self._create_browser_log_handler(req.session_id)
        root_logger = logging.getLogger()
        root_logger.addHandler(ui_log_handler)

        self.log_signal.emit(req.session_id, f"INFO     [Agent] Task started (LLM: {req.llm_profile.name} - {req.llm_profile.model})")
        self.log_signal.emit(req.session_id, f"INFO     [Runtime] 会话输出目录: {file_system_root}")

        history = None
        lock = self._get_profile_lock(req.browser_profile)
        if lock.locked():
            self.log_signal.emit(req.session_id, "INFO     [Runtime] 同一浏览器环境正在使用，已排队等待")
        try:
            async with lock:
                for attempt in range(2):
                    browser: Browser | None = None
                    try:
                        browser = await self._create_browser(req.browser_profile, session_id=req.session_id)
                        step_callback = self._create_step_callback(req.session_id)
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
                        self._running_agents[req.session_id] = agent
                        history = await agent.run(max_steps=req.max_steps)
                        break
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        if attempt == 0 and _is_browser_closed_error(exc):
                            self.log_signal.emit(req.session_id, "WARNING  [Browser] Browser closed, retrying...")
                            continue
                        raise
                    finally:
                        await self._stop_browser(browser)
                if history is None:
                    raise RuntimeError("No history produced")
        finally:
            root_logger.removeHandler(ui_log_handler)
            self._running_agents.pop(req.session_id, None)

        usage = getattr(history, "usage", None)
        usage_data = {
            "entry_count": getattr(usage, "entry_count", 0) if usage else 0,
            "total_tokens": getattr(usage, "total_tokens", 0) if usage else 0,
        }
        return {
            "success": bool(getattr(history, "is_successful", lambda: False)()),
            "usage": usage_data,
            "final_result": _read_final_result(history),
            "errors": getattr(history, "errors", lambda: [])(),
        }

    @staticmethod
    def _collect_available_file_paths(file_system_root: Path) -> list[str]:
        shared_uploads_dir = ensure_output_dir("outputs") / "uploads"
        shared_uploads_dir.mkdir(parents=True, exist_ok=True)
        session_uploads_dir = file_system_root / "uploads"
        session_uploads_dir.mkdir(parents=True, exist_ok=True)
        files: set[str] = set()
        for root_dir in (shared_uploads_dir, session_uploads_dir):
            files.update(str(f.resolve()) for f in root_dir.rglob("*") if f.is_file())
        return sorted(files)

    @staticmethod
    def _session_output_root(session_id: str) -> Path:
        safe_session_id = "".join(ch for ch in session_id if ch.isalnum() or ch in ("-", "_")) or "unknown"
        return ensure_output_dir(str(Path("outputs") / "sessions" / safe_session_id))

    def _create_step_callback(self, session_id: str):
        emitted_steps: set[int] = set()
        def _callback(_browser_state, model_output, step_number: int) -> None:
            if step_number in emitted_steps:
                return
            emitted_steps.add(step_number)
            next_goal = _safe_text(getattr(model_output, "next_goal", "executing"))
            self.log_signal.emit(session_id, f"INFO     [Agent] 📍 Step {step_number}: {next_goal}")
        return _callback

    def _create_browser_log_handler(self, session_id: str) -> logging.Handler:
        class UILogHandler(logging.Handler):
            def __init__(self, emit_fn):
                super().__init__(level=logging.INFO)
                self.emit_fn = emit_fn
            def emit(self, record: logging.LogRecord) -> None:
                try:
                    level = f"{record.levelname:<8}"
                    channel = _normalize_channel(record.name)
                    self.emit_fn(session_id, f"{level} [{channel}] {record.getMessage()}")
                except Exception:
                    pass
        handler = UILogHandler(self.log_signal.emit)
        handler.addFilter(_BrowserUseFilter())
        return handler

    async def _close_all_browsers(self) -> None:
        for key, browser in list(self._browsers.items()):
            stop_fn = getattr(browser, "stop", None)
            if callable(stop_fn):
                try:
                    res = stop_fn()
                    if inspect.isawaitable(res):
                        await res
                except Exception:
                    pass
            self._browsers.pop(key, None)


class _BrowserUseFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        name = (record.name or "").lower()
        allowed = ("browser_use", "cdp_use", "agent", "tools", "browser", "service")
        return any(item in name for item in allowed)

def _normalize_channel(logger_name: str) -> str:
    lowered = (logger_name or "").lower()
    if "agent" in lowered:
        return "Agent"
    if "tool" in lowered:
        return "Tools"
    if "browser" in lowered or "cdp" in lowered:
        return "Browser"
    return "Runtime"

def _read_final_result(history: object) -> str:
    method = getattr(history, "final_result", None)
    if callable(method):
        try:
            return str(method() or "")
        except Exception:
            return ""
    return str(getattr(history, "final_result", ""))

def _safe_text(value: object) -> str:
    text = str(value).strip() if value is not None else ""
    return " ".join(text.split())

def _is_browser_closed_error(exc: Exception) -> bool:
    text = str(exc).lower()
    markers = ("browser closed", "target closed", "connection closed")
    return any(marker in text for marker in markers)
