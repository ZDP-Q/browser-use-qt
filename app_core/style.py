APP_STYLE = """
QMainWindow {
    background: #f4f1eb;
}
QWidget {
    color: #1f2430;
    font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC";
}
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1d2635, stop:1 #222f44);
    border-right: 1px solid #36455f;
}
QFrame#ContentPanel {
    background: #f9f6f1;
}
QLabel#BrandTitle {
    color: #f7f4ec;
    font-size: 24px;
    font-weight: 800;
}
QLabel#BrandSub {
    color: #d3dae8;
}
QPushButton {
    background: #e6dcc9;
    color: #2c2a25;
    border: 1px solid #cdbf9f;
    border-radius: 10px;
    padding: 8px 12px;
}
QPushButton:hover {
    background: #ebdfc8;
}
QPushButton:pressed {
    background: #dbc9a5;
}
QPushButton#NavButton {
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    color: #edf2ff;
    border-radius: 10px;
    padding: 10px 12px;
}
QPushButton#NavButton:checked {
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.22);
}
QTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: #fffdf7;
    color: #262520;
    border: 1px solid #d8cdb7;
    border-radius: 10px;
    padding: 8px;
    selection-background-color: #8da4d4;
}
QComboBox QAbstractItemView {
    background: #fffdf7;
    border: 1px solid #d8cdb7;
    selection-background-color: #dfd2b8;
}
QLabel#PageTitle {
    font-size: 22px;
    font-weight: 800;
    color: #2f2618;
}
QLabel#Muted {
    color: #6b6f79;
}
QGroupBox {
    border: 1px solid #d5c8af;
    border-radius: 10px;
    margin-top: 12px;
    padding-top: 10px;
    background: #fdfbf4;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    color: #4a3e28;
    font-weight: 700;
}
QLabel#StatusIdle {
    color: #2e5f3d;
}
QLabel#StatusBusy {
    color: #8a4c1d;
}
"""
