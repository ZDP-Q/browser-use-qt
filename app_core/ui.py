from __future__ import annotations

import uuid
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QEvent, QSize
from PySide6.QtGui import QCloseEvent, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .config_store import save_config
from .models import AppConfig, BrowserProfile, LLMProfile, SessionData
from .runtime import AgentRuntime, TaskRequest
from .style import get_app_style


class NoWheelSpinBox(QSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
    def wheelEvent(self, event) -> None:
        event.ignore()

class NoWheelDoubleSpinBox(QDoubleSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
    def wheelEvent(self, event) -> None:
        event.ignore()

class NoWheelComboBox(QComboBox):
    def wheelEvent(self, event) -> None:
        event.ignore()

class SessionItemWidget(QWidget):
    rename_requested = Signal(str, str)
    delete_requested = Signal(str)

    def __init__(self, session_id: str, title: str):
        super().__init__()
        self.session_id = session_id
        self.setObjectName("SessionItemWidget")
        self.setFixedHeight(44)
        self._setup_ui(title)

    def _setup_ui(self, title: str):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 8, 0)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignVCenter) # Force vertical centering for the whole layout

        self.title_label = QLabel(title)
        self.title_label.setObjectName("SessionTitle")
        self.title_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        # Use minimum height to ensure it doesn't collapse
        self.title_label.setMinimumHeight(30)
        layout.addWidget(self.title_label, 1)

        self.edit_field = QLineEdit(title)
        self.edit_field.setObjectName("SessionEdit")
        self.edit_field.setMinimumHeight(30)
        self.edit_field.hide()
        layout.addWidget(self.edit_field, 1)

        self.actions_container = QWidget()
        self.actions_container.setFixedWidth(64)
        actions_layout = QHBoxLayout(self.actions_container)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(4)

        self.btn_rename = QPushButton("✎")
        self.btn_rename.setObjectName("SessionActionBtn")
        self.btn_rename.setFixedSize(26, 26)
        
        self.btn_delete = QPushButton("🗑")
        self.btn_delete.setObjectName("SessionActionBtn")
        self.btn_delete.setFixedSize(26, 26)

        actions_layout.addWidget(self.btn_rename)
        actions_layout.addWidget(self.btn_delete)
        layout.addWidget(self.actions_container)

        self.btn_rename.clicked.connect(self.start_rename)
        self.btn_delete.clicked.connect(lambda: self.delete_requested.emit(self.session_id))
        self.edit_field.returnPressed.connect(self.finish_rename)
        self.edit_field.installEventFilter(self)

    def start_rename(self):
        self.title_label.hide()
        self.actions_container.hide()
        self.edit_field.show()
        self.edit_field.setFocus()
        self.edit_field.selectAll()

    def finish_rename(self):
        new_name = self.edit_field.text().strip()
        if new_name:
            self.title_label.setText(new_name)
            self.rename_requested.emit(self.session_id, new_name)
        self.edit_field.hide()
        self.title_label.show()
        self.actions_container.show()

    def eventFilter(self, obj, event):
        if obj == self.edit_field and event.type() == QEvent.FocusOut:
            self.finish_rename()
        return super().eventFilter(obj, event)

class ChatPage(QWidget):
    task_submitted = Signal(str, str, str, str)
    task_stopped = Signal(str)

    def __init__(self, session_data: SessionData, config: AppConfig):
        super().__init__()
        self.session_data = session_data
        self.config = config
        self.is_busy = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(0, 0, 0, 0)

        title_row = QHBoxLayout()
        self.title_label = QLabel(self.session_data.title)
        self.title_label.setObjectName("PageTitle")
        title_row.addWidget(self.title_label)
        title_row.addStretch()
        layout.addLayout(title_row)

        runtime_row = QHBoxLayout()
        self.llm_picker = NoWheelComboBox()
        self.browser_picker = NoWheelComboBox()
        runtime_row.addWidget(QLabel("模型"))
        runtime_row.addWidget(self.llm_picker, 1)
        runtime_row.addWidget(QLabel("浏览器"))
        runtime_row.addWidget(self.browser_picker, 1)
        layout.addLayout(runtime_row)

        self.chat_log = QPlainTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_log.setPlaceholderText("执行摘要与实时日志...")
        layout.addWidget(self.chat_log, 1)

        self.task_input = QPlainTextEdit()
        self.task_input.setFixedHeight(100)
        self.task_input.setPlaceholderText("输入任务指令...")
        layout.addWidget(self.task_input)

        btn_row = QHBoxLayout()
        self.send_btn = QPushButton("发送任务")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.clear_btn = QPushButton("清空日志")
        btn_row.addWidget(self.send_btn, 2)
        btn_row.addWidget(self.stop_btn, 1)
        btn_row.addWidget(self.clear_btn, 1)
        layout.addLayout(btn_row)

        self.status_label = QLabel("状态：空闲")
        self.status_label.setObjectName("StatusIdle")
        layout.addWidget(self.status_label)

        self.send_btn.clicked.connect(self._on_send)
        self.stop_btn.clicked.connect(self._on_stop)
        self.clear_btn.clicked.connect(self._on_clear)
        self.llm_picker.currentIndexChanged.connect(self._update_session_config)
        self.browser_picker.currentIndexChanged.connect(self._update_session_config)

        self.refresh_profiles()
        self._reload_logs()

    def refresh_profiles(self):
        self.llm_picker.clear()
        for p in self.config.llm_profiles:
            self.llm_picker.addItem(f"{p.name} ({p.model})", p.profile_id)
        self.browser_picker.clear()
        for p in self.config.browser_profiles:
            self.browser_picker.addItem(p.name, p.profile_id)
        self._select_combo(self.llm_picker, self.session_data.llm_profile_id)
        self._select_combo(self.browser_picker, self.session_data.browser_profile_id)

    def _select_combo(self, combo: QComboBox, data: str):
        for i in range(combo.count()):
            if combo.itemData(i) == data:
                combo.setCurrentIndex(i)
                return

    def _update_session_config(self):
        self.session_data.llm_profile_id = self.llm_picker.currentData()
        self.session_data.browser_profile_id = self.browser_picker.currentData()

    def _on_send(self):
        task = self.task_input.toPlainText().strip()
        if not task: return
        llm_id = self.llm_picker.currentData()
        browser_id = self.browser_picker.currentData()
        self.append_log(f"[你] {task}")
        self.task_input.clear()
        self.task_submitted.emit(self.session_id_from_data(), task, llm_id, browser_id)

    def session_id_from_data(self): return self.session_data.session_id

    def _on_stop(self): self.task_stopped.emit(self.session_id_from_data())

    def _on_clear(self):
        self.session_data.chat_logs.clear()
        self.session_data.agent_logs.clear()
        self.chat_log.clear()

    def _reload_logs(self):
        self.chat_log.setPlainText("\n".join(self.session_data.chat_logs + self.session_data.agent_logs))

    def set_busy(self, busy: bool):
        self.is_busy = busy
        self.send_btn.setEnabled(not busy)
        self.stop_btn.setEnabled(busy)
        self.status_label.setText(f"状态：{'执行中' if busy else '空闲'}")
        self.status_label.setObjectName("StatusBusy" if busy else "StatusIdle")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def append_log(self, text: str):
        self.session_data.chat_logs.append(text)
        self.chat_log.appendPlainText(text)

    def append_agent_log(self, text: str):
        formatted = f"  > {text}"
        self.session_data.agent_logs.append(formatted)
        self.chat_log.appendPlainText(formatted)

class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig):
        super().__init__()
        self.setWindowTitle("Task Forge - AI Studio")
        self.resize(1400, 900)
        self.config = config.ensure_valid()
        self.setStyleSheet(get_app_style(self.config.theme))

        self.runtime = AgentRuntime()
        self.runtime.log_signal.connect(self.on_runtime_log)
        self.runtime.result_signal.connect(self.on_runtime_result)
        self.runtime.error_signal.connect(self.on_runtime_error)
        self.runtime.start()

        self.chat_pages: dict[str, ChatPage] = {}
        self._setup_ui()
        self._create_initial_session()

    def _setup_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(280)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(15, 25, 15, 15)
        sidebar_layout.setSpacing(10)

        brand = QLabel("Task Forge")
        brand.setObjectName("BrandTitle")
        sidebar_layout.addWidget(brand)

        self.new_chat_btn = QPushButton("+ 新建会话")
        self.new_chat_btn.setObjectName("NavButton")
        sidebar_layout.addWidget(self.new_chat_btn)

        self.session_list = QListWidget()
        self.session_list.setObjectName("SessionList")
        self.session_list.setFrameShape(QFrame.NoFrame)
        self.session_list.setSpacing(4)
        sidebar_layout.addWidget(self.session_list)

        sidebar_layout.addStretch()
        self.settings_nav_btn = QPushButton("⚙️ 系统设置")
        self.settings_nav_btn.setObjectName("NavButton")
        sidebar_layout.addWidget(self.settings_nav_btn)

        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("ThemeBtn")
        self._update_theme_btn_text()
        sidebar_layout.addWidget(self.theme_btn)

        content_panel = QFrame()
        content_panel.setObjectName("ContentPanel")
        self.content_layout = QVBoxLayout(content_panel)
        self.content_layout.setContentsMargins(30, 30, 30, 30)

        self.stack = QStackedWidget()
        self.content_layout.addWidget(self.stack)

        self._build_settings_page()
        self.stack.addWidget(self.settings_page)

        main_layout.addWidget(sidebar)
        main_layout.addWidget(content_panel, 1)

        self.new_chat_btn.clicked.connect(self._create_new_session_ui)
        self.session_list.currentRowChanged.connect(self._on_session_selection_changed)
        self.session_list.itemClicked.connect(self._on_session_item_clicked) # Added
        self.settings_nav_btn.clicked.connect(self.show_settings_page)
        self.theme_btn.clicked.connect(self.toggle_theme)

    def _create_initial_session(self):
        if not self.chat_pages:
            self._create_new_session_ui()

    def _create_new_session_ui(self):
        session_id = str(uuid.uuid4())[:8]
        data = SessionData(
            session_id=session_id,
            title=f"新会话 {len(self.chat_pages) + 1}",
            llm_profile_id=self.config.llm_profiles[0].profile_id,
            browser_profile_id=self.config.browser_profiles[0].profile_id
        )
        page = ChatPage(data, self.config)
        page.task_submitted.connect(self.on_task_submitted)
        page.task_stopped.connect(self.on_task_stopped)
        self.chat_pages[session_id] = page
        self.stack.addWidget(page)
        
        item = QListWidgetItem()
        item.setSizeHint(QSize(0, 44))
        item.setData(Qt.UserRole, session_id)
        
        widget = SessionItemWidget(session_id, data.title)
        widget.rename_requested.connect(self.on_session_renamed)
        widget.delete_requested.connect(self.on_session_deleted)
        
        self.session_list.addItem(item)
        self.session_list.setItemWidget(item, widget)
        self.session_list.setCurrentItem(item)

    def on_session_renamed(self, sid, new_name):
        if sid in self.chat_pages:
            self.chat_pages[sid].session_data.title = new_name
            self.chat_pages[sid].title_label.setText(new_name)

    def on_session_deleted(self, sid):
        if self.session_list.count() <= 1:
            QMessageBox.information(self, "提示", "至少保留一个会话")
            return
        res = QMessageBox.question(self, "确认删除", "确定要删除此会话吗？")
        if res == QMessageBox.Yes:
            page = self.chat_pages.pop(sid)
            self.stack.removeWidget(page)
            for i in range(self.session_list.count()):
                item = self.session_list.item(i)
                if item.data(Qt.UserRole) == sid:
                    self.session_list.takeItem(i)
                    break
            page.deleteLater()

    def _on_session_selection_changed(self, row: int):
        if row < 0: return
        item = self.session_list.item(row)
        self._switch_to_session(item)

    def _on_session_item_clicked(self, item: QListWidgetItem):
        self._switch_to_session(item)

    def _switch_to_session(self, item: QListWidgetItem):
        session_id = item.data(Qt.UserRole)
        page = self.chat_pages.get(session_id)
        if page:
            self.stack.setCurrentWidget(page)
            # Ensure the session list visually reflects selection
            self.session_list.setCurrentItem(item)

    def on_task_submitted(self, sid, task, llm_id, browser_id):
        llm = self.config.get_llm_profile(llm_id)
        browser = self.config.get_browser_profile(browser_id)
        req = TaskRequest(sid, task, llm, browser, self.config.max_steps, self.config.max_actions_per_step, self.config.max_failures)
        self.chat_pages[sid].set_busy(True)
        self.runtime.submit_task(req)

    def on_task_stopped(self, sid):
        self.runtime.request_stop_task(sid)

    def on_runtime_log(self, sid, text):
        if sid in self.chat_pages:
            page = self.chat_pages[sid]
            # Store in internal data model
            page.session_data.agent_logs.append(text)
            
            # Display logic: Only show Step and start/finish messages in the main UI log
            # formatted as [系统] ...
            if "Task started" in text or "Step" in text or "Task finished" in text:
                page.append_log(f"[系统] {text}")
            # If you want to keep other logs hidden or shown differently, 
            # you can add them here. For now, we only show the requested 'Step' format.

    def on_runtime_result(self, sid, result):
        if sid in self.chat_pages:
            p = self.chat_pages[sid]
            p.set_busy(False)
            p.append_log(f"[系统] 任务完成。Token: {result.get('usage',{}).get('total_tokens',0)}")

    def on_runtime_error(self, sid, err):
        if sid in self.chat_pages:
            self.chat_pages[sid].set_busy(False)
            self.chat_pages[sid].append_log(f"[错误] {err}")

    def show_settings_page(self):
        self.stack.setCurrentWidget(self.settings_page)
        # We don't clearSelection anymore to avoid logic gaps, 
        # instead we just rely on visual stack switching.

    def _build_settings_page(self):
        self.settings_page = QWidget()
        outer = QVBoxLayout(self.settings_page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 20, 0)
        layout.setSpacing(20)
        scroll.setWidget(content)

        title = QLabel("系统设置")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        layout.addWidget(QLabel("管理全局模型、浏览器环境及运行参数"))

        # Execution Params
        limits_group = QGroupBox("运行参数")
        limits_form = QFormLayout(limits_group)
        limits_form.setSpacing(15)
        self.max_steps_spin = NoWheelSpinBox()
        self.max_steps_spin.setRange(1, 2000)
        self.max_steps_spin.setValue(self.config.max_steps)
        self.max_actions_spin = NoWheelSpinBox()
        self.max_actions_spin.setRange(1, 20)
        self.max_actions_spin.setValue(self.config.max_actions_per_step)
        self.max_failures_spin = NoWheelSpinBox()
        self.max_failures_spin.setRange(1, 50)
        self.max_failures_spin.setValue(self.config.max_failures)
        self.save_limits_btn = QPushButton("保存运行参数")
        limits_form.addRow("最大步数 (Max Steps)", self.max_steps_spin)
        limits_form.addRow("每步最大动作数", self.max_actions_spin)
        limits_form.addRow("最大重试失败数", self.max_failures_spin)
        limits_form.addRow("", self.save_limits_btn)
        layout.addWidget(limits_group)

        llm_group = QGroupBox("大模型配置 (LLM)")
        llm_form = QFormLayout(llm_group)
        llm_form.setSpacing(15)
        self.llm_config_combo = NoWheelComboBox()
        self.provider_combo = NoWheelComboBox()
        self.provider_combo.addItem("OpenAI (Compatible)", "openai")
        self.provider_combo.addItem("Google Gemini", "google")
        
        self.llm_name_edit = QLineEdit()
        self.model_edit = QLineEdit()
        self.base_url_edit = QLineEdit()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.temperature_spin = NoWheelDoubleSpinBox()
        self.temperature_spin.setRange(0.0, 2.0)
        self.save_llm_btn = QPushButton("保存当前模型")
        self.new_llm_btn = QPushButton("新建模型配置")
        llm_btn_row = QHBoxLayout()
        llm_btn_row.addWidget(self.new_llm_btn)
        llm_btn_row.addWidget(self.save_llm_btn)
        llm_form.addRow("选择配置", self.llm_config_combo)
        llm_form.addRow("服务商 (Provider)", self.provider_combo)
        llm_form.addRow("显示名称", self.llm_name_edit)
        llm_form.addRow("模型标识 (Model)", self.model_edit)
        llm_form.addRow("接口地址 (Base URL)", self.base_url_edit)
        llm_form.addRow("密钥 (API Key)", self.api_key_edit)
        llm_form.addRow("温度 (Temperature)", self.temperature_spin)
        llm_form.addRow("", llm_btn_row)
        layout.addWidget(llm_group)

        # Browser Profiles
        br_group = QGroupBox("浏览器环境")
        br_form = QFormLayout(br_group)
        br_form.setSpacing(15)
        self.browser_config_combo = NoWheelComboBox()
        self.browser_name_edit = QLineEdit()
        self.profile_dir_edit = QLineEdit()
        self.headless_check = QCheckBox("无头模式 (Headless)")
        self.save_browser_btn = QPushButton("保存当前浏览器")
        self.new_browser_btn = QPushButton("新建浏览器环境")
        br_btn_row = QHBoxLayout()
        br_btn_row.addWidget(self.new_browser_btn)
        br_btn_row.addWidget(self.save_browser_btn)
        br_form.addRow("选择环境", self.browser_config_combo)
        br_form.addRow("环境名称", self.browser_name_edit)
        br_form.addRow("数据目录 (Profile Dir)", self.profile_dir_edit)
        br_form.addRow("运行选项", self.headless_check)
        br_form.addRow("", br_btn_row)
        layout.addWidget(br_group)

        layout.addStretch()
        self.save_limits_btn.clicked.connect(self.on_save_limits)
        self.new_llm_btn.clicked.connect(self.on_new_llm_profile)
        self.save_llm_btn.clicked.connect(self.on_save_llm_profile)
        self.new_browser_btn.clicked.connect(self.on_new_browser_profile)
        self.save_browser_btn.clicked.connect(self.on_save_browser_profile)
        self.llm_config_combo.currentIndexChanged.connect(self.on_llm_config_combo_changed)
        self.provider_combo.currentIndexChanged.connect(self.on_provider_changed)
        self.browser_config_combo.currentIndexChanged.connect(self.on_browser_config_combo_changed)
        self._refresh_profile_combos()

    def on_provider_changed(self, idx):
        provider = self.provider_combo.currentData()
        is_google = provider == "google"
        self.base_url_edit.setEnabled(not is_google)
        if is_google:
            self.base_url_edit.setPlaceholderText("Google Gemini 使用官方默认接口，无需填写")
            self.base_url_edit.clear()
        else:
            self.base_url_edit.setPlaceholderText("https://api.openai.com/v1")

    def on_save_limits(self):
        self.config.max_steps = self.max_steps_spin.value()
        self.config.max_actions_per_step = self.max_actions_spin.value()
        self.config.max_failures = self.max_failures_spin.value()
        save_config(self.config)
        QMessageBox.information(self, "提示", "参数已保存")

    def on_llm_config_combo_changed(self, idx):
        if idx < 0: return
        p = self.config.get_llm_profile(self.llm_config_combo.itemData(idx))
        self.llm_name_edit.setText(p.name)
        self.model_edit.setText(p.model)
        self.base_url_edit.setText(p.base_url)
        self.api_key_edit.setText(p.api_key)
        self.temperature_spin.setValue(p.temperature)
        
        # Select provider in combo
        for i in range(self.provider_combo.count()):
            if self.provider_combo.itemData(i) == p.provider:
                self.provider_combo.setCurrentIndex(i)
                break
        
        # Extensible UI: Hide/Show Base URL based on provider
        is_google = p.provider == "google"
        self.base_url_edit.setEnabled(not is_google)
        if is_google:
            self.base_url_edit.setPlaceholderText("Gemini 不需要 Base URL")
        else:
            self.base_url_edit.setPlaceholderText("https://api.openai.com/v1")

    def on_browser_config_combo_changed(self, idx):
        if idx < 0: return
        p = self.config.get_browser_profile(self.browser_config_combo.itemData(idx))
        self.browser_name_edit.setText(p.name)
        self.profile_dir_edit.setText(p.profile_dir)
        self.headless_check.setChecked(p.headless)

    def on_new_llm_profile(self):
        p = LLMProfile(str(uuid.uuid4())[:8], "新模型", "gpt-4o", "", "", 0.0, provider="openai")
        self.config.llm_profiles.append(p)
        self._refresh_profile_combos()
        self.llm_config_combo.setCurrentIndex(self.llm_config_combo.count() - 1)

    def on_save_llm_profile(self):
        idx = self.llm_config_combo.currentIndex()
        if idx < 0: return
        pid = self.llm_config_combo.itemData(idx)
        for i, p in enumerate(self.config.llm_profiles):
            if p.profile_id == pid:
                self.config.llm_profiles[i] = replace(
                    p, 
                    name=self.llm_name_edit.text(), 
                    model=self.model_edit.text(), 
                    base_url=self.base_url_edit.text(), 
                    api_key=self.api_key_edit.text(), 
                    temperature=self.temperature_spin.value(),
                    provider=self.provider_combo.currentData()
                )
                break
        save_config(self.config)
        self._refresh_profile_combos()
        self._refresh_all_pages()

    def on_new_browser_profile(self):
        p = BrowserProfile(str(uuid.uuid4())[:8], "新环境", f".browser_profile_{len(self.config.browser_profiles)}", False)
        self.config.browser_profiles.append(p)
        self._refresh_profile_combos()
        self.browser_config_combo.setCurrentIndex(self.browser_config_combo.count() - 1)

    def on_save_browser_profile(self):
        idx = self.browser_config_combo.currentIndex()
        if idx < 0: return
        pid = self.browser_config_combo.itemData(idx)
        for i, p in enumerate(self.config.browser_profiles):
            if p.profile_id == pid:
                self.config.browser_profiles[i] = replace(p, name=self.browser_name_edit.text(), profile_dir=self.profile_dir_edit.text(), headless=self.headless_check.isChecked())
                break
        save_config(self.config)
        self._refresh_profile_combos()
        self._refresh_all_pages()

    def _refresh_all_pages(self):
        for p in self.chat_pages.values(): p.refresh_profiles()

    def _refresh_profile_combos(self):
        self.llm_config_combo.clear()
        for p in self.config.llm_profiles: self.llm_config_combo.addItem(p.name, p.profile_id)
        self.browser_config_combo.clear()
        for p in self.config.browser_profiles: self.browser_config_combo.addItem(p.name, p.profile_id)

    def toggle_theme(self):
        self.config.theme = "dark" if self.config.theme == "light" else "light"
        save_config(self.config)
        self.setStyleSheet(get_app_style(self.config.theme))
        self._update_theme_btn_text()

    def _update_theme_btn_text(self):
        self.theme_btn.setText("🌙 深色模式" if self.config.theme == "light" else "☀️ 浅色模式")

    def closeEvent(self, event: QCloseEvent) -> None:
        # Signal the runtime to stop and close all browsers
        self.runtime.shutdown()
        # Wait for the thread to finish cleanup (max 5 seconds)
        if not self.runtime.wait(5000):
            # If still not finished, we can choose to ignore or terminate
            # For stability, we just let it proceed but having wait() 
            # usually solves the 'Destroyed while running' warning.
            pass
        super().closeEvent(event)
