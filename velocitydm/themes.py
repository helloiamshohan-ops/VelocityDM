"""Dark / light Qt stylesheets."""

DARK = """
QMainWindow, QWidget { background: #171a21; color: #e6e9f0; font-size: 13px; }
QToolBar { background: #1f232e; border: none; spacing: 6px; padding: 6px; }
QToolButton { background: #2a2f3c; border: 1px solid #3a4052; border-radius: 6px; padding: 6px 12px; }
QToolButton:hover { background: #343b4d; }
QListWidget { background: #1b1f28; border: none; outline: none; }
QListWidget::item { padding: 9px 12px; border-radius: 6px; }
QListWidget::item:selected { background: #2f6fed; color: white; }
QTableWidget { background: #1b1f28; gridline-color: #2a2f3c; border: none; selection-background-color: #2f6fed; }
QHeaderView::section { background: #232836; color: #aeb6c6; border: none; padding: 7px; font-weight: 600; }
QLineEdit, QSpinBox, QComboBox, QTimeEdit { background: #232836; border: 1px solid #3a4052; border-radius: 6px; padding: 6px; }
QPushButton { background: #2f6fed; color: white; border: none; border-radius: 6px; padding: 7px 16px; font-weight: 600; }
QPushButton:hover { background: #4a82f5; }
QPushButton:disabled { background: #3a4052; color: #8a92a6; }
QProgressBar { background: #2a2f3c; border: none; border-radius: 5px; text-align: center; color: white; }
QProgressBar::chunk { background: #35c759; border-radius: 5px; }
QStatusBar { background: #1f232e; color: #aeb6c6; }
QMenu { background: #232836; border: 1px solid #3a4052; }
QMenu::item:selected { background: #2f6fed; }
QDialog { background: #1b1f28; }
QTabWidget::pane { border: 1px solid #2a2f3c; }
QTabBar::tab { background: #232836; padding: 7px 16px; }
QTabBar::tab:selected { background: #2f6fed; color: white; }
"""

LIGHT = """
QMainWindow, QWidget { background: #f4f6fa; color: #1c2230; font-size: 13px; }
QToolBar { background: #ffffff; border-bottom: 1px solid #dde3ec; spacing: 6px; padding: 6px; }
QToolButton { background: #eef1f7; border: 1px solid #cfd7e4; border-radius: 6px; padding: 6px 12px; }
QToolButton:hover { background: #e0e7f2; }
QListWidget { background: #ffffff; border: none; outline: none; }
QListWidget::item { padding: 9px 12px; border-radius: 6px; }
QListWidget::item:selected { background: #2f6fed; color: white; }
QTableWidget { background: #ffffff; gridline-color: #e3e8f0; border: none; selection-background-color: #2f6fed; selection-color: white; }
QHeaderView::section { background: #eef1f7; color: #5a6579; border: none; padding: 7px; font-weight: 600; }
QLineEdit, QSpinBox, QComboBox, QTimeEdit { background: #ffffff; border: 1px solid #cfd7e4; border-radius: 6px; padding: 6px; }
QPushButton { background: #2f6fed; color: white; border: none; border-radius: 6px; padding: 7px 16px; font-weight: 600; }
QPushButton:hover { background: #4a82f5; }
QPushButton:disabled { background: #cfd7e4; color: #7a8499; }
QProgressBar { background: #e3e8f0; border: none; border-radius: 5px; text-align: center; }
QProgressBar::chunk { background: #28a745; border-radius: 5px; }
QStatusBar { background: #ffffff; color: #5a6579; }
QMenu { background: #ffffff; border: 1px solid #cfd7e4; }
QMenu::item:selected { background: #2f6fed; color: white; }
QDialog { background: #f4f6fa; }
QTabWidget::pane { border: 1px solid #dde3ec; }
QTabBar::tab { background: #eef1f7; padding: 7px 16px; }
QTabBar::tab:selected { background: #2f6fed; color: white; }
"""
