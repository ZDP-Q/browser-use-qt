from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .config_store import save_config
from .models import AppConfig, BrowserProfile, LLMProfile, SessionData
from .runtime import AgentRuntime, TaskRequest
from .style import APP_STYLE


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig):
        super().__init__()
        self.setWindowTitle("Browser Agent Studio")
        self.resize(1300, 820)
        self.setStyleSheet(APP_STYLE)

        self.config = config.ensure_valid()
        self.runtime = AgentRuntime()
        self.runtime.log_signal.connect(self.on_runtime_log)
        self.runtime.error_signal.connect(self.on_worker_error)
        self.runtime.result_signal.connect(self.on_worker_result)
        self.runtime.start()
        self.is_busy = False

        self.sessions: dict[str, SessionData] = {}
        self.current_session_id = ""

        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(250)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(18, 22, 18, 18)
        sidebar_layout.setSpacing(10)

        brand_title = QLabel("Task Forge")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("会话化浏览器自动化工作台")
        brand_sub.setObjectName("BrandSub")

        self.nav_chat_btn = QPushButton("任务面板")
        self.nav_chat_btn.setObjectName("NavButton")
        self.nav_chat_btn.setCheckable(True)
        self.nav_chat_btn.setChecked(True)

        self.nav_settings_btn = QPushButton("配置中心")
        self.nav_settings_btn.setObjectName("NavButton")
        self.nav_settings_btn.setCheckable(True)

        sidebar_layout.addWidget(brand_title)
        sidebar_layout.addWidget(brand_sub)
        sidebar_layout.addSpacing(20)
        sidebar_layout.addWidget(self.nav_chat_btn)
        sidebar_layout.addWidget(self.nav_settings_btn)
        sidebar_layout.addStretch()

        content_panel = QFrame()
        content_panel.setObjectName("ContentPanel")
        content_layout = QVBoxLayout(content_panel)
        content_layout.setContentsMargins(22, 22, 22, 22)

        self.stack = QStackedWidget()
        content_layout.addWidget(self.stack)

        self._build_chat_page()
        self._build_settings_page()

        self.stack.addWidget(self.chat_page)
        self.stack.addWidget(self.settings_page)

        main_layout.addWidget(sidebar)
        main_layout.addWidget(content_panel, 1)

        self.nav_chat_btn.clicked.connect(self.show_chat_page)
        self.nav_settings_btn.clicked.connect(self.show_settings_page)
        self.new_session_btn.clicked.connect(self.create_new_session)
        self.session_combo.currentIndexChanged.connect(self.on_session_changed)
        self.agent_log_box.toggled.connect(self.on_agent_log_toggled)
        self.send_btn.clicked.connect(self.on_send_task)
        self.stop_btn.clicked.connect(self.on_stop_task)
        self.clear_btn.clicked.connect(self.on_clear_session_logs)

        self.llm_picker.currentIndexChanged.connect(self.on_llm_picker_changed)
        self.browser_picker.currentIndexChanged.connect(self.on_browser_picker_changed)

        self.save_limits_btn.clicked.connect(self.on_save_limits)
        self.new_llm_btn.clicked.connect(self.on_new_llm_profile)
        self.save_llm_btn.clicked.connect(self.on_save_llm_profile)
        self.delete_llm_btn.clicked.connect(self.on_delete_llm_profile)
        self.new_browser_btn.clicked.connect(self.on_new_browser_profile)
        self.save_browser_btn.clicked.connect(self.on_save_browser_profile)
        self.delete_browser_btn.clicked.connect(self.on_delete_browser_profile)

        self._refresh_profile_combos()
        self.create_new_session()
        self.append_log("[系统] 应用已启动。支持多模型切换、会话级浏览器配置与 Markdown 输出。")

    def _build_chat_page(self) -> None:
        self.chat_page = QWidget()
        chat_layout = QVBoxLayout(self.chat_page)
        chat_layout.setSpacing(10)

        title = QLabel("任务面板")
        title.setObjectName("PageTitle")
        desc = QLabel("每个会话绑定自己的模型与浏览器配置，可复用历史浏览器，也可新建新的浏览器目录。")
        desc.setObjectName("Muted")

        session_row = QHBoxLayout()
        self.session_combo = QComboBox()
        self.new_session_btn = QPushButton("新建会话")
        session_row.addWidget(QLabel("会话"))
        session_row.addWidget(self.session_combo, 1)
        session_row.addWidget(self.new_session_btn)

        runtime_row = QHBoxLayout()
        self.llm_picker = QComboBox()
        self.browser_picker = QComboBox()
        runtime_row.addWidget(QLabel("当前模型"))
        runtime_row.addWidget(self.llm_picker, 1)
        runtime_row.addWidget(QLabel("浏览器配置"))
        runtime_row.addWidget(self.browser_picker, 1)

        markdown_row = QHBoxLayout()
        self.markdown_output_edit = QLineEdit("outputs/latest_result.md")
        markdown_row.addWidget(QLabel("Markdown 输出"))
        markdown_row.addWidget(self.markdown_output_edit, 1)

        self.chat_log = QTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_log.setPlaceholderText("这里显示聊天与执行摘要")

        self.task_input = QTextEdit()
        self.task_input.setFixedHeight(140)
        self.task_input.setPlaceholderText("输入任务，例如：打开 Facebook 页面，抓取最近 7 天视频数据并输出为 markdown")

        button_row = QHBoxLayout()
        self.send_btn = QPushButton("发送任务")
        self.stop_btn = QPushButton("停止任务")
        self.stop_btn.setEnabled(False)
        self.clear_btn = QPushButton("清空会话")
        button_row.addWidget(self.send_btn)
        button_row.addWidget(self.stop_btn)
        button_row.addWidget(self.clear_btn)

        self.agent_log_box = QGroupBox("Agent 实时日志")
        self.agent_log_box.setCheckable(True)
        self.agent_log_box.setChecked(True)
        self.agent_log = QTextEdit()
        self.agent_log.setReadOnly(True)
        self.agent_log.setPlaceholderText("INFO [Agent] ...")
        agent_layout = QVBoxLayout(self.agent_log_box)
        agent_layout.addWidget(self.agent_log)

        self.status_label = QLabel("状态：空闲")
        self.status_label.setObjectName("StatusIdle")

        chat_layout.addWidget(title)
        chat_layout.addWidget(desc)
        chat_layout.addLayout(session_row)
        chat_layout.addLayout(runtime_row)
        chat_layout.addLayout(markdown_row)
        chat_layout.addWidget(self.chat_log, 2)
        chat_layout.addWidget(self.task_input)
        chat_layout.addLayout(button_row)
        chat_layout.addWidget(self.agent_log_box, 2)
        chat_layout.addWidget(self.status_label)

    def _build_settings_page(self) -> None:
        self.settings_page = QWidget()
        layout = QVBoxLayout(self.settings_page)

        title = QLabel("配置中心")
        title.setObjectName("PageTitle")
        desc = QLabel("集中管理模型配置、浏览器配置以及全局执行参数")
        desc.setObjectName("Muted")

        limits_group = QGroupBox("执行参数")
        limits_form = QFormLayout(limits_group)
        self.max_steps_spin = QSpinBox()
        self.max_steps_spin.setRange(1, 2000)
        self.max_steps_spin.setValue(self.config.max_steps)

        self.max_actions_spin = QSpinBox()
        self.max_actions_spin.setRange(1, 20)
        self.max_actions_spin.setValue(self.config.max_actions_per_step)

        self.max_failures_spin = QSpinBox()
        self.max_failures_spin.setRange(1, 100)
        self.max_failures_spin.setValue(self.config.max_failures)

        self.default_output_dir_edit = QLineEdit(self.config.default_markdown_output_dir)
        self.save_limits_btn = QPushButton("保存执行参数")

        limits_form.addRow("Max Steps", self.max_steps_spin)
        limits_form.addRow("Max Actions / Step", self.max_actions_spin)
        limits_form.addRow("Max Failures", self.max_failures_spin)
        limits_form.addRow("默认 Markdown 输出目录", self.default_output_dir_edit)
        limits_form.addRow(self.save_limits_btn)

        llm_group = QGroupBox("模型配置")
        llm_form = QFormLayout(llm_group)
        self.llm_config_combo = QComboBox()
        self.llm_name_edit = QLineEdit()
        self.model_edit = QLineEdit()
        self.base_url_edit = QLineEdit()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self.temperature_spin = QDoubleSpinBox()
        self.temperature_spin.setRange(0.0, 2.0)
        self.temperature_spin.setSingleStep(0.1)

        llm_btn_row = QHBoxLayout()
        self.new_llm_btn = QPushButton("新建模型")
        self.save_llm_btn = QPushButton("保存模型")
        self.delete_llm_btn = QPushButton("删除模型")
        llm_btn_row.addWidget(self.new_llm_btn)
        llm_btn_row.addWidget(self.save_llm_btn)
        llm_btn_row.addWidget(self.delete_llm_btn)

        llm_form.addRow("模型配置", self.llm_config_combo)
        llm_form.addRow("名称", self.llm_name_edit)
        llm_form.addRow("Model", self.model_edit)
        llm_form.addRow("Base URL", self.base_url_edit)
        llm_form.addRow("API Key", self.api_key_edit)
        llm_form.addRow("Temperature", self.temperature_spin)
        llm_form.addRow(llm_btn_row)

        browser_group = QGroupBox("浏览器配置")
        browser_form = QFormLayout(browser_group)
        self.browser_config_combo = QComboBox()
        self.browser_name_edit = QLineEdit()
        self.profile_dir_edit = QLineEdit()
        self.headless_check = QCheckBox("Headless")

        browser_btn_row = QHBoxLayout()
        self.new_browser_btn = QPushButton("新建浏览器")
        self.save_browser_btn = QPushButton("保存浏览器")
        self.delete_browser_btn = QPushButton("删除浏览器")
        browser_btn_row.addWidget(self.new_browser_btn)
        browser_btn_row.addWidget(self.save_browser_btn)
        browser_btn_row.addWidget(self.delete_browser_btn)

        browser_form.addRow("浏览器配置", self.browser_config_combo)
        browser_form.addRow("名称", self.browser_name_edit)
        browser_form.addRow("Profile Dir", self.profile_dir_edit)
        browser_form.addRow("运行模式", self.headless_check)
        browser_form.addRow(browser_btn_row)

        self.llm_config_combo.currentIndexChanged.connect(self.on_llm_config_combo_changed)
        self.browser_config_combo.currentIndexChanged.connect(self.on_browser_config_combo_changed)

        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(limits_group)
        layout.addWidget(llm_group)
        layout.addWidget(browser_group)
        layout.addStretch()

    def show_chat_page(self) -> None:
        self.nav_chat_btn.setChecked(True)
        self.nav_settings_btn.setChecked(False)
        self.stack.setCurrentIndex(0)

    def show_settings_page(self) -> None:
        self.nav_chat_btn.setChecked(False)
        self.nav_settings_btn.setChecked(True)
        self.stack.setCurrentIndex(1)

    def append_log(self, text: str) -> None:
        if self.current_session_id in self.sessions:
            self.sessions[self.current_session_id].chat_logs.append(text)
        self.chat_log.append(text)

    def append_agent_log(self, text: str) -> None:
        if self.current_session_id in self.sessions:
            self.sessions[self.current_session_id].agent_logs.append(text)
        self.agent_log.append(text)

    def create_new_session(self) -> None:
        idx = len(self.sessions) + 1
        session_id = f"session-{idx}"
        llm_id = self.config.llm_profiles[0].profile_id
        browser_id = self.config.browser_profiles[0].profile_id
        data = SessionData(
            session_id=session_id,
            title=f"会话 {idx}",
            llm_profile_id=llm_id,
            browser_profile_id=browser_id,
        )
        self.sessions[session_id] = data
        self.session_combo.addItem(data.title, session_id)
        self.session_combo.setCurrentIndex(self.session_combo.count() - 1)
        self.append_log(f"[系统] 已创建 {data.title}")

    def on_session_changed(self, index: int) -> None:
        if index < 0:
            return
        session_id = self.session_combo.itemData(index)
        if not session_id or session_id not in self.sessions:
            return

        self.current_session_id = session_id
        session = self.sessions[session_id]

        self.chat_log.setPlainText("\n".join(session.chat_logs))
        self.agent_log.setPlainText("\n".join(session.agent_logs))

        self._select_combo_data(self.llm_picker, session.llm_profile_id)
        self._select_combo_data(self.browser_picker, session.browser_profile_id)

    def on_agent_log_toggled(self, checked: bool) -> None:
        self.agent_log.setVisible(checked)

    def set_busy(self, busy: bool) -> None:
        self.is_busy = busy
        self.send_btn.setEnabled(not busy)
        self.stop_btn.setEnabled(busy)
        self.save_limits_btn.setEnabled(not busy)
        state = "执行中" if busy else "空闲"
        self.status_label.setText(f"状态：{state}")
        self.status_label.setObjectName("StatusBusy" if busy else "StatusIdle")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def on_send_task(self) -> None:
        if self.is_busy:
            QMessageBox.information(self, "提示", "当前有任务在执行，请稍候")
            return

        if not self.current_session_id:
            QMessageBox.warning(self, "提示", "请先创建会话")
            return

        task = self.task_input.toPlainText().strip()
        if not task:
            QMessageBox.warning(self, "提示", "请输入任务指令")
            return

        session = self.sessions[self.current_session_id]
        llm = self.config.get_llm_profile(session.llm_profile_id)
        browser = self.config.get_browser_profile(session.browser_profile_id)

        if not llm.api_key.strip():
            QMessageBox.warning(self, "提示", "当前模型缺少 API Key，请在配置中心保存")
            return

        markdown_path = self.markdown_output_edit.text().strip()
        if not markdown_path:
            markdown_path = str(Path(self.config.default_markdown_output_dir) / "latest_result.md")

        self.append_log(f"[你] {task}")
        self.task_input.clear()
        self.set_busy(True)

        request = TaskRequest(
            task=task,
            llm_profile=llm,
            browser_profile=browser,
            max_steps=self.config.max_steps,
            max_actions_per_step=self.config.max_actions_per_step,
            max_failures=self.config.max_failures,
            markdown_output_path=markdown_path,
        )
        self.runtime.submit_task(request)

    def on_stop_task(self) -> None:
        if not self.is_busy:
            QMessageBox.information(self, "提示", "当前没有正在执行的任务")
            return
        self.append_log("[你] 请求停止当前任务")
        self.runtime.request_stop_task()

    def on_clear_session_logs(self) -> None:
        if not self.current_session_id or self.current_session_id not in self.sessions:
            return
        session = self.sessions[self.current_session_id]
        session.chat_logs.clear()
        session.agent_logs.clear()
        self.chat_log.clear()
        self.agent_log.clear()

    def on_runtime_log(self, text: str) -> None:
        self.append_agent_log(text)
        # Only mirror high-level runtime lines to chat panel
        if "[Runtime]" in text or "Task finished" in text:
            self.append_log(f"[系统] {text}")

    def on_worker_error(self, err: str) -> None:
        self.append_log(f"[系统] 任务异常：{err}")
        self.set_busy(False)

    def on_worker_result(self, result: dict) -> None:
        usage = result.get("usage", {})
        self.append_log(
            "[系统] Token 统计: "
            f"calls={usage.get('entry_count', 0)}, "
            f"prompt={usage.get('prompt_tokens', 0)}, "
            f"completion={usage.get('completion_tokens', 0)}, "
            f"total={usage.get('total_tokens', 0)}"
        )

        if result.get("success"):
            self.append_log("[系统] 任务执行成功")
        else:
            errors = result.get("errors", [])
            if errors:
                self.append_log(f"[系统] 任务失败，最近错误：{errors[-1]}")
            else:
                self.append_log("[系统] 任务未成功完成")

        markdown_path = result.get("markdown_path", "")
        if markdown_path:
            self.append_log(f"[系统] 已写入 Markdown 结果：{markdown_path}")

        self.set_busy(False)

    def on_save_limits(self) -> None:
        self.config.max_steps = self.max_steps_spin.value()
        self.config.max_actions_per_step = self.max_actions_spin.value()
        self.config.max_failures = self.max_failures_spin.value()
        self.config.default_markdown_output_dir = self.default_output_dir_edit.text().strip() or "outputs"
        save_config(self.config)
        self.append_log("[系统] 执行参数已保存")

    def on_llm_picker_changed(self, index: int) -> None:
        if index < 0 or not self.current_session_id:
            return
        profile_id = self.llm_picker.itemData(index)
        if not profile_id:
            return
        self.sessions[self.current_session_id].llm_profile_id = profile_id

    def on_browser_picker_changed(self, index: int) -> None:
        if index < 0 or not self.current_session_id:
            return
        profile_id = self.browser_picker.itemData(index)
        if not profile_id:
            return
        self.sessions[self.current_session_id].browser_profile_id = profile_id

    def on_llm_config_combo_changed(self, index: int) -> None:
        if index < 0:
            return
        profile_id = self.llm_config_combo.itemData(index)
        if not profile_id:
            return
        profile = self.config.get_llm_profile(profile_id)
        self.llm_name_edit.setText(profile.name)
        self.model_edit.setText(profile.model)
        self.base_url_edit.setText(profile.base_url)
        self.api_key_edit.setText(profile.api_key)
        self.temperature_spin.setValue(profile.temperature)

    def on_browser_config_combo_changed(self, index: int) -> None:
        if index < 0:
            return
        profile_id = self.browser_config_combo.itemData(index)
        if not profile_id:
            return
        profile = self.config.get_browser_profile(profile_id)
        self.browser_name_edit.setText(profile.name)
        self.profile_dir_edit.setText(profile.profile_dir)
        self.headless_check.setChecked(profile.headless)

    def on_new_llm_profile(self) -> None:
        new_profile = LLMProfile(
            profile_id=self.config.next_llm_profile_id(),
            name=f"模型 {len(self.config.llm_profiles) + 1}",
            model="qwen3.5-plus",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key="",
            temperature=0.0,
        )
        self.config.llm_profiles.append(new_profile)
        self._refresh_profile_combos()
        self._select_combo_data(self.llm_config_combo, new_profile.profile_id)
        self.on_llm_config_combo_changed(self.llm_config_combo.currentIndex())
        save_config(self.config)
        self.append_log(f"[系统] 已新增模型配置：{new_profile.name}")

    def on_save_llm_profile(self) -> None:
        index = self.llm_config_combo.currentIndex()
        if index < 0:
            return
        profile_id = self.llm_config_combo.itemData(index)
        for i, profile in enumerate(self.config.llm_profiles):
            if profile.profile_id == profile_id:
                self.config.llm_profiles[i] = replace(
                    profile,
                    name=self.llm_name_edit.text().strip() or profile.name,
                    model=self.model_edit.text().strip() or profile.model,
                    base_url=self.base_url_edit.text().strip() or profile.base_url,
                    api_key=self.api_key_edit.text().strip(),
                    temperature=self.temperature_spin.value(),
                )
                break
        save_config(self.config)
        self._refresh_profile_combos()
        self._select_combo_data(self.llm_picker, profile_id)
        self._select_combo_data(self.llm_config_combo, profile_id)
        self.append_log("[系统] 模型配置已保存")

    def on_delete_llm_profile(self) -> None:
        if len(self.config.llm_profiles) <= 1:
            QMessageBox.warning(self, "提示", "至少保留 1 个模型配置，无法删除")
            return

        index = self.llm_config_combo.currentIndex()
        if index < 0:
            return

        profile_id = self.llm_config_combo.itemData(index)
        profile = self.config.get_llm_profile(profile_id)
        in_use = sum(1 for session in self.sessions.values() if session.llm_profile_id == profile_id)

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确认删除模型配置『{profile.name}』吗？\n"
            f"当前有 {in_use} 个会话正在使用该配置，删除后会自动切换到其他模型。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.config.llm_profiles = [item for item in self.config.llm_profiles if item.profile_id != profile_id]
        fallback_id = self.config.llm_profiles[0].profile_id
        self._rebind_sessions_llm(profile_id, fallback_id)
        save_config(self.config)

        self._refresh_profile_combos()
        self._select_combo_data(self.llm_picker, fallback_id)
        self._select_combo_data(self.llm_config_combo, fallback_id)
        self.append_log(f"[系统] 已删除模型配置：{profile.name}")

    def on_new_browser_profile(self) -> None:
        new_profile = BrowserProfile(
            profile_id=self.config.next_browser_profile_id(),
            name=f"浏览器 {len(self.config.browser_profiles) + 1}",
            profile_dir=f".browser_profile_{len(self.config.browser_profiles) + 1}",
            headless=False,
        )
        self.config.browser_profiles.append(new_profile)
        self._refresh_profile_combos()
        self._select_combo_data(self.browser_config_combo, new_profile.profile_id)
        self.on_browser_config_combo_changed(self.browser_config_combo.currentIndex())
        save_config(self.config)
        self.append_log(f"[系统] 已新增浏览器配置：{new_profile.name}")

    def on_save_browser_profile(self) -> None:
        index = self.browser_config_combo.currentIndex()
        if index < 0:
            return
        profile_id = self.browser_config_combo.itemData(index)
        for i, profile in enumerate(self.config.browser_profiles):
            if profile.profile_id == profile_id:
                profile_dir = self.profile_dir_edit.text().strip() or profile.profile_dir
                self.config.browser_profiles[i] = replace(
                    profile,
                    name=self.browser_name_edit.text().strip() or profile.name,
                    profile_dir=profile_dir,
                    headless=self.headless_check.isChecked(),
                )
                break
        save_config(self.config)
        self._refresh_profile_combos()
        self._select_combo_data(self.browser_picker, profile_id)
        self._select_combo_data(self.browser_config_combo, profile_id)
        self.append_log("[系统] 浏览器配置已保存")

    def on_delete_browser_profile(self) -> None:
        if len(self.config.browser_profiles) <= 1:
            QMessageBox.warning(self, "提示", "至少保留 1 个浏览器配置，无法删除")
            return

        index = self.browser_config_combo.currentIndex()
        if index < 0:
            return

        profile_id = self.browser_config_combo.itemData(index)
        profile = self.config.get_browser_profile(profile_id)
        in_use = sum(1 for session in self.sessions.values() if session.browser_profile_id == profile_id)

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确认删除浏览器配置『{profile.name}』吗？\n"
            f"当前有 {in_use} 个会话正在使用该配置，删除后会自动切换到其他浏览器配置。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.config.browser_profiles = [
            item for item in self.config.browser_profiles if item.profile_id != profile_id
        ]
        fallback_id = self.config.browser_profiles[0].profile_id
        self._rebind_sessions_browser(profile_id, fallback_id)
        save_config(self.config)

        self._refresh_profile_combos()
        self._select_combo_data(self.browser_picker, fallback_id)
        self._select_combo_data(self.browser_config_combo, fallback_id)
        self.append_log(f"[系统] 已删除浏览器配置：{profile.name}")

    def _refresh_profile_combos(self) -> None:
        current_llm_pick = self._current_combo_data(self.llm_picker)
        current_llm_cfg = self._current_combo_data(self.llm_config_combo)
        current_browser_pick = self._current_combo_data(self.browser_picker)
        current_browser_cfg = self._current_combo_data(self.browser_config_combo)

        self.llm_picker.clear()
        self.llm_config_combo.clear()
        for profile in self.config.llm_profiles:
            label = f"{profile.name} ({profile.model})"
            self.llm_picker.addItem(label, profile.profile_id)
            self.llm_config_combo.addItem(label, profile.profile_id)

        self.browser_picker.clear()
        self.browser_config_combo.clear()
        for profile in self.config.browser_profiles:
            mode = "Headless" if profile.headless else "Visible"
            label = f"{profile.name} ({mode})"
            self.browser_picker.addItem(label, profile.profile_id)
            self.browser_config_combo.addItem(label, profile.profile_id)

        self._select_combo_data(self.llm_picker, current_llm_pick or self.config.llm_profiles[0].profile_id)
        self._select_combo_data(self.llm_config_combo, current_llm_cfg or self.config.llm_profiles[0].profile_id)
        self._select_combo_data(
            self.browser_picker,
            current_browser_pick or self.config.browser_profiles[0].profile_id,
        )
        self._select_combo_data(
            self.browser_config_combo,
            current_browser_cfg or self.config.browser_profiles[0].profile_id,
        )

        self.on_llm_config_combo_changed(self.llm_config_combo.currentIndex())
        self.on_browser_config_combo_changed(self.browser_config_combo.currentIndex())

    @staticmethod
    def _select_combo_data(combo: QComboBox, expected_data: str) -> None:
        for idx in range(combo.count()):
            if combo.itemData(idx) == expected_data:
                combo.setCurrentIndex(idx)
                return

    @staticmethod
    def _current_combo_data(combo: QComboBox) -> str:
        idx = combo.currentIndex()
        if idx < 0:
            return ""
        data = combo.itemData(idx)
        return str(data) if data else ""

    def _rebind_sessions_llm(self, deleted_id: str, fallback_id: str) -> None:
        for session in self.sessions.values():
            if session.llm_profile_id == deleted_id:
                session.llm_profile_id = fallback_id

    def _rebind_sessions_browser(self, deleted_id: str, fallback_id: str) -> None:
        for session in self.sessions.values():
            if session.browser_profile_id == deleted_id:
                session.browser_profile_id = fallback_id

    def closeEvent(self, event: QCloseEvent) -> None:
        try:
            self.runtime.shutdown()
            self.runtime.wait(6000)
        finally:
            super().closeEvent(event)
