def get_app_style(theme: str = "light") -> str:
    if theme == "dark":
        bg_main = "#1e1e1e"
        bg_content = "#252526"
        bg_sidebar = "#333333"
        fg_main = "#cccccc"
        fg_title = "#ffffff"
        fg_muted = "#888888"
        border_color = "#454545"
        input_bg = "#3c3c3c"
        input_fg = "#cccccc"
        btn_bg = "#4d4d4d"
        btn_fg = "#ffffff"
        nav_btn_hover = "rgba(255, 255, 255, 0.1)"
        nav_btn_checked = "rgba(255, 255, 255, 0.2)"
        status_idle = "#4ec9b0"
        status_busy = "#ce9178"
        accent_color = "#007acc"
    else:
        bg_main = "#f0f2f5"
        bg_content = "#ffffff"
        bg_sidebar = "#1d2635"
        fg_main = "#333333"
        fg_title = "#1a1a1a"
        fg_muted = "#65676b"
        border_color = "#dddfe2"
        input_bg = "#f5f6f7"
        input_fg = "#1c1e21"
        btn_bg = "#e4e6eb"
        btn_fg = "#050505"
        nav_btn_hover = "rgba(255, 255, 255, 0.1)"
        nav_btn_checked = "rgba(255, 255, 255, 0.2)"
        status_idle = "#2e5f3d"
        status_busy = "#8a4c1d"
        accent_color = "#1877f2"

    chevron_svg_base64 = "PHN2ZyB4bWxucz0naHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmcnIHZpZXdCb3g9JzAgMCAyNCAyNCcgZmlsbD0nbm9uZScgc3Ryb2tlPSdDT0xPUl9QTEFDRUhPTERFUicgc3Ryb2tlLXdpZHRoPSczJyBzdHJva2UtbGluZWNhcD0ncm91bmQnIHN0cm9rZS1saW5lam9pbj0ncm91bmQnPjxwYXRoIGQ9J002IDlsNiA2IDYtNicvPjwvc3ZnPg=="
    chevron_url = f"url(\"data:image/svg+xml;base64,{chevron_svg_base64.replace('COLOR_PLACEHOLDER', fg_muted)}\")"

    return f"""
    QMainWindow {{
        background: {bg_main};
    }}
    QWidget {{
        color: {fg_main};
        font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif;
    }}
    QFrame#Sidebar QPushButton, QFrame#ContentPanel QLabel, QFrame#ContentPanel QAbstractButton, QFrame#ContentPanel QLineEdit, QFrame#ContentPanel QTextEdit, QFrame#ContentPanel QComboBox, QFrame#ContentPanel QSpinBox, QFrame#ContentPanel QDoubleSpinBox {{
        font-size: 10pt;
    }}
    QFrame#Sidebar {{
        background: {bg_sidebar};
        border-right: none;
    }}
    QFrame#ContentPanel {{
        background: {bg_content};
        border-top-left-radius: 20px;
        border-bottom-left-radius: 20px;
    }}
    QLabel#BrandTitle {{
        color: #ffffff;
        font-size: 18pt;
        font-weight: 800;
        margin-bottom: 5px;
    }}
    QLabel#BrandSub {{
        color: rgba(255, 255, 255, 0.7);
        font-size: 9pt;
    }}
    QPushButton {{
        background: {btn_bg};
        color: {btn_fg};
        border: none;
        border-radius: 8px;
        padding: 10px 16px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background: {accent_color};
        color: #ffffff;
    }}
    QPushButton#NavButton {{
        text-align: left;
        background: transparent;
        color: rgba(255, 255, 255, 0.8);
        border-radius: 10px;
        padding: 12px 15px;
        font-size: 11pt;
        font-weight: 500;
    }}
    QPushButton#NavButton:hover {{
        background: {nav_btn_hover};
        color: #ffffff;
    }}
    QPushButton#NavButton:checked {{
        background: {nav_btn_checked};
        color: #ffffff;
        font-weight: 700;
    }}
    QListWidget#SessionList {{
        background: transparent;
        border: none;
        outline: none;
        margin-top: 10px;
    }}
    QListWidget#SessionList::item {{
        background: transparent;
        color: rgba(255, 255, 255, 0.7);
        border-radius: 8px;
        margin: 2px 8px;
        padding: 0px;
    }}
    QListWidget#SessionList::item:hover {{
        background: {nav_btn_hover};
    }}
    QListWidget#SessionList::item:selected {{
        background: {nav_btn_checked};
        color: #ffffff;
    }}
    QWidget#SessionItemWidget {{
        background: transparent;
    }}
    QLabel#SessionTitle {{
        color: rgba(255, 255, 255, 0.85);
        font-size: 10pt;
        background: transparent;
        padding: 0px;
        margin: 0px;
    }}
    QLineEdit#SessionEdit {{
        background: rgba(255, 255, 255, 0.1);
        color: #ffffff;
        border: 1px solid {accent_color};
        border-radius: 4px;
        padding: 0px 5px;
        font-size: 10pt;
    }}
    QPushButton#SessionActionBtn {{
        background: transparent;
        border: none;
        padding: 4px;
        border-radius: 4px;
        color: rgba(255, 255, 255, 0.6);
    }}
    QPushButton#SessionActionBtn:hover {{
        background: rgba(255, 255, 255, 0.15);
        color: #ffffff;
    }}
    QPushButton#ThemeBtn {{
        background: rgba(255, 255, 255, 0.05);
        color: rgba(255, 255, 255, 0.6);
        font-size: 9pt;
        padding: 8px;
    }}
    QPushButton#ThemeBtn:hover {{
        background: rgba(255, 255, 255, 0.1);
        color: #ffffff;
    }}
    QTextEdit, QPlainTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {input_bg};
        color: {input_fg};
        border: 1px solid {border_color};
        border-radius: 8px;
        padding: 10px;
        selection-background-color: {accent_color};
    }}
    QTextEdit:focus, QPlainTextEdit:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border: 2px solid {accent_color};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 30px;
        border: none;
    }}
    QComboBox::down-arrow {{
        image: {chevron_url};
        width: 12px;
        height: 12px;
    }}
    QComboBox QAbstractItemView {{
        background: {bg_content};
        color: {input_fg};
        border: 1px solid {border_color};
        selection-background-color: {accent_color};
        selection-color: #ffffff;
        outline: none;
        border-radius: 8px;
    }}
    QLabel#PageTitle {{
        font-size: 16pt;
        font-weight: 800;
        color: {fg_title};
    }}
    QLabel#Muted {{
        color: {fg_muted};
        font-size: 9pt;
    }}
    QGroupBox {{
        border: 1px solid {border_color};
        border-radius: 12px;
        margin-top: 20px;
        padding-top: 20px;
        background: transparent;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 15px;
        padding: 0 8px;
        color: {fg_title};
        font-weight: 700;
        font-size: 10pt;
    }}
    QLabel#StatusIdle {{
        color: {status_idle};
        font-weight: bold;
    }}
    QLabel#StatusBusy {{
        color: {status_busy};
        font-weight: bold;
    }}
    QScrollBar:vertical {{
        border: none;
        background: transparent;
        width: 14px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {border_color};
        min-height: 40px;
        border-radius: 5px;
        border: 4px solid transparent;
        background-clip: content;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {fg_muted};
        border: 3px solid transparent;
        background-clip: content;
    }}
    QScrollBar::handle:vertical:pressed {{
        background: {accent_color};
        border: 3px solid transparent;
        background-clip: content;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        border: none;
        background: none;
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}
    QScrollArea, QScrollArea > QWidget > QWidget {{
        background: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background: {bg_content};
    }}
    QMessageBox {{
        background-color: {bg_content};
    }}
    QMessageBox QLabel {{
        color: {fg_main};
    }}
    QMessageBox QPushButton {{
        min-width: 80px;
    }}
    """
