# /components/panels/folder_panel.py
import os
import re
import json
import shutil
from PySide6.QtCore import Qt, QSize, QUrl, QMimeData, QEvent
from PySide6.QtGui import QIcon, QDrag, QKeySequence, QShortcut, QPainter, QPixmap, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QMenu, QInputDialog,
    QFileDialog, QMessageBox, QAbstractItemView, QStyle, QSizePolicy
)

from components.alerts import show_create_folder_dialog, show_rename_dialog
from components.panels.ui.folder_panel_ui import (
    setup_folder_panel_ui,
    get_breadcrumb_button_style,
    CONTEXT_MENU_STYLE,
)

SCENE_EXT = ".novscene"
DIALOG_EXT = ".dialog.json"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
INTERNAL_MOVE_MIME = "application/x-nov-folder-items"
ROLE_PATH = Qt.UserRole
ROLE_IS_DIR = Qt.UserRole + 1
ROLE_IS_BACK_ITEM = Qt.UserRole + 2


def _sanitize_name(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]', "_", name).strip()
    return clean or "Untitled_Scene"


def _make_faded_icon(icon: QIcon, opacity: float = 0.45) -> QIcon:
    """Membuat ikon semi-transparan untuk menandai item yang sedang di-Cut."""
    pix = icon.pixmap(44, 44)
    if pix.isNull():
        return icon
    faded = QPixmap(pix.size())
    faded.fill(Qt.transparent)
    painter = QPainter(faded)
    painter.setOpacity(opacity)
    painter.drawPixmap(0, 0, pix)
    painter.end()
    return QIcon(faded)


def _render_svg_icon(svg_path: str, size: int = 44) -> QIcon:
    """Merender file SVG menjadi QIcon tajam berukuran size x size."""
    if not svg_path or not os.path.isfile(svg_path):
        return QIcon()
    renderer = QSvgRenderer(svg_path)
    if renderer.isValid():
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer.render(painter)
        painter.end()
        return QIcon(pix)
    return QIcon(svg_path)


class BreadcrumbDropButton(QPushButton):
    """Tombol breadcrumb yang juga menerima drop file/folder untuk dipindahkan ke folder induk."""

    def __init__(self, text: str, target_dir: str, folder_panel, parent=None):
        super().__init__(text, parent)
        self.target_dir = target_dir
        self.folder_panel = folder_panel
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(INTERNAL_MOVE_MIME):
            event.setDropAction(Qt.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(INTERNAL_MOVE_MIME):
            event.setDropAction(Qt.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.mimeData().hasFormat(INTERNAL_MOVE_MIME):
            raw = bytes(event.mimeData().data(INTERNAL_MOVE_MIME)).decode("utf-8")
            paths = json.loads(raw)
            self.folder_panel.move_paths_to_directory(paths, self.target_dir)
            event.setDropAction(Qt.MoveAction)
            event.accept()
            return
        event.ignore()


class AssetDropListWidget(QListWidget):
    """
    ListWidget responsif dengan dukungan penuh:
    1. Multi-select file & folder dengan Shift / Ctrl (ExtendedSelection).
    2. Drag & Drop file/folder dari luar (File Manager OS) ke Folder Panel.
    3. Drag & Drop satu atau banyak file/folder ke folder tujuan (atau item Back) di dalam Folder Panel.
    4. Drag file dari Folder Panel menuju BackgroundDropBox di Inspector.
    5. Hapus item terpilih dengan tombol Delete / Backspace tanpa kalah dari QShortcut global.
    """

    def __init__(self, folder_panel, parent=None):
        super().__init__(parent)
        self.folder_panel = folder_panel
        self._drag_start_pos = None
        self._pressed_item = None
        self._hover_target_item = None

        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(44, 44))
        self.setGridSize(QSize(92, 78))
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setWordWrap(True)

        self.configure_drag_drop_flags()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def configure_drag_drop_flags(self):
        """Dipanggil setelah setViewMode agar Qt C++ tidak mereset acceptDrops."""
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(False)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setDropIndicatorShown(False)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def _is_internal_drag(self, event) -> bool:
        return event.mimeData().hasFormat(INTERNAL_MOVE_MIME)

    def _has_external_urls(self, event) -> bool:
        if self._is_internal_drag(event):
            return False
        return event.mimeData().hasUrls()

    def _set_hover_target(self, item: QListWidgetItem | None):
        if self._hover_target_item is item:
            return
        self._hover_target_item = item
        self.viewport().update()

    def _on_drag_enter(self, event):
        if self._is_internal_drag(event):
            event.setDropAction(Qt.MoveAction)
            event.accept()
        elif self._has_external_urls(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def _on_drag_move(self, event):
        vp_pos = event.position().toPoint()
        if self._is_internal_drag(event):
            target_item = self.itemAt(vp_pos)
            if target_item and target_item.data(ROLE_IS_DIR):
                raw = bytes(event.mimeData().data(INTERNAL_MOVE_MIME)).decode("utf-8")
                src_paths = {os.path.abspath(p) for p in json.loads(raw)}
                target_path = os.path.abspath(target_item.data(ROLE_PATH))
                if target_path not in src_paths:
                    self._set_hover_target(target_item)
                    event.setDropAction(Qt.MoveAction)
                    event.accept()
                    return
            self._set_hover_target(None)
            event.ignore()
            return

        if self._has_external_urls(event):
            target_item = self.itemAt(vp_pos)
            if target_item and target_item.data(ROLE_IS_DIR) and not target_item.data(ROLE_IS_BACK_ITEM):
                self._set_hover_target(target_item)
            else:
                self._set_hover_target(None)
            event.setDropAction(Qt.CopyAction)
            event.accept()
            return

        self._set_hover_target(None)
        event.ignore()

    def _on_drop(self, event):
        vp_pos = event.position().toPoint()
        target_item = self.itemAt(vp_pos)
        self._set_hover_target(None)

        if self._is_internal_drag(event):
            if target_item and target_item.data(ROLE_IS_DIR):
                dest_dir = target_item.data(ROLE_PATH)
                raw = bytes(event.mimeData().data(INTERNAL_MOVE_MIME)).decode("utf-8")
                src_paths = json.loads(raw)
                self.folder_panel.move_paths_to_directory(src_paths, dest_dir)
                event.setDropAction(Qt.MoveAction)
                event.accept()
            else:
                event.ignore()
            return

        if self._has_external_urls(event):
            urls = event.mimeData().urls()
            local_paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
            if local_paths:
                dest_dir = (
                    target_item.data(ROLE_PATH)
                    if (target_item and target_item.data(ROLE_IS_DIR) and not target_item.data(ROLE_IS_BACK_ITEM))
                    else self.folder_panel.current_dir
                )
                self.folder_panel.import_external_paths(local_paths, target_dir=dest_dir)
                event.setDropAction(Qt.CopyAction)
                event.accept()
                return

        event.ignore()

    def viewportEvent(self, event):
        etype = event.type()
        if etype == QEvent.DragEnter:
            self._on_drag_enter(event)
            return True
        if etype == QEvent.DragMove:
            self._on_drag_move(event)
            return True
        if etype == QEvent.DragLeave:
            self._set_hover_target(None)
            event.accept()
            return True
        if etype == QEvent.Drop:
            self._on_drop(event)
            return True
        return super().viewportEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._hover_target_item is not None:
            rect = self.visualItemRect(self._hover_target_item)
            if rect.isValid():
                painter = QPainter(self.viewport())
                painter.setPen(QColor("#8e8e98"))
                painter.drawRoundedRect(rect.adjusted(1, 1, -2, -2), 6, 6)
                painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.position().toPoint()
            self._pressed_item = self.itemAt(self._drag_start_pos)
            # Pertahankan multi-selection saat mulai menarik salah satu item terpilih
            if (
                self._pressed_item is not None
                and self._pressed_item.isSelected()
                and not (event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
            ):
                self.setFocus()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        # Jika hanya klik biasa (bukan drag) pada item di dalam multi-select, pilih item itu saja
        if (
            event.button() == Qt.LeftButton
            and self._drag_start_pos is not None
            and self._pressed_item is not None
            and not (event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
        ):
            dist = (event.position().toPoint() - self._drag_start_pos).manhattanLength()
            if dist < QApplication.startDragDistance() and len(self.selectedItems()) > 1:
                self.clearSelection()
                self._pressed_item.setSelected(True)
                self.setCurrentItem(self._pressed_item)

        self._drag_start_pos = None
        self._pressed_item = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton) or self._drag_start_pos is None:
            super().mouseMoveEvent(event)
            return

        dist = (event.position().toPoint() - self._drag_start_pos).manhattanLength()
        if dist < QApplication.startDragDistance():
            return

        anchor_item = self._pressed_item or self.itemAt(self._drag_start_pos)
        if not anchor_item or anchor_item.data(ROLE_IS_BACK_ITEM):
            self._drag_start_pos = None
            self._pressed_item = None
            return

        selected_items = [
            it for it in self.selectedItems()
            if not it.data(ROLE_IS_BACK_ITEM)
        ]
        if anchor_item not in selected_items:
            selected_items = [anchor_item]

        valid_paths = []
        for it in selected_items:
            p = it.data(ROLE_PATH)
            if p and os.path.exists(p):
                valid_paths.append(os.path.abspath(p))

        self._drag_start_pos = None
        self._pressed_item = None

        if not valid_paths:
            return

        mime = QMimeData()
        mime.setData(INTERNAL_MOVE_MIME, json.dumps(valid_paths).encode("utf-8"))
        mime.setUrls([QUrl.fromLocalFile(p) for p in valid_paths])
        if len(valid_paths) == 1 and os.path.isfile(valid_paths[0]):
            mime.setText(valid_paths[0])

        drag = QDrag(self)
        drag.setMimeData(mime)
        icon = anchor_item.icon()
        if not icon.isNull():
            drag.setPixmap(icon.pixmap(42, 42))
        drag.exec(Qt.MoveAction | Qt.CopyAction, Qt.MoveAction)

    def event(self, event):
        # Mencegat ShortcutOverride agar QShortcut Delete global milik SceneViewport/Window
        # tidak membajak tombol Delete saat user sedang memilih item di FolderPanel
        if event.type() == QEvent.ShortcutOverride:
            if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.selectedItems():
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.folder_panel._delete_selected_entries()
            event.accept()
            return
        super().keyPressEvent(event)


class FolderPanel(QWidget):
    """Panel Folder (File Manager) responsif per-project."""

    def __init__(self, item_manager, load_pixmap_fn, load_icon_fn=None, base_dir: str = None, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.load_pixmap = load_pixmap_fn
        self.load_icon = load_icon_fn
        self.base_dir = base_dir or getattr(self.manager, "base_dir", None) or os.getcwd()
        self._syncing_from_manager = False

        # Clipboard internal untuk Ctrl+C, Ctrl+X, Ctrl+V
        self._clipboard_paths: list[str] = []
        self._clipboard_mode: str = ""  # "copy" | "cut"

        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        if hasattr(self.manager, "current_assets_dir") and self.manager.current_assets_dir:
            self.root_assets_dir = self.manager.current_assets_dir
        else:
            self.root_assets_dir = os.path.join(self.base_dir, "_unsaved_project_assets")

        os.makedirs(self.root_assets_dir, exist_ok=True)
        self.current_dir = self.root_assets_dir

        setup_folder_panel_ui(self, AssetDropListWidget(self))
        self._bind_ui_events()
        self._setup_shortcuts()
        self._connect_signals()
        self._sync_all_scenes_to_files()

    def _bind_ui_events(self):
        self.btn_new_scene.clicked.connect(self.create_new_scene_file)
        self.btn_new_folder.clicked.connect(self.create_new_folder)
        self.btn_import.clicked.connect(self.import_files_dialog)

        self.list_widget.itemClicked.connect(self._on_item_clicked)
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._open_context_menu)

    def _connect_signals(self):
        self.manager.scene_created.connect(self._on_scene_created_in_hierarchy)
        self.manager.node_added.connect(self._on_node_added_in_hierarchy)
        if hasattr(self.manager, "scene_renamed"):
            self.manager.scene_renamed.connect(self._on_scene_renamed_in_hierarchy)
        self.manager.item_deleted.connect(self._on_item_deleted_in_hierarchy)
        if hasattr(self.manager, "project_reloaded"):
            self.manager.project_reloaded.connect(self._sync_all_scenes_to_files)
        if hasattr(self.manager, "project_assets_dir_changed"):
            self.manager.project_assets_dir_changed.connect(self.set_project_assets_dir)

        # Pastikan setiap operasi Undo / Redo di manager langsung menyelaraskan file di FolderPanel
        for sig_name in ("undo_performed", "redo_performed", "history_changed", "state_restored"):
            sig = getattr(self.manager, sig_name, None)
            if sig is not None and hasattr(sig, "connect"):
                sig.connect(self._sync_all_scenes_to_files)

    def _setup_shortcuts(self):
        sc_copy = QShortcut(QKeySequence.Copy, self.list_widget)
        sc_copy.setContext(Qt.WidgetWithChildrenShortcut)
        sc_copy.activated.connect(self.copy_selected_items)

        sc_cut = QShortcut(QKeySequence.Cut, self.list_widget)
        sc_cut.setContext(Qt.WidgetWithChildrenShortcut)
        sc_cut.activated.connect(self.cut_selected_items)

        sc_paste = QShortcut(QKeySequence.Paste, self.list_widget)
        sc_paste.setContext(Qt.WidgetWithChildrenShortcut)
        sc_paste.activated.connect(self.paste_clipboard_items)

        sc_select_all = QShortcut(QKeySequence.SelectAll, self.list_widget)
        sc_select_all.setContext(Qt.WidgetWithChildrenShortcut)
        sc_select_all.activated.connect(self._select_all_entries)

    def _get_selected_paths(self) -> list[str]:
        paths = []
        for item in self.list_widget.selectedItems():
            if item.data(ROLE_IS_BACK_ITEM):
                continue
            p = item.data(ROLE_PATH)
            if p and os.path.exists(p):
                paths.append(os.path.abspath(p))
        return paths

    def _select_all_entries(self):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not item.data(ROLE_IS_BACK_ITEM):
                item.setSelected(True)

    def copy_selected_items(self):
        paths = self._get_selected_paths()
        if not paths:
            return
        self._clipboard_paths = paths
        self._clipboard_mode = "copy"

        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        QApplication.clipboard().setMimeData(mime)
        self.refresh_directory()

    def cut_selected_items(self):
        paths = self._get_selected_paths()
        if not paths:
            return
        self._clipboard_paths = paths
        self._clipboard_mode = "cut"
        self.refresh_directory()

    def _resolve_unique_dest(self, dest_dir: str, base_name: str, is_dir: bool) -> str:
        dest_path = os.path.join(dest_dir, base_name)
        if not os.path.exists(dest_path):
            return dest_path
        if is_dir:
            counter = 1
            while os.path.exists(dest_path):
                dest_path = os.path.join(dest_dir, f"{base_name}_{counter}")
                counter += 1
            return dest_path
        stem, ext = os.path.splitext(base_name)
        counter = 1
        while os.path.exists(dest_path):
            dest_path = os.path.join(dest_dir, f"{stem}_{counter}{ext}")
            counter += 1
        return dest_path

    def _update_dialog_path_references(self, old_path: str, new_path: str):
        """Perbarui referensi dialog_file_path pada node di scene jika file .dialog.json dipindah."""
        old_abs = os.path.abspath(old_path)
        for scene in self.manager.scenes.values():
            for node in scene.get("nodes", []):
                fp = node.get("dialog_file_path", "")
                if fp and os.path.abspath(fp) == old_abs:
                    node["dialog_file_path"] = new_path

    def move_paths_to_directory(self, src_paths: list[str], dest_dir: str):
        if not src_paths or not dest_dir or not os.path.isdir(dest_dir):
            return
        dest_abs = os.path.abspath(dest_dir)
        moved_any = False

        for src in src_paths:
            if not os.path.exists(src):
                continue
            src_abs = os.path.abspath(src)
            if os.path.dirname(src_abs) == dest_abs:
                continue
            if os.path.isdir(src_abs) and (
                dest_abs == src_abs or dest_abs.startswith(src_abs + os.sep)
            ):
                continue

            base_name = os.path.basename(src_abs)
            target_path = self._resolve_unique_dest(dest_abs, base_name, os.path.isdir(src_abs))
            try:
                shutil.move(src_abs, target_path)
                if target_path.lower().endswith(DIALOG_EXT):
                    self._update_dialog_path_references(src_abs, target_path)
                moved_any = True
            except OSError as exc:
                QMessageBox.warning(self, "Gagal Memindahkan", f"Tidak dapat memindahkan '{base_name}':\n{exc}")

        if moved_any:
            self._clipboard_paths = []
            self._clipboard_mode = ""
            self.refresh_directory()

    def paste_clipboard_items(self):
        dest_abs = os.path.abspath(self.current_dir)
        os.makedirs(dest_abs, exist_ok=True)

        if self._clipboard_paths:
            if self._clipboard_mode == "cut":
                self.move_paths_to_directory(self._clipboard_paths, dest_abs)
                return

            if self._clipboard_mode == "copy":
                copied_any = False
                for src in self._clipboard_paths:
                    if not os.path.exists(src):
                        continue
                    src_abs = os.path.abspath(src)
                    is_dir = os.path.isdir(src_abs)
                    if is_dir and (dest_abs == src_abs or dest_abs.startswith(src_abs + os.sep)):
                        continue
                    base_name = os.path.basename(src_abs)
                    target_path = self._resolve_unique_dest(dest_abs, base_name, is_dir)
                    try:
                        if is_dir:
                            shutil.copytree(src_abs, target_path)
                        else:
                            shutil.copy2(src_abs, target_path)
                        copied_any = True
                    except OSError as exc:
                        QMessageBox.warning(self, "Gagal Menyalin", f"Tidak dapat menyalin '{base_name}':\n{exc}")

                if copied_any:
                    self.refresh_directory()
                return

        sys_mime = QApplication.clipboard().mimeData()
        if sys_mime and sys_mime.hasUrls():
            local_paths = [u.toLocalFile() for u in sys_mime.urls() if u.isLocalFile()]
            if local_paths:
                self.import_external_paths(local_paths, target_dir=dest_abs)

    def dragEnterEvent(self, event):
        if event.source() is not self.list_widget and event.mimeData().hasUrls():
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.source() is not self.list_widget and event.mimeData().hasUrls():
            local_paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if local_paths:
                self.import_external_paths(local_paths)
                event.setDropAction(Qt.CopyAction)
                event.accept()
                return
        event.ignore()

    def _get_back_icon(self) -> QIcon:
        if callable(self.load_icon):
            ic = self.load_icon("back")
            if not ic.isNull():
                return ic
        pix = self.load_pixmap("back", 44, 44)
        if not pix.isNull():
            return QIcon(pix)
        return self.style().standardIcon(QStyle.SP_FileDialogToParent)

    def _get_dialog_icon(self) -> QIcon:
        """Memuat ikon custom dialog dari img/icons/dialog_box.svg."""
        candidate_paths = [
            os.path.join(self.base_dir, "img", "icons", "dialog_box.svg"),
            os.path.join(os.getcwd(), "img", "icons", "dialog_box.svg"),
        ]
        for svg_path in candidate_paths:
            if os.path.isfile(svg_path):
                ic = _render_svg_icon(svg_path, 44)
                if not ic.isNull():
                    return ic

        if callable(self.load_icon):
            ic = self.load_icon("dialog_box")
            if not ic.isNull():
                return ic

        dialog_pix = self.load_pixmap("dialog_box", 44, 44)
        if not dialog_pix.isNull():
            return QIcon(dialog_pix)

        return self.style().standardIcon(QStyle.SP_FileDialogContentsView)

    def _rebuild_breadcrumbs(self):
        while self.breadcrumb_layout.count():
            child = self.breadcrumb_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        root_abs = os.path.abspath(self.root_assets_dir)
        curr_abs = os.path.abspath(self.current_dir)
        root_label = os.path.basename(root_abs)

        segments = [(root_label, root_abs)]
        rel = os.path.relpath(curr_abs, root_abs)
        if rel != "." and not rel.startswith(".."):
            accum_path = root_abs
            for part in rel.split(os.sep):
                accum_path = os.path.join(accum_path, part)
                segments.append((part, accum_path))

        for idx, (label_text, target_path) in enumerate(segments):
            is_last = (idx == len(segments) - 1)
            btn = BreadcrumbDropButton(label_text, target_path, self)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFlat(True)
            btn.setStyleSheet(get_breadcrumb_button_style(is_last))
            btn.clicked.connect(lambda _=False, p=target_path: self.navigate_to(p))
            self.breadcrumb_layout.addWidget(btn)

            if not is_last:
                sep = QLabel("/")
                sep.setStyleSheet("color: #63636b; font-size: 11px; background: transparent;")
                self.breadcrumb_layout.addWidget(sep)

        self.breadcrumb_layout.addStretch(1)

    def navigate_to(self, target_dir: str):
        if os.path.isdir(target_dir):
            self.current_dir = target_dir
            self.refresh_directory()

    def set_project_assets_dir(self, new_dir: str):
        os.makedirs(new_dir, exist_ok=True)
        if os.path.abspath(self.root_assets_dir) != os.path.abspath(new_dir):
            self.root_assets_dir = new_dir
            self.current_dir = new_dir
        elif not os.path.isdir(self.current_dir):
            self.current_dir = new_dir
        self._sync_all_scenes_to_files()

    def _is_at_root(self) -> bool:
        return os.path.abspath(self.current_dir) == os.path.abspath(self.root_assets_dir)

    def _find_scene_file_in_project(self, scene_name: str) -> str:
        target_filename = f"{_sanitize_name(scene_name)}{SCENE_EXT}".lower()
        for root, _, files in os.walk(self.root_assets_dir):
            for f in files:
                if f.lower() == target_filename:
                    return os.path.join(root, f)
        return ""

    def _find_scene_file_by_id(self, scene_id: str) -> str:
        """Mencari file .novscene di seluruh project berdasarkan ID unik scene."""
        if not scene_id or not os.path.isdir(self.root_assets_dir):
            return ""
        for root, _, files in os.walk(self.root_assets_dir):
            for f in files:
                if f.lower().endswith(SCENE_EXT):
                    full_path = os.path.join(root, f)
                    try:
                        with open(full_path, "r", encoding="utf-8") as fp:
                            data = json.load(fp)
                        if isinstance(data, dict) and data.get("id") == scene_id:
                            return full_path
                    except Exception:
                        pass
        return ""

    def _write_scene_file(self, file_path: str, scene_data: dict):
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(scene_data, f, indent=2, ensure_ascii=False)

    def _get_descendant_nodes(self, nodes: list[dict], root_id: str) -> list[dict]:
        """Mengambil seluruh node turunan (child & grandchild) milik sebuah dialog_box."""
        visited = {root_id}
        result = []
        added = True
        while added:
            added = False
            for n in nodes:
                nid = n.get("id")
                if n.get("parent_id") in visited and nid not in visited:
                    visited.add(nid)
                    result.append(n)
                    added = True
        return result

    def _write_dialog_file(self, file_path: str, scene: dict, dialog_node: dict):
        """Menulis atau memulihkan file .dialog.json (saat dibuat maupun saat Redo)."""
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        children = self._get_descendant_nodes(scene.get("nodes", []), dialog_node["id"])
        payload = {
            "id": dialog_node["id"],
            "type": dialog_node.get("type", "dialog_box"),
            "name": dialog_node.get("name", "Dialog"),
            "scene_id": scene.get("id", ""),
            "box": dialog_node,
            "children": children,
        }
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    def _remove_orphaned_project_files(self):
        """
        Menghapus file .novscene dan .dialog.json di folder project yang sudah tidak ada
        di self.manager.scenes (misalnya setelah user menekan Undo / Ctrl+Z).
        """
        if not os.path.isdir(self.root_assets_dir):
            return

        active_scene_filenames = {
            f"{_sanitize_name(s.get('name', 'Scene'))}{SCENE_EXT}".lower()
            for s in self.manager.scenes.values()
        }
        active_scene_ids = set(self.manager.scenes.keys())

        active_dialog_ids: set[str] = set()
        active_dialog_paths: set[str] = set()
        for scene in self.manager.scenes.values():
            for node in scene.get("nodes", []):
                if node.get("type") == "dialog_box":
                    if node.get("id"):
                        active_dialog_ids.add(node["id"])
                    fp = node.get("dialog_file_path", "")
                    if fp:
                        active_dialog_paths.add(os.path.abspath(fp))

        for root, _, files in os.walk(self.root_assets_dir):
            for fname in files:
                full_path = os.path.join(root, fname)
                abs_path = os.path.abspath(full_path)
                lower_name = fname.lower()

                # 1. Bersihkan .novscene yatim (hasil Undo add scene)
                if lower_name.endswith(SCENE_EXT):
                    keep_scene = lower_name in active_scene_filenames
                    if not keep_scene:
                        try:
                            with open(full_path, "r", encoding="utf-8") as f:
                                data = json.load(f)
                            if isinstance(data, dict) and data.get("id") in active_scene_ids:
                                keep_scene = True
                        except Exception:
                            pass
                    if not keep_scene:
                        try:
                            os.remove(full_path)
                        except OSError:
                            pass

                # 2. Bersihkan .dialog.json yatim (hasil Undo add dialog)
                elif lower_name.endswith(DIALOG_EXT):
                    keep_dialog = abs_path in active_dialog_paths
                    if not keep_dialog:
                        try:
                            with open(full_path, "r", encoding="utf-8") as f:
                                payload = json.load(f)
                            if isinstance(payload, dict) and payload.get("id") in active_dialog_ids:
                                keep_dialog = True
                        except Exception:
                            pass
                    if not keep_dialog:
                        try:
                            os.remove(full_path)
                        except OSError:
                            pass

    def _on_scene_created_in_hierarchy(self, scene_data: dict):
        if self._syncing_from_manager:
            return
        scene_name = scene_data.get("name", "Scene")
        existing = self._find_scene_file_by_id(scene_data.get("id", "")) or self._find_scene_file_in_project(scene_name)
        if existing:
            self._write_scene_file(existing, scene_data)
        else:
            file_name = f"{_sanitize_name(scene_name)}{SCENE_EXT}"
            target_file = os.path.join(self.current_dir, file_name)
            self._write_scene_file(target_file, scene_data)
        self.refresh_directory()

    def _on_node_added_in_hierarchy(self, scene_id: str, node_data: dict):
        if node_data.get("type") == "dialog_box":
            scene = self.manager.scenes.get(scene_id)
            if scene:
                fp = node_data.get("dialog_file_path", "")
                if not fp:
                    dname = _sanitize_name(node_data.get("name", "Dialog"))
                    fp = os.path.join(self.current_dir, f"{dname}{DIALOG_EXT}")
                    node_data["dialog_file_path"] = fp
                if not os.path.exists(fp):
                    self._write_dialog_file(fp, scene, node_data)
            self.refresh_directory()

    def _on_scene_renamed_in_hierarchy(self, old_name: str, new_name: str):
        scene = self.manager.find_scene_by_name(new_name) if hasattr(self.manager, "find_scene_by_name") else None
        old_file = self._find_scene_file_in_project(old_name)
        if not old_file and scene:
            old_file = self._find_scene_file_by_id(scene.get("id", ""))

        new_filename = f"{_sanitize_name(new_name)}{SCENE_EXT}"
        if old_file and os.path.isfile(old_file):
            new_file = os.path.join(os.path.dirname(old_file), new_filename)
            if os.path.abspath(old_file) != os.path.abspath(new_file) and not os.path.exists(new_file):
                try:
                    os.rename(old_file, new_file)
                except OSError:
                    pass
            if scene and os.path.isfile(new_file):
                self._write_scene_file(new_file, scene)
        elif scene:
            self._write_scene_file(os.path.join(self.current_dir, new_filename), scene)
        self.refresh_directory()

    def _on_item_deleted_in_hierarchy(self, item_id: str, item_type: str):
        self._remove_orphaned_project_files()
        self.refresh_directory()

    def _sync_all_scenes_to_files(self):
        os.makedirs(self.root_assets_dir, exist_ok=True)
        # 1. Hapus dulu file .novscene dan .dialog.json yang sudah hilang karena Undo / Delete
        self._remove_orphaned_project_files()

        # 2. Tulis / pulihkan (untuk Undo/Redo) semua scene & dialog yang aktif di manager
        for scene_id, scene_data in self.manager.scenes.items():
            scene_name = scene_data.get("name", "Scene")
            expected_filename = f"{_sanitize_name(scene_name)}{SCENE_EXT}"
            existing = self._find_scene_file_by_id(scene_id) or self._find_scene_file_in_project(scene_name)

            if existing and os.path.isfile(existing):
                target_path = os.path.join(os.path.dirname(existing), expected_filename)
                if os.path.abspath(existing) != os.path.abspath(target_path) and not os.path.exists(target_path):
                    try:
                        os.rename(existing, target_path)
                    except OSError:
                        target_path = existing
                self._write_scene_file(target_path, scene_data)
            else:
                self._write_scene_file(os.path.join(self.root_assets_dir, expected_filename), scene_data)

            for node in scene_data.get("nodes", []):
                if node.get("type") == "dialog_box":
                    fp = node.get("dialog_file_path", "")
                    if not fp:
                        dname = _sanitize_name(node.get("name", "Dialog"))
                        fp = os.path.join(self.root_assets_dir, f"{dname}{DIALOG_EXT}")
                        node["dialog_file_path"] = fp
                    self._write_dialog_file(fp, scene_data, node)

        self.refresh_directory()

    def refresh_directory(self):
        self.list_widget.clear()
        self.list_widget.configure_drag_drop_flags()
        os.makedirs(self.current_dir, exist_ok=True)
        self._rebuild_breadcrumbs()

        cut_set = (
            {os.path.abspath(p) for p in self._clipboard_paths}
            if self._clipboard_mode == "cut"
            else set()
        )

        if not self._is_at_root():
            back_item = QListWidgetItem("Back")
            back_item.setIcon(self._get_back_icon())
            back_item.setData(ROLE_PATH, os.path.dirname(self.current_dir))
            back_item.setData(ROLE_IS_DIR, True)
            back_item.setData(ROLE_IS_BACK_ITEM, True)
            back_item.setToolTip("Kembali ke folder sebelumnya (atau drop item ke sini untuk memindahkan)")
            back_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled)
            self.list_widget.addItem(back_item)

        entries = sorted(
            os.listdir(self.current_dir),
            key=lambda x: (not os.path.isdir(os.path.join(self.current_dir, x)), x.lower())
        )

        folder_pix = self.load_pixmap("folder", 44, 44)
        folder_icon = (
            QIcon(folder_pix)
            if not folder_pix.isNull()
            else self.style().standardIcon(QStyle.SP_DirIcon)
        )

        scene_pix = self.load_pixmap("scene_item", 44, 44)
        if scene_pix.isNull():
            scene_pix = self.load_pixmap("scene", 44, 44)
        if scene_pix.isNull():
            scene_pix = self.load_pixmap("logo", 44, 44)
        scene_icon = (
            QIcon(scene_pix)
            if not scene_pix.isNull()
            else self.style().standardIcon(QStyle.SP_FileDialogDetailedView)
        )

        dialog_icon = self._get_dialog_icon()

        file_icon = self.style().standardIcon(QStyle.SP_FileIcon)

        for entry_name in entries:
            full_path = os.path.join(self.current_dir, entry_name)
            abs_path = os.path.abspath(full_path)
            is_dir = os.path.isdir(full_path)

            item = QListWidgetItem(entry_name)
            item.setData(ROLE_PATH, full_path)
            item.setData(ROLE_IS_DIR, is_dir)
            item.setData(ROLE_IS_BACK_ITEM, False)
            item.setToolTip(full_path)

            if is_dir:
                item.setFlags(
                    Qt.ItemIsEnabled
                    | Qt.ItemIsSelectable
                    | Qt.ItemIsDragEnabled
                    | Qt.ItemIsDropEnabled
                )
                chosen_icon = folder_icon
            else:
                item.setFlags(
                    Qt.ItemIsEnabled
                    | Qt.ItemIsSelectable
                    | Qt.ItemIsDragEnabled
                )
                lower_name = entry_name.lower()
                ext = os.path.splitext(entry_name)[1].lower()
                if lower_name.endswith(DIALOG_EXT):
                    chosen_icon = dialog_icon
                elif ext == SCENE_EXT:
                    chosen_icon = scene_icon
                elif ext in IMAGE_EXTS:
                    chosen_icon = QIcon(full_path)
                else:
                    chosen_icon = file_icon

            if abs_path in cut_set:
                chosen_icon = _make_faded_icon(chosen_icon, 0.45)

            item.setIcon(chosen_icon)
            self.list_widget.addItem(item)

    def go_up_directory(self):
        if not self._is_at_root():
            self.current_dir = os.path.dirname(self.current_dir)
            self.refresh_directory()

    def _on_item_clicked(self, item: QListWidgetItem):
        if item.data(ROLE_IS_BACK_ITEM):
            self.go_up_directory()

    def _open_scene_file(self, full_path: str):
        scene_stem = os.path.splitext(os.path.basename(full_path))[0]
        if hasattr(self.manager, "find_scene_by_name"):
            existing = self.manager.find_scene_by_name(scene_stem)
            if existing:
                self.manager.select_item_by_id(existing["id"])
                return

        try:
            with open(full_path, "r", encoding="utf-8") as f:
                loaded_scene = json.load(f)
            if isinstance(loaded_scene, dict) and loaded_scene.get("type") == "scene":
                self._syncing_from_manager = True
                created = self.manager.add_item("scene", name=loaded_scene.get("name", scene_stem))
                if created:
                    created["bg_color"] = loaded_scene.get("bg_color", "#181818")
                    created["bg_image_path"] = loaded_scene.get("bg_image_path", "")
                    created["nodes"] = loaded_scene.get("nodes", [])
                    for n in created["nodes"]:
                        n["scene_id"] = created["id"]
                    self.manager.select_item_by_id(created["id"])
                self._syncing_from_manager = False
        except Exception:
            self._syncing_from_manager = True
            self.manager.add_item("scene", name=scene_stem)
            self._syncing_from_manager = False

    def _select_dialog_from_file(self, full_path: str):
        """Memilih node dialog yang sudah ada di Scene tanpa membuat duplikat baru di Hierarchy."""
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception:
            return

        dialog_id = payload.get("id")
        if not dialog_id:
            return

        abs_target = os.path.abspath(full_path)
        for scene_id, scene in self.manager.scenes.items():
            for node in scene.get("nodes", []):
                node_fp = node.get("dialog_file_path", "")
                if node.get("id") == dialog_id or (
                    node_fp and os.path.abspath(node_fp) == abs_target
                ):
                    if self.manager.active_scene_id != scene_id:
                        self.manager.select_item_by_id(scene_id)
                    self.manager.select_item_by_id(node["id"])
                    return

    def _on_item_double_clicked(self, item: QListWidgetItem):
        if item.data(ROLE_IS_BACK_ITEM):
            self.go_up_directory()
            return

        full_path = item.data(ROLE_PATH)
        is_dir = item.data(ROLE_IS_DIR)

        if is_dir and os.path.isdir(full_path):
            self.current_dir = full_path
            self.refresh_directory()
            return

        lower_path = full_path.lower()
        if lower_path.endswith(DIALOG_EXT):
            self._select_dialog_from_file(full_path)
            return

        ext = os.path.splitext(full_path)[1].lower()
        if ext == SCENE_EXT:
            self._open_scene_file(full_path)
            return

        if ext in IMAGE_EXTS:
            selected = self.manager.get_item_by_id(self.manager.selected_item_id)
            if selected and selected.get("type") == "scene":
                self.manager.update_item_properties(selected["id"], {"bg_image_path": full_path})
            elif selected and selected.get("type") == "panel":
                self.manager.update_item_properties(selected["id"], {"image_path": full_path})

    def import_external_paths(self, paths: list, target_dir: str = None):
        dest_dir = target_dir or self.current_dir
        os.makedirs(dest_dir, exist_ok=True)

        for src_path in paths:
            if not os.path.exists(src_path):
                continue
            base_name = os.path.basename(src_path)
            dest_path = os.path.join(dest_dir, base_name)

            if os.path.abspath(src_path) == os.path.abspath(dest_path):
                continue

            if os.path.isdir(src_path):
                dest_path = self._resolve_unique_dest(dest_dir, base_name, is_dir=True)
                shutil.copytree(src_path, dest_path)
            else:
                dest_path = self._resolve_unique_dest(dest_dir, base_name, is_dir=False)
                shutil.copy2(src_path, dest_path)
                if os.path.splitext(dest_path)[1].lower() == SCENE_EXT:
                    self._open_scene_file(dest_path)

        self.refresh_directory()

    def import_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Import File ke Folder Project",
            "",
            "All Files (*.*)"
        )
        if files:
            self.import_external_paths(files)

    def create_new_scene_file(self):
        default_num = len(self.manager.scenes) + 1
        name, ok = QInputDialog.getText(
            self, "New Scene File", "Nama Scene:", text=f"Scene {default_num}"
        )
        if ok and name.strip():
            clean_name = _sanitize_name(name.strip())
            file_path = os.path.join(self.current_dir, f"{clean_name}{SCENE_EXT}")
            self._syncing_from_manager = True
            scene_data = self.manager.add_item("scene", name=clean_name)
            self._syncing_from_manager = False
            if scene_data:
                self._write_scene_file(file_path, scene_data)
            self.refresh_directory()

    def create_new_folder(self):
        name, ok = show_create_folder_dialog(self, target_dir=self.current_dir)
        if ok and name.strip():
            clean_name = _sanitize_name(name.strip())
            os.makedirs(os.path.join(self.current_dir, clean_name), exist_ok=True)
            self.refresh_directory()

    def _open_context_menu(self, pos):
        clicked_item = self.list_widget.itemAt(pos)
        if clicked_item and clicked_item.data(ROLE_IS_BACK_ITEM):
            self.go_up_directory()
            return

        if clicked_item and not clicked_item.isSelected():
            self.list_widget.clearSelection()
            clicked_item.setSelected(True)
            self.list_widget.setCurrentItem(clicked_item)

        selected_paths = self._get_selected_paths()

        menu = QMenu(self)
        menu.setStyleSheet(CONTEXT_MENU_STYLE)

        if len(selected_paths) == 1 and clicked_item:
            full_path = clicked_item.data(ROLE_PATH)
            is_dir = clicked_item.data(ROLE_IS_DIR)
            lower_path = full_path.lower()
            ext = os.path.splitext(full_path)[1].lower()
            if is_dir:
                menu.addAction("Open Folder", lambda: self._on_item_double_clicked(clicked_item))
            elif lower_path.endswith(DIALOG_EXT):
                menu.addAction("Select Dialog in Scene", lambda: self._select_dialog_from_file(full_path))
            elif ext == SCENE_EXT:
                menu.addAction("Open Scene", lambda: self._open_scene_file(full_path))
            elif ext in IMAGE_EXTS:
                menu.addAction(
                    "Set sebagai Background (Scene / Panel)",
                    lambda: self._on_item_double_clicked(clicked_item)
                )
            menu.addSeparator()

        if selected_paths:
            label_suffix = f" ({len(selected_paths)} item)" if len(selected_paths) > 1 else ""
            menu.addAction(f"Copy{label_suffix}\tCtrl+C", self.copy_selected_items)
            menu.addAction(f"Cut{label_suffix}\tCtrl+X", self.cut_selected_items)

        if self._clipboard_paths:
            menu.addAction(f"Paste ({len(self._clipboard_paths)} item)\tCtrl+V", self.paste_clipboard_items)

        if selected_paths:
            menu.addSeparator()
            if len(selected_paths) == 1:
                menu.addAction("Rename", lambda: self._rename_entry(selected_paths[0]))
            menu.addAction(f"Delete{label_suffix}\tDel", self._delete_selected_entries)

        menu.addSeparator()
        menu.addAction("New Scene (.novscene)", self.create_new_scene_file)
        menu.addAction("New Folder", self.create_new_folder)
        menu.addAction("Import Files...", self.import_files_dialog)
        menu.addAction("Refresh", self.refresh_directory)
        menu.exec(self.list_widget.viewport().mapToGlobal(pos))

    def _rename_entry(self, full_path: str):
        old_name = os.path.basename(full_path)
        is_dir = os.path.isdir(full_path)
        parent_dir = os.path.dirname(full_path)
        lower_old = old_name.lower()

        is_scene_file = (not is_dir) and lower_old.endswith(SCENE_EXT)
        is_dialog_file = (not is_dir) and lower_old.endswith(DIALOG_EXT)

        if is_scene_file:
            old_stem = old_name[: -len(SCENE_EXT)]
        elif is_dialog_file:
            old_stem = old_name[: -len(DIALOG_EXT)]
        else:
            old_stem, _ = os.path.splitext(old_name)

        new_name, ok = show_rename_dialog(
            self,
            current_name=old_name,
            is_dir=is_dir,
            target_dir=parent_dir,
        )
        if not ok or not new_name.strip():
            return

        clean_new = _sanitize_name(new_name.strip())
        if is_scene_file:
            if clean_new.lower().endswith(SCENE_EXT):
                clean_new = clean_new[: -len(SCENE_EXT)].strip() or old_stem
            new_stem = _sanitize_name(clean_new)
            final_filename = f"{new_stem}{SCENE_EXT}"
        elif is_dialog_file:
            if clean_new.lower().endswith(DIALOG_EXT):
                clean_new = clean_new[: -len(DIALOG_EXT)].strip() or old_stem
            new_stem = _sanitize_name(clean_new)
            final_filename = f"{new_stem}{DIALOG_EXT}"
        else:
            new_stem = clean_new
            final_filename = clean_new

        if final_filename == old_name:
            return

        new_path = os.path.join(parent_dir, final_filename)
        if os.path.exists(new_path):
            return

        # Jika file scene terdaftar di ItemManager, update lewat manager dulu agar
        # snapshot Undo merekam nama lama & sinyal scene_renamed me-rename file fisiknya secara atomik.
        if is_scene_file and hasattr(self.manager, "find_scene_by_name"):
            scene = self.manager.find_scene_by_name(old_stem)
            if scene:
                self.manager.update_item_properties(scene["id"], {"name": new_stem})
                self.refresh_directory()
                return

        os.rename(full_path, new_path)

        if is_dialog_file:
            abs_old = os.path.abspath(full_path)
            for scene in self.manager.scenes.values():
                for node in scene.get("nodes", []):
                    fp = node.get("dialog_file_path", "")
                    if fp and os.path.abspath(fp) == abs_old:
                        self.manager.update_item_properties(
                            node["id"],
                            {"name": new_stem, "dialog_file_path": new_path},
                        )

        self.refresh_directory()

    def _delete_selected_entries(self):
        paths = self._get_selected_paths()
        if not paths:
            return
        if len(paths) == 1:
            self._delete_entry(paths[0])
            return

        reply = QMessageBox.question(
            self,
            "Konfirmasi Hapus",
            f"Hapus {len(paths)} item terpilih?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            for full_path in paths:
                self._remove_single_path(full_path)
            self.refresh_directory()

    def _cleanup_deleted_asset_references(self, target_path: str):
        """
        Hapus node dari Hierarchy (beserta seluruh child-nya), kosongkan referensi gambar
        di Inspector, dan bersihkan riwayat Undo/Redo agar item tidak kembali saat Ctrl+Z.
        """
        abs_target = os.path.abspath(target_path)
        lower_target = abs_target.lower()
        base_name = os.path.basename(abs_target)
        stem, ext = os.path.splitext(base_name)
        deleted_ids = []

        # 1. File Scene (.novscene) dihapus -> hapus scene dari manager/hierarchy
        if ext.lower() == SCENE_EXT and hasattr(self.manager, "find_scene_by_name"):
            scene = self.manager.find_scene_by_name(stem)
            if scene:
                deleted_ids.append(scene["id"])
                self.manager.delete_item(scene["id"])

        # 2. File Dialog (.dialog.json) dihapus -> hapus parent dialog_box beserta semua child-nya
        elif lower_target.endswith(DIALOG_EXT):
            dialog_id = None
            if os.path.isfile(abs_target):
                try:
                    with open(abs_target, "r", encoding="utf-8") as f:
                        payload = json.load(f)
                    if isinstance(payload, dict):
                        dialog_id = payload.get("id")
                except Exception:
                    pass

            for scene in list(self.manager.scenes.values()):
                for node in list(scene.get("nodes", [])):
                    node_fp = node.get("dialog_file_path", "")
                    match_path = bool(node_fp and os.path.abspath(node_fp) == abs_target)
                    match_id = bool(dialog_id and node.get("id") == dialog_id)
                    if match_path or match_id:
                        deleted_ids.append(node["id"])

            for nid in deleted_ids:
                self.manager.delete_item(nid)

        # 3. File Gambar dihapus -> kosongkan bg_image_path (Scene) & image_path (Panel/Node)
        elif ext.lower() in IMAGE_EXTS:
            for scene in list(self.manager.scenes.values()):
                bg_path = scene.get("bg_image_path", "")
                if bg_path and os.path.abspath(bg_path) == abs_target:
                    self.manager.update_item_properties(scene["id"], {"bg_image_path": ""})

                for node in list(scene.get("nodes", [])):
                    img_path = node.get("image_path", "")
                    if img_path and os.path.abspath(img_path) == abs_target:
                        self.manager.update_item_properties(node["id"], {"image_path": ""})

        # Bersihkan seluruh riwayat Undo/Redo agar aset/node yang sudah dihapus permanen tidak bisa kembali
        if hasattr(self.manager, "purge_deleted_file_from_history"):
            self.manager.purge_deleted_file_from_history(
                deleted_paths=[abs_target],
                deleted_ids=deleted_ids,
            )

    def _remove_single_path(self, full_path: str):
        if not os.path.exists(full_path):
            return

        if os.path.isdir(full_path):
            for root, _, files in os.walk(full_path):
                for fname in files:
                    self._cleanup_deleted_asset_references(os.path.join(root, fname))
            shutil.rmtree(full_path, ignore_errors=True)
        else:
            self._cleanup_deleted_asset_references(full_path)
            if os.path.exists(full_path):
                os.remove(full_path)

    def _delete_entry(self, full_path: str):
        base_name = os.path.basename(full_path)
        reply = QMessageBox.question(
            self,
            "Konfirmasi Hapus",
            f"Hapus '{base_name}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self._remove_single_path(full_path)
            self.refresh_directory()