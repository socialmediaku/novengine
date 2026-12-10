# /ui_editor.py
import os
import sys
import time
from PySide6.QtCore import Qt, QSize, QEvent
from PySide6.QtGui import QIcon, QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTabWidget, QSplitter, QMenu,
    QFileDialog, QMessageBox, QLineEdit, QTextEdit, QPlainTextEdit
)

from components.functions.add_item import ItemManager
from components.functions.animation_templates import AnimationLibraryPanel
from components.functions.gameplay_loader import GameplayPreloader
from components.panels.hierarchy_panel import HierarchyPanel
from components.panels.folder_panel import FolderPanel
from components.panels.dialog_panel import DialogPanel
from components.panels.timeline_panel import TimelinePanel
from components.panels.inspector_panel import InspectorPanel
from components.canvas.scene_viewport import SceneViewport, GameplayViewport
from components.alerts.save_alert import SaveAlert


def resource_path(relative_path: str) -> str:
    if hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


ICON_DIR = os.path.join("img", "icons")

ICON_FILES = {
    "logo": os.path.join(ICON_DIR, "nov-logo.svg"),
    "play": os.path.join(ICON_DIR, "play-icon.png"),
    "pause": os.path.join(ICON_DIR, "pause-icon.png"),
    "skip": os.path.join(ICON_DIR, "skip-icon.png"),
    "scene": os.path.join(ICON_DIR, "scene-icon.png"),
    "folder": os.path.join(ICON_DIR, "folder-icon.png"),
    "dots": os.path.join(ICON_DIR, "dots-icon.png"),
    "back": os.path.join(ICON_DIR, "back-icon.png"),
    # Icon custom baru untuk Scene Toolbar:
    "move": os.path.join(ICON_DIR, "move-icon.png"),
    "text": os.path.join(ICON_DIR, "text-icon.png"),
    "rotate": os.path.join(ICON_DIR, "rotate-icon.png"),
    "scale": os.path.join(ICON_DIR, "scale-icon.png"),
}


def load_icon(key: str) -> QIcon:
    path = resource_path(ICON_FILES.get(key, ""))
    if os.path.exists(path):
        return QIcon(path)
    return QIcon()


def load_pixmap(key: str, width: int, height: int) -> QPixmap:
    path = resource_path(ICON_FILES.get(key, ""))
    if os.path.exists(path):
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            return pixmap.scaled(width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return QPixmap()


DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #1e1e1e;
    color: #d4d4d4;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

#TopBar {
    background-color: #252526;
    border-bottom: 1px solid #141414;
}

QPushButton#MenuBtn {
    background-color: transparent;
    border: none;
    color: #cccccc;
    padding: 6px 12px;
    font-size: 13px;
}
QPushButton#MenuBtn:hover {
    background-color: #333333;
    color: #ffffff;
}

QPushButton#TransportBtn {
    background-color: #383838;
    border: 1px solid #2b2b2b;
    border-radius: 3px;
    min-width: 28px;
    max-width: 28px;
    min-height: 24px;
    max-height: 24px;
    padding: 3px;
}
QPushButton#TransportBtn:hover {
    background-color: #4a4a4a;
}
QPushButton#TransportBtn:checked {
    background-color: #2d5a88;
    border: 1px solid #4a90e2;
}

QPushButton#WinBtn, QPushButton#CloseBtn {
    background-color: transparent;
    border: none;
    color: #cccccc;
    min-width: 42px;
    max-width: 42px;
    min-height: 32px;
    max-height: 32px;
    font-size: 13px;
}
QPushButton#WinBtn:hover {
    background-color: #333333;
}
QPushButton#CloseBtn:hover {
    background-color: #e81123;
    color: #ffffff;
}

QTabWidget::pane {
    border: none;
    background-color: #252526;
    border-top: 1px solid #181818;
}
QTabBar {
    background-color: #1e1e1e;
}
QTabBar::tab {
    background-color: transparent;
    color: #969696;
    padding: 7px 16px;
    border: none;
    border-bottom: 2px solid transparent;
    font-weight: 500;
}
QTabBar::tab:hover {
    color: #e0e0e0;
}
QTabBar::tab:selected {
    background-color: #252526;
    color: #ffffff;
    border-bottom: 2px solid #ffffff;
}

QTabWidget#ViewportTabs::pane {
    background-color: #222222;
}

QTreeWidget {
    background-color: #252526;
    border: none;
    outline: none;
    padding-top: 4px;
}
QTreeWidget::item {
    height: 28px;
    padding-left: 4px;
    color: #e0e0e0;
}
QTreeWidget::item:selected {
    background-color: #37373d;
    color: #ffffff;
}
QTreeWidget::item:hover {
    background-color: #2a2d2e;
}

QWidget#AssetCard {
    background-color: transparent;
    border-radius: 4px;
}
QWidget#AssetCard[selected="true"] {
    background-color: #37373d;
}
QWidget#AssetCard:hover {
    background-color: #2e2e32;
}

QSplitter::handle {
    background-color: #141414;
}
QSplitter::handle:horizontal {
    width: 2px;
}
QSplitter::handle:vertical {
    height: 2px;
}

QPushButton#DotsBtn {
    background-color: transparent;
    border: none;
    color: #969696;
    font-size: 16px;
    font-weight: bold;
    padding: 2px 8px;
}
QPushButton#DotsBtn:hover {
    color: #ffffff;
}
"""


def create_dots_button() -> QPushButton:
    btn = QPushButton()
    btn.setObjectName("DotsBtn")
    icon = load_icon("dots")
    if not icon.isNull():
        btn.setIcon(icon)
        btn.setIconSize(QSize(14, 14))
    else:
        btn.setText("⋮")
    return btn


class CustomTitleBar(QWidget):
    def __init__(self, parent_window: "NovEngineEditor", item_manager: ItemManager):
        super().__init__(parent_window)
        self.win = parent_window
        self.manager = item_manager
        self.setObjectName("TopBar")
        self.setFixedHeight(36)
        self._drag_pos = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(2)

        for menu_name in ["Files", "Edit", "Plugins", "Windows"]:
            btn = QPushButton(menu_name)
            btn.setObjectName("MenuBtn")
            menu = QMenu(btn)
            menu.setStyleSheet("""
                QMenu { background-color: #252526; border: 1px solid #3c3c3c; color: #d4d4d4; }
                QMenu::item { padding: 6px 24px; }
                QMenu::item:selected { background-color: #37373d; }
            """)
            if menu_name == "Files":
                menu.addAction("New Scene", lambda: self.manager.add_item("scene"))
                menu.addAction("Add Panel", lambda: self.manager.add_item("panel"))
                menu.addAction("Add Text Box", lambda: self.manager.add_item("text"))
                menu.addSeparator()
                menu.addAction("Open Project... (Ctrl+O)", self.win.open_project)
                menu.addAction("Save Project (Ctrl+S)", self.win.save_project)
                menu.addAction("Save Project As... (Ctrl+Shift+S)", self.win.save_project_as)
                menu.addSeparator()
                menu.addAction("Build Settings (EXE / APK / iOS)...")
                menu.addSeparator()
                menu.addAction("Exit", self.win.close)
            elif menu_name == "Edit":
                menu.addAction("Undo (Ctrl+Z)", self.win.undo_action)
                menu.addAction("Redo (Ctrl+Y)", self.win.redo_action)
            elif menu_name == "Plugins":
                menu.addAction("Plugin Manager")
            elif menu_name == "Windows":
                menu.addAction("Reset Default Layout")
            btn.setMenu(menu)
            layout.addWidget(btn)

        layout.addStretch()

        self.btn_play = self._create_transport_btn("play", "Play Scene", checkable=True)
        self.btn_pause = self._create_transport_btn("pause", "Pause", checkable=True)
        self.btn_skip = self._create_transport_btn("skip", "Skip / Next Dialogue", checkable=False)

        self.btn_play.toggled.connect(self.win.on_play_toggled)
        self.btn_pause.toggled.connect(self.win.on_pause_toggled)
        self.btn_skip.clicked.connect(self.win.on_skip_clicked)

        layout.addWidget(self.btn_play)
        layout.addSpacing(4)
        layout.addWidget(self.btn_pause)
        layout.addSpacing(4)
        layout.addWidget(self.btn_skip)

        layout.addStretch()

        btn_min = QPushButton("—")
        btn_min.setObjectName("WinBtn")
        btn_min.clicked.connect(self.win.showMinimized)

        btn_max = QPushButton("☐")
        btn_max.setObjectName("WinBtn")
        btn_max.clicked.connect(self._toggle_maximize)

        btn_close = QPushButton("✕")
        btn_close.setObjectName("CloseBtn")
        btn_close.clicked.connect(self.win.close)

        layout.addWidget(btn_min)
        layout.addWidget(btn_max)
        layout.addWidget(btn_close)

    def _create_transport_btn(self, icon_key: str, tooltip: str, checkable: bool) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("TransportBtn")
        btn.setCheckable(checkable)
        btn.setToolTip(tooltip)
        icon = load_icon(icon_key)
        if not icon.isNull():
            btn.setIcon(icon)
            btn.setIconSize(QSize(13, 13))
        return btn

    def _toggle_maximize(self):
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.win.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos is not None:
            if not self.win.isMaximized():
                self.win.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()


class NovEngineEditor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOV Engine")
        self.setWindowIcon(load_icon("logo"))
        self.resize(1366, 768)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)

        if hasattr(sys, "_MEIPASS"):
            self.base_dir = sys._MEIPASS
        else:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))

        self._gameplay_mouse_pressed = False
        self._last_gameplay_click_ms = 0

        # Inisialisasi Manager Utama
        self.item_manager = ItemManager(base_dir=self.base_dir)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Top Bar
        self.title_bar = CustomTitleBar(self, self.item_manager)
        main_layout.addWidget(self.title_bar)

        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setHandleWidth(2)

        # PANEL 1: KIRI (Hierarchy, Animation, Transition)
        left_tabs = QTabWidget()
        left_tabs.setMinimumWidth(240)

        self.hierarchy_panel = HierarchyPanel(self.item_manager, load_pixmap, load_icon)
        self.animation_panel = AnimationLibraryPanel(self.item_manager)
        left_tabs.addTab(self.hierarchy_panel, "Hierarchy")
        left_tabs.addTab(self.animation_panel, "Animation")
        left_tabs.addTab(self._create_placeholder_panel("Scene & Character Transitions"), "Transition")

        # PANEL 2: TENGAH (Viewport + Folder/Dialog/Timeline/Debug)
        center_splitter = QSplitter(Qt.Vertical)
        center_splitter.setHandleWidth(2)

        self.viewport_tabs = QTabWidget()
        self.viewport_tabs.setObjectName("ViewportTabs")
        self.viewport_tabs.setCornerWidget(create_dots_button(), Qt.TopRightCorner)

        self.scene_viewport = SceneViewport(self.item_manager)
        self.gameplay_viewport = GameplayViewport(self.item_manager)
        self.gameplay_preloader = GameplayPreloader(
            self.item_manager, self.gameplay_viewport, parent=self
        )
        self.gameplay_preloader.ready_to_play.connect(self._on_gameplay_ready_to_start)

        self.viewport_tabs.addTab(self.scene_viewport, "Scene")
        self.viewport_tabs.addTab(self.gameplay_viewport, "Gameplay")
        self.viewport_tabs.currentChanged.connect(self._on_viewport_tab_changed)

        self.bottom_tabs = QTabWidget()

        corner_box = QWidget()
        cb_layout = QHBoxLayout(corner_box)
        cb_layout.setContentsMargins(0, 0, 14, 0)
        error_dot = QPushButton()
        error_dot.setFixedSize(16, 16)
        error_dot.setToolTip("Error Console (0 Errors)")
        error_dot.setStyleSheet("""
            QPushButton { background-color: #ff0000; border-radius: 8px; border: none; }
            QPushButton:hover { background-color: #ff4d4d; }
        """)
        error_dot.clicked.connect(lambda: self.bottom_tabs.setCurrentIndex(3))
        cb_layout.addWidget(error_dot)
        self.bottom_tabs.setCornerWidget(corner_box, Qt.TopRightCorner)

        self.folder_panel = FolderPanel(
            self.item_manager, load_pixmap, load_icon_fn=load_icon, base_dir=self.base_dir
        )
        self.dialog_panel = DialogPanel(
            self.item_manager, load_pixmap_fn=load_pixmap, load_icon_fn=load_icon
        )
        self.timeline_panel = TimelinePanel(
            self.item_manager,
            dialog_panel=self.dialog_panel,
            load_pixmap_fn=load_pixmap,
            load_icon_fn=load_icon,
        )
        self.timeline_panel.timeline_finished.connect(self._on_timeline_finished)

        self.bottom_tabs.addTab(self.folder_panel, "Folder")
        self.bottom_tabs.addTab(self.dialog_panel, "Dialog")
        self.bottom_tabs.addTab(self.timeline_panel, "Timeline")
        self.bottom_tabs.addTab(self._create_placeholder_panel("Debug Logs & Console Output"), "Debug")

        center_splitter.addWidget(self.viewport_tabs)
        center_splitter.addWidget(self.bottom_tabs)
        center_splitter.setSizes([460, 270])

        # PANEL 3: KANAN (Inspector)
        right_tabs = QTabWidget()
        right_tabs.setMinimumWidth(270)
        right_tabs.setCornerWidget(create_dots_button(), Qt.TopRightCorner)

        self.inspector_panel = InspectorPanel(self.item_manager)
        right_tabs.addTab(self.inspector_panel, "Inspector")

        main_splitter.addWidget(left_tabs)
        main_splitter.addWidget(center_splitter)
        main_splitter.addWidget(right_tabs)
        main_splitter.setSizes([300, 730, 336])

        main_layout.addWidget(main_splitter)

        # Daftarkan shortcut global (Ctrl+S, Ctrl+Shift+S, Ctrl+O, Ctrl+Z, Ctrl+Y)
        self._setup_shortcuts()

        # Buat Scene 1 default setelah semua panel terhubung
        self.item_manager.init_default_project()

    def _create_placeholder_panel(self, text: str) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background-color: #252526;")
        l = QVBoxLayout(w)
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color: #6e6e6e; font-size: 13px;")
        l.addWidget(lbl)
        return w

    def _on_timeline_finished(self):
        # Saat seluruh Scene & Dialog di Timeline selesai dijalankan
        if self.title_bar.btn_play.isChecked():
            self.title_bar.btn_play.setChecked(False)

    def _on_gameplay_ready_to_start(self):
        """Dipanggil setelah preloader selesai menyiapkan aset di balik layar."""
        self.timeline_panel.reset_timeline()
        for start_fn_name in ("start_playback", "play", "restart"):
            fn = getattr(self.gameplay_viewport, start_fn_name, None)
            if callable(fn):
                fn()
                break

    def _on_viewport_tab_changed(self, index: int):
        # Mulai dari Scene #1 Dialog #1 dengan smooth preloader saat masuk ke tab Gameplay
        if self.viewport_tabs.widget(index) is self.gameplay_viewport:
            self.gameplay_preloader.start_smooth_play()
        else:
            self.gameplay_preloader.cancel()

    def on_play_toggled(self, checked: bool):
        if checked:
            self.title_bar.btn_pause.setChecked(False)
            if self.viewport_tabs.currentWidget() is not self.gameplay_viewport:
                self.viewport_tabs.setCurrentWidget(self.gameplay_viewport)
            else:
                self.gameplay_preloader.start_smooth_play()
        else:
            self.title_bar.btn_pause.setChecked(False)
            self.gameplay_preloader.cancel()
            self.viewport_tabs.setCurrentWidget(self.scene_viewport)

    def on_pause_toggled(self, checked: bool):
        if checked and not self.title_bar.btn_play.isChecked():
            self.title_bar.btn_pause.setChecked(False)

    def on_skip_clicked(self):
        if (
            not self.title_bar.btn_pause.isChecked()
            and not self.gameplay_preloader.overlay.isVisible()
        ):
            self.timeline_panel.handle_gameplay_click(self.gameplay_viewport)

    def _setup_shortcuts(self):
        app = QApplication.instance()
        if app:
            app.installEventFilter(self)

        sc_save = QShortcut(QKeySequence("Ctrl+S"), self)
        sc_save.setContext(Qt.ApplicationShortcut)
        sc_save.activated.connect(self.save_project)

        sc_save_as = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        sc_save_as.setContext(Qt.ApplicationShortcut)
        sc_save_as.activated.connect(self.save_project_as)

        sc_open = QShortcut(QKeySequence("Ctrl+O"), self)
        sc_open.setContext(Qt.ApplicationShortcut)
        sc_open.activated.connect(self.open_project)

    def eventFilter(self, obj, event):
        etype = event.type()

        # Klik kiri di mana saja pada layar Gameplay (ditangkap 1x per klik, bebas propagasi ganda):
        # - Abaikan klik saat overlay loading masih aktif
        # - Jika dialog memiliki animasi yang sedang berjalan -> selesaikan animasinya dulu
        # - Jika dialog di Scene 1 selesai -> otomatis lanjut ke Scene 2 beserta isi dialognya
        if etype in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) and event.button() == Qt.LeftButton:
            in_gameplay = (
                obj is self.gameplay_viewport
                or (isinstance(obj, QWidget) and self.gameplay_viewport.isAncestorOf(obj))
            )
            if (
                in_gameplay
                and self.viewport_tabs.currentWidget() is self.gameplay_viewport
                and not self.title_bar.btn_pause.isChecked()
                and not self.gameplay_preloader.overlay.isVisible()
            ):
                if etype == QEvent.MouseButtonPress:
                    self._gameplay_mouse_pressed = True
                    return True

                if etype == QEvent.MouseButtonRelease:
                    if not self._gameplay_mouse_pressed:
                        return True
                    self._gameplay_mouse_pressed = False

                    now_ms = int(time.monotonic() * 1000)
                    if now_ms - self._last_gameplay_click_ms < 120:
                        return True
                    self._last_gameplay_click_ms = now_ms

                    self.timeline_panel.handle_gameplay_click(self.gameplay_viewport)
                    return True

        if etype == QEvent.KeyPress:
            mods = event.modifiers()
            key = event.key()

            if (mods & Qt.ControlModifier) and key in (Qt.Key_Z, Qt.Key_Y):
                focus_w = QApplication.focusWidget()
                if isinstance(focus_w, (QLineEdit, QTextEdit, QPlainTextEdit)) and focus_w.hasFocus():
                    focus_w.clearFocus()

                if key == Qt.Key_Z and not (mods & Qt.ShiftModifier):
                    self.undo_action()
                    return True
                elif key == Qt.Key_Y or (key == Qt.Key_Z and (mods & Qt.ShiftModifier)):
                    self.redo_action()
                    return True

        return super().eventFilter(obj, event)

    def _update_window_title(self):
        if self.item_manager.current_project_path:
            fname = os.path.basename(self.item_manager.current_project_path)
            self.setWindowTitle(f"NOV Engine - {fname}")
        else:
            self.setWindowTitle("NOV Engine")

    def save_project(self):
        file_path = self.item_manager.current_project_path

        if not file_path:
            self.save_project_as()
            return

        try:
            self.item_manager.save_to_file(file_path)

            self._update_window_title()

            SaveAlert.success(
                parent=self,
                path=file_path
            )

        except Exception as e:
            SaveAlert.error(
                parent=self,
                error=str(e),
                path=file_path
            )

    def save_project_as(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save NOV Engine Project",
            os.path.join(self.base_dir, "project.novproj"),
            "NOV Project (*.novproj *.json)"
        )

        if not file_path:
            return

        try:
            self.item_manager.save_to_file(file_path)

            self._update_window_title()

            SaveAlert.success(
                parent=self,
                path=file_path
            )

        except Exception as e:
            SaveAlert.error(
                parent=self,
                error=str(e),
                path=file_path
            )

    def open_project(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open NOV Engine Project",
            self.base_dir,
            "NOV Project (*.novproj *.json)"
        )

        if file_path:
            try:
                self.item_manager.load_from_file(file_path)
                self._update_window_title()

            except Exception as e:
                QMessageBox.critical(
                    self,
                    "Gagal Membuka Project",
                    str(e)
                )

    def undo_action(self):
        self.item_manager.undo()

    def redo_action(self):
        self.item_manager.redo()