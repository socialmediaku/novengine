# /components/panels/ui/folder_panel_ui.py
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QSizePolicy
)


NAV_BAR_STYLE = """
    QWidget#FolderNavBar {
        background-color: #232325;
        border-bottom: 1px solid #18181a;
    }
"""

ACTION_BTN_STYLE = """
    QPushButton {
        background-color: #2a2a2e;
        color: #d0d0d5;
        border: 1px solid #36363b;
        border-radius: 4px;
        padding: 2px 8px;
        font-size: 11px;
    }
    QPushButton:hover {
        background-color: #333338;
        border: 1px solid #45454c;
        color: #ffffff;
    }
    QPushButton:pressed {
        background-color: #26262a;
    }
"""

BREADCRUMB_BTN_BASE_STYLE = """
    QPushButton {{
        background-color: transparent;
        border: none;
        border-radius: 4px;
        padding: 2px 6px;
        font-size: 11px;
        font-weight: {weight};
        color: {color};
    }}
    QPushButton:hover {{
        background-color: #2e2e32;
        color: #f4f4f6;
    }}
"""

ASSET_LIST_STYLE = """
    QListWidget {
        background-color: #1c1c1e;
        border: none;
        outline: none;
        color: #d4d4d8;
        padding: 6px;
        font-size: 11px;
    }
    QListWidget::item {
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px;
    }
    QListWidget::item:hover {
        background-color: #262629;
        border: 1px solid #323237;
    }
    QListWidget::item:selected {
        background-color: #2e2e33;
        border: 1px solid #585862;
        color: #f4f4f6;
    }
    QScrollBar:vertical {
        background: transparent;
        width: 6px;
        margin: 4px 1px;
    }
    QScrollBar::handle:vertical {
        background: #38383e;
        border-radius: 3px;
        min-height: 24px;
    }
    QScrollBar::handle:vertical:hover {
        background: #4c4c54;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
    }
"""

CONTEXT_MENU_STYLE = """
    QMenu {
        background-color: #232326;
        border: 1px solid #38383e;
        border-radius: 6px;
        padding: 4px;
        color: #d4d4d8;
        font-size: 11px;
    }
    QMenu::item {
        border-radius: 4px;
        padding: 5px 18px;
    }
    QMenu::item:selected {
        background-color: #323238;
        color: #ffffff;
    }
    QMenu::separator {
        height: 1px;
        background: #323237;
        margin: 4px 8px;
    }
"""


def get_breadcrumb_button_style(is_last: bool) -> str:
    return BREADCRUMB_BTN_BASE_STYLE.format(
        weight="600" if is_last else "normal",
        color="#e4e4e7" if is_last else "#9e9ea6",
    )


def setup_folder_panel_ui(panel: QWidget, list_widget) -> None:
    """Membangun UI FolderPanel yang rapi, minimalis, dan selaras dengan tema editor."""
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)

    # --- Top Breadcrumb & Action Bar ---
    nav_bar = QWidget()
    nav_bar.setObjectName("FolderNavBar")
    nav_bar.setFixedHeight(32)
    nav_bar.setStyleSheet(NAV_BAR_STYLE)

    nav_layout = QHBoxLayout(nav_bar)
    nav_layout.setContentsMargins(8, 0, 8, 0)
    nav_layout.setSpacing(4)

    panel.breadcrumb_widget = QWidget()
    panel.breadcrumb_widget.setStyleSheet("background: transparent;")
    panel.breadcrumb_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    panel.breadcrumb_layout = QHBoxLayout(panel.breadcrumb_widget)
    panel.breadcrumb_layout.setContentsMargins(0, 0, 0, 0)
    panel.breadcrumb_layout.setSpacing(2)
    nav_layout.addWidget(panel.breadcrumb_widget, 1)

    panel.btn_new_scene = QPushButton("+ Scene")
    panel.btn_new_scene.setFixedHeight(22)
    panel.btn_new_scene.setCursor(Qt.PointingHandCursor)
    panel.btn_new_scene.setStyleSheet(ACTION_BTN_STYLE)
    panel.btn_new_scene.setToolTip("Buat file Scene baru (.novscene)")
    nav_layout.addWidget(panel.btn_new_scene)

    panel.btn_new_folder = QPushButton("+ Folder")
    panel.btn_new_folder.setFixedHeight(22)
    panel.btn_new_folder.setCursor(Qt.PointingHandCursor)
    panel.btn_new_folder.setStyleSheet(ACTION_BTN_STYLE)
    panel.btn_new_folder.setToolTip("Buat folder baru")
    nav_layout.addWidget(panel.btn_new_folder)

    panel.btn_import = QPushButton("+ File")
    panel.btn_import.setFixedHeight(22)
    panel.btn_import.setCursor(Qt.PointingHandCursor)
    panel.btn_import.setStyleSheet(ACTION_BTN_STYLE)
    panel.btn_import.setToolTip("Import file ke folder ini")
    nav_layout.addWidget(panel.btn_import)

    layout.addWidget(nav_bar)

    # --- Grid File / Folder View ---
    panel.list_widget = list_widget
    panel.list_widget.configure_drag_drop_flags()
    panel.list_widget.setStyleSheet(ASSET_LIST_STYLE)
    layout.addWidget(panel.list_widget, 1)