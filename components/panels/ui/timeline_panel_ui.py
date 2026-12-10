# /components/panels/ui/timeline_panel_ui.py
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QAbstractItemView, QFrame
)


TOOLBAR_STYLE = """
    QWidget#TimelineToolbar {
        background-color: #232325;
        border-bottom: 1px solid #18181a;
    }
"""

ICON_BTN_STYLE = """
    QPushButton {
        background-color: transparent;
        color: #b8b8be;
        border: 1px solid transparent;
        border-radius: 4px;
        padding: 2px 6px;
        font-size: 11px;
    }
    QPushButton:hover {
        background-color: #2e2e32;
        border: 1px solid #3a3a3f;
        color: #f0f0f2;
    }
    QPushButton:pressed {
        background-color: #36363b;
    }
    QPushButton:disabled {
        color: #55555b;
        background-color: transparent;
        border: 1px solid transparent;
    }
"""

SUBTLE_BTN_STYLE = """
    QPushButton {
        background-color: #2a2a2e;
        color: #d0d0d5;
        border: 1px solid #36363b;
        border-radius: 4px;
        padding: 3px 8px;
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
    QPushButton:disabled {
        color: #55555b;
        background-color: #232326;
        border: 1px solid #2c2c30;
    }
"""

TIMELINE_LIST_STYLE = """
    QListWidget {
        background-color: #1c1c1e;
        border: none;
        outline: none;
        color: #d4d4d8;
        padding: 6px;
        font-size: 11px;
    }
    QListWidget::item {
        background-color: #242427;
        border: 1px solid #2f2f34;
        border-radius: 6px;
        padding: 7px 10px;
        margin-bottom: 2px;
    }
    QListWidget::item:hover {
        background-color: #29292d;
        border: 1px solid #3c3c42;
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


def _make_divider() -> QFrame:
    sep = QFrame()
    sep.setFrameShape(QFrame.VLine)
    sep.setFixedHeight(14)
    sep.setStyleSheet("color: #323237;")
    return sep


def setup_timeline_panel_ui(panel: QWidget) -> None:
    """Membangun UI TimelinePanel untuk menyatukan urutan antar-Scene beserta dialognya."""
    root_layout = QVBoxLayout(panel)
    root_layout.setContentsMargins(0, 0, 0, 0)
    root_layout.setSpacing(0)

    # --- Top Toolbar ---
    toolbar = QWidget()
    toolbar.setObjectName("TimelineToolbar")
    toolbar.setFixedHeight(32)
    toolbar.setStyleSheet(TOOLBAR_STYLE)

    tb_layout = QHBoxLayout(toolbar)
    tb_layout.setContentsMargins(10, 0, 8, 0)
    tb_layout.setSpacing(4)

    panel.lbl_title = QLabel("Story Timeline")
    panel.lbl_title.setStyleSheet(
        "color: #e4e4e7; font-size: 11px; font-weight: 600; letter-spacing: 0.2px;"
    )
    tb_layout.addWidget(panel.lbl_title)

    panel.lbl_counter = QLabel("0 Scene · 0 Dialog")
    panel.lbl_counter.setStyleSheet(
        "color: #a1a1aa; background-color: #2b2b30; border: 1px solid #36363c; "
        "border-radius: 9px; padding: 1px 7px; font-size: 10px;"
    )
    tb_layout.addWidget(panel.lbl_counter)
    tb_layout.addStretch(1)

    # Kontrol Urutan Scene
    panel.btn_move_up = QPushButton("↑")
    panel.btn_move_up.setToolTip("Geser urutan Scene ke atas")
    panel.btn_move_up.setFixedSize(24, 22)
    panel.btn_move_up.setCursor(Qt.PointingHandCursor)
    panel.btn_move_up.setStyleSheet(ICON_BTN_STYLE)
    tb_layout.addWidget(panel.btn_move_up)

    panel.btn_move_down = QPushButton("↓")
    panel.btn_move_down.setToolTip("Geser urutan Scene ke bawah")
    panel.btn_move_down.setFixedSize(24, 22)
    panel.btn_move_down.setCursor(Qt.PointingHandCursor)
    panel.btn_move_down.setStyleSheet(ICON_BTN_STYLE)
    tb_layout.addWidget(panel.btn_move_down)

    panel.btn_sync_timeline = QPushButton("Sync")
    panel.btn_sync_timeline.setToolTip("Sinkronkan seluruh Scene dan Dialog ke Timeline")
    panel.btn_sync_timeline.setFixedHeight(22)
    panel.btn_sync_timeline.setCursor(Qt.PointingHandCursor)
    panel.btn_sync_timeline.setStyleSheet(SUBTLE_BTN_STYLE)
    tb_layout.addWidget(panel.btn_sync_timeline)

    tb_layout.addSpacing(2)
    tb_layout.addWidget(_make_divider())
    tb_layout.addSpacing(2)

    # Kontrol Preview Alur Scene & Dialog
    panel.btn_prev_entry = QPushButton("‹ Prev")
    panel.btn_prev_entry.setToolTip("Langkah sebelumnya (Dialog / Scene sebelumnya)")
    panel.btn_prev_entry.setFixedHeight(22)
    panel.btn_prev_entry.setCursor(Qt.PointingHandCursor)
    panel.btn_prev_entry.setStyleSheet(ICON_BTN_STYLE)
    tb_layout.addWidget(panel.btn_prev_entry)

    panel.btn_next_entry = QPushButton("Next ›")
    panel.btn_next_entry.setToolTip("Langkah berikutnya (otomatis pindah ke Scene berikutnya jika dialog selesai)")
    panel.btn_next_entry.setFixedHeight(22)
    panel.btn_next_entry.setCursor(Qt.PointingHandCursor)
    panel.btn_next_entry.setStyleSheet(SUBTLE_BTN_STYLE)
    tb_layout.addWidget(panel.btn_next_entry)

    panel.btn_reset_timeline = QPushButton("↺")
    panel.btn_reset_timeline.setToolTip("Kembali ke Scene #1 Dialog #1")
    panel.btn_reset_timeline.setFixedSize(24, 22)
    panel.btn_reset_timeline.setCursor(Qt.PointingHandCursor)
    panel.btn_reset_timeline.setStyleSheet(ICON_BTN_STYLE)
    tb_layout.addWidget(panel.btn_reset_timeline)

    root_layout.addWidget(toolbar)

    # --- Scene Sequence List ---
    panel.scene_list = QListWidget()
    panel.scene_list.setSelectionMode(QAbstractItemView.SingleSelection)
    panel.scene_list.setDragEnabled(True)
    panel.scene_list.setAcceptDrops(True)
    panel.scene_list.setDropIndicatorShown(True)
    panel.scene_list.setDragDropMode(QAbstractItemView.InternalMove)
    panel.scene_list.setSpacing(3)
    panel.scene_list.setIconSize(QSize(24, 24))
    panel.scene_list.setStyleSheet(TIMELINE_LIST_STYLE)
    root_layout.addWidget(panel.scene_list, 1)

    # --- Status / Detail Bar ---
    panel.detail_bar = QLabel(
        "Susun urutan Scene. Saat seluruh dialog di Scene selesai, alur otomatis lanjut ke Scene berikutnya."
    )
    panel.detail_bar.setWordWrap(True)
    panel.detail_bar.setMinimumHeight(26)
    panel.detail_bar.setStyleSheet(
        "background-color: #19191b; color: #8e8e95; border-top: 1px solid #26262a; "
        "padding: 5px 10px; font-size: 10.5px;"
    )
    root_layout.addWidget(panel.detail_bar)