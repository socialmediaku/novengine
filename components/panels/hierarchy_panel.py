# /components/panels/hierarchy_panel.py
import json
from PySide6.QtCore import Qt, QRect, QSize, QTimer
from PySide6.QtGui import QIcon, QPainter, QColor, QKeySequence
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QMenu, QAbstractItemView,
    QStyledItemDelegate, QStyle
)

from components.functions.animation_templates import (
    ANIMATION_MIME_TYPE, apply_animation_template_to_node
)
from components.functions.hierarchy.duplikasi import (
    HierarchyClipboardController,
    duplicate_hierarchy_item,
)
from img.icons.scripticon.hierarchy_icons import (
    resolve_hierarchy_node_icon,
    paint_eye_visibility_icon,
)

ROLE_ITEM_ID = Qt.UserRole
ROLE_ITEM_TYPE = Qt.UserRole + 1
ROLE_ITEM_VISIBLE = Qt.UserRole + 2


class HierarchyItemDelegate(QStyledItemDelegate):
    """Delegate kustom untuk meredupkan teks item yang di-hide dan memanggil renderer ikon mata."""

    EYE_BTN_WIDTH = 28

    def __init__(self, tree_widget, parent=None):
        super().__init__(parent)
        self.tree = tree_widget

    def eye_rect_for_option(self, option) -> QRect:
        full_right = self.tree.viewport().width()
        r = option.rect
        return QRect(full_right - self.EYE_BTN_WIDTH, r.top(), self.EYE_BTN_WIDTH - 2, r.height())

    def paint(self, painter: QPainter, option, index):
        own_visible = index.data(ROLE_ITEM_VISIBLE)
        if own_visible is None:
            own_visible = True

        effectively_visible = bool(own_visible)
        parent_idx = index.parent()
        while parent_idx.isValid() and effectively_visible:
            if parent_idx.data(ROLE_ITEM_VISIBLE) is False:
                effectively_visible = False
                break
            parent_idx = parent_idx.parent()

        opt = option
        self.initStyleOption(opt, index)
        opt.rect = opt.rect.adjusted(0, 0, -self.EYE_BTN_WIDTH, 0)

        if not effectively_visible:
            opt.palette.setColor(opt.palette.ColorRole.Text, QColor("#6e6e6e"))
            opt.palette.setColor(opt.palette.ColorRole.HighlightedText, QColor("#9a9a9a"))

        super().paint(painter, opt, index)

        paint_eye_visibility_icon(
            painter=painter,
            rect=self.eye_rect_for_option(option),
            own_visible=bool(own_visible),
            effectively_visible=effectively_visible,
            is_hovered=bool(option.state & QStyle.State_MouseOver),
            is_selected=bool(option.state & QStyle.State_Selected),
        )


class HierarchyTreeWidget(QTreeWidget):
    """QTreeWidget dengan drag-and-drop urutan layer, nesting, Copy/Paste, Delete, & klik Hide/Unhide di kanan."""

    def __init__(self, hierarchy_panel, parent=None):
        super().__init__(parent)
        self.hierarchy_panel = hierarchy_panel
        self.setHeaderHidden(True)
        self.setIndentation(16)
        self.setIconSize(QSize(16, 16))
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setMouseTracking(True)

        self._delegate = HierarchyItemDelegate(self, self)
        self.setItemDelegate(self._delegate)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item:
                eye_left = self.viewport().width() - HierarchyItemDelegate.EYE_BTN_WIDTH
                if pos.x() >= eye_left:
                    item_id = item.data(0, ROLE_ITEM_ID)
                    if item_id:
                        self.hierarchy_panel.toggle_item_visibility(item_id)
                        event.accept()
                        return
        super().mousePressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
            return

        super().dragMoveEvent(event)
        target_item = self.itemAt(event.position().toPoint())
        drop_pos = self.dropIndicatorPosition()
        if drop_pos == QAbstractItemView.OnViewport:
            event.ignore()
        elif target_item and target_item.data(0, ROLE_ITEM_TYPE) == "scene":
            if drop_pos == QAbstractItemView.AboveItem:
                event.ignore()

    def dropEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            target_item = self.itemAt(event.position().toPoint())
            if target_item:
                target_id = target_item.data(0, ROLE_ITEM_ID)
                raw = bytes(event.mimeData().data(ANIMATION_MIME_TYPE)).decode("utf-8")
                tpl_id = json.loads(raw).get("template_id")
                if apply_animation_template_to_node(self.hierarchy_panel.manager, target_id, tpl_id):
                    self.hierarchy_panel.manager.select_item_by_id(target_id)
                    event.acceptProposedAction()
                    return

        dragged_item = self.currentItem()
        if not dragged_item or dragged_item.data(0, ROLE_ITEM_TYPE) == "scene":
            event.ignore()
            return

        super().dropEvent(event)

        # Jika Qt menjatuhkan item di top-level (garis panjang sejajar Scene),
        # otomatis masukkan ke dalam Scene tepat di atasnya sebagai anak Scene.
        for top_idx in range(self.topLevelItemCount()):
            top_item = self.topLevelItem(top_idx)
            if top_item and top_item.data(0, ROLE_ITEM_TYPE) != "scene":
                target_scene = None
                for back_idx in range(top_idx - 1, -1, -1):
                    cand = self.topLevelItem(back_idx)
                    if cand and cand.data(0, ROLE_ITEM_TYPE) == "scene":
                        target_scene = cand
                        break
                if target_scene is None and self.topLevelItemCount() > 0:
                    for fwd_idx in range(self.topLevelItemCount()):
                        cand = self.topLevelItem(fwd_idx)
                        if cand and cand.data(0, ROLE_ITEM_TYPE) == "scene":
                            target_scene = cand
                            break
                if target_scene is not None:
                    orphan = self.takeTopLevelItem(top_idx)
                    if orphan is not None:
                        target_scene.insertChild(0, orphan)
                        target_scene.setExpanded(True)
                        self.setCurrentItem(orphan)
                break

        QTimer.singleShot(0, self.hierarchy_panel.on_tree_reordered)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy):
            self.hierarchy_panel.clipboard_ctrl.copy_selected()
            event.accept()
            return

        if event.matches(QKeySequence.Paste):
            self.hierarchy_panel.clipboard_ctrl.paste_copied()
            event.accept()
            return

        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            curr = self.currentItem()
            target_id = curr.data(0, ROLE_ITEM_ID) if curr else self.hierarchy_panel.manager.selected_item_id
            if target_id:
                self.hierarchy_panel.delete_node_by_id(target_id)
                event.accept()
                return

        if event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_Z:
                if event.modifiers() & Qt.ShiftModifier:
                    self.hierarchy_panel.manager.redo()
                else:
                    self.hierarchy_panel.manager.undo()
                event.accept()
                return
            elif event.key() == Qt.Key_Y:
                self.hierarchy_panel.manager.redo()
                event.accept()
                return
        super().keyPressEvent(event)


class HierarchyPanel(QWidget):
    """Panel Hierarchy: menampilkan Scene & node anaknya, ikon custom kiri, tombol Hide/Unhide kanan, Copy/Paste, & sinkron Undo/Redo."""

    def __init__(self, item_manager, load_pixmap_fn, load_icon_fn=None, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.load_pixmap = load_pixmap_fn
        self.load_icon = load_icon_fn
        self._is_syncing = False
        self.tree_items = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(28)
        header.setStyleSheet("background-color: #2d2d30; border-bottom: 1px solid #191919;")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(8, 2, 6, 2)
        h_layout.setSpacing(4)

        lbl_title = QLabel("Scene Hierarchy")
        lbl_title.setStyleSheet("color: #cccccc; font-size: 11px; font-weight: bold; background: transparent;")
        h_layout.addWidget(lbl_title)
        h_layout.addStretch(1)

        btn_add = QPushButton("+ Add")
        btn_add.setFixedHeight(22)
        btn_add.setStyleSheet("font-size: 11px; padding: 0 8px;")
        btn_add.clicked.connect(lambda: self._show_add_menu(btn_add.mapToGlobal(btn_add.rect().bottomLeft())))
        h_layout.addWidget(btn_add)

        layout.addWidget(header)

        self.tree = HierarchyTreeWidget(self)
        self.tree.itemSelectionChanged.connect(self._on_tree_selection_changed)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._open_context_menu)
        layout.addWidget(self.tree)

        # Pengontrol Copy (Ctrl+C) dan Paste (Ctrl+V)
        self.clipboard_ctrl = HierarchyClipboardController(self.tree, self.manager)

        self.manager.scene_created.connect(self._on_scene_created)
        self.manager.node_added.connect(self._on_node_added)
        self.manager.node_updated.connect(self._on_node_updated)
        self.manager.item_deleted.connect(self._on_item_deleted)
        self.manager.item_selected.connect(self._on_item_selected)
        self.manager.selection_cleared.connect(self._on_selection_cleared)
        if hasattr(self.manager, "project_reloaded"):
            self.manager.project_reloaded.connect(self._rebuild_all_trees)
        if hasattr(self.manager, "nodes_reordered"):
            self.manager.nodes_reordered.connect(lambda _: self._rebuild_all_trees())

        self._rebuild_all_trees()

    def _resolve_item_icon(self, item_type: str) -> QIcon:
        return resolve_hierarchy_node_icon(
            item_type=item_type,
            load_icon_fn=self.load_icon,
            icons_dir="img/icons",
        )

    def _create_tree_item(self, item_data: dict) -> QTreeWidgetItem:
        item = QTreeWidgetItem([item_data.get("name", "Item")])
        item_id = item_data["id"]
        item_type = item_data.get("type", "panel")
        is_visible = bool(item_data.get("visible", True))

        item.setData(0, ROLE_ITEM_ID, item_id)
        item.setData(0, ROLE_ITEM_TYPE, item_type)
        item.setData(0, ROLE_ITEM_VISIBLE, is_visible)
        item.setIcon(0, self._resolve_item_icon(item_type))

        if item_type == "scene":
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled)
        else:
            item.setFlags(
                Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled
            )

        self.tree_items[item_id] = item
        return item

    def toggle_item_visibility(self, item_id: str):
        """Mengubah status Hide / Unhide item tanpa menimpa status milik child-nya."""
        target = self.manager.get_item_by_id(item_id)
        if not target:
            return

        new_vis = not bool(target.get("visible", True))
        self.manager.update_item_properties(item_id, {"visible": new_vis}, record_history=True)

        tree_item = self.tree_items.get(item_id)
        if tree_item:
            tree_item.setData(0, ROLE_ITEM_VISIBLE, new_vis)
        self.tree.viewport().update()

    def _rebuild_all_trees(self):
        if self._is_syncing:
            return
        self._is_syncing = True
        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            self.tree_items.clear()

            for scene_id, scene_data in self.manager.scenes.items():
                scene_tree_item = self._create_tree_item(scene_data)
                self.tree.addTopLevelItem(scene_tree_item)

                nodes = scene_data.get("nodes", [])
                node_widgets = {}
                for node in nodes:
                    node_widgets[node["id"]] = self._create_tree_item(node)

                for node in nodes:
                    n_item = node_widgets[node["id"]]
                    parent_id = node.get("parent_id") or scene_id
                    parent_item = node_widgets.get(parent_id, scene_tree_item)
                    parent_item.addChild(n_item)

                scene_tree_item.setExpanded(True)
                for nw in node_widgets.values():
                    nw.setExpanded(True)

            sel_id = self.manager.selected_item_id
            if sel_id and sel_id in self.tree_items:
                self.tree.setCurrentItem(self.tree_items[sel_id])
        finally:
            self.tree.blockSignals(False)
            self._is_syncing = False

    def _on_scene_created(self, scene_data: dict):
        if scene_data["id"] in self.tree_items:
            return
        self._is_syncing = True
        self.tree.blockSignals(True)
        try:
            scene_item = self._create_tree_item(scene_data)
            self.tree.addTopLevelItem(scene_item)
            scene_item.setExpanded(True)
            self.tree.setCurrentItem(scene_item)
        finally:
            self.tree.blockSignals(False)
            self._is_syncing = False

    def _on_node_added(self, scene_id: str, node_data: dict):
        if node_data["id"] in self.tree_items:
            return
        scene_item = self.tree_items.get(scene_id)
        if not scene_item:
            self._rebuild_all_trees()
            return

        self._is_syncing = True
        self.tree.blockSignals(True)
        try:
            parent_id = node_data.get("parent_id") or scene_id
            parent_item = self.tree_items.get(parent_id, scene_item)

            node_item = self._create_tree_item(node_data)
            parent_item.insertChild(0, node_item)

            # Bangun seluruh sub-tree keturunan (child, grandchild seperti single_text_pro, dst.)
            scene_data = self.manager.scenes.get(scene_id, {})
            all_nodes = scene_data.get("nodes", [])
            children_by_parent = {}
            for n in all_nodes:
                children_by_parent.setdefault(n.get("parent_id"), []).append(n)

            def _attach_descendants(curr_node_id: str, curr_tree_item: QTreeWidgetItem):
                for child_node in children_by_parent.get(curr_node_id, []):
                    cid = child_node["id"]
                    if cid in self.tree_items:
                        c_item = self.tree_items[cid]
                    else:
                        c_item = self._create_tree_item(child_node)
                        curr_tree_item.addChild(c_item)
                    c_item.setExpanded(True)
                    _attach_descendants(cid, c_item)

            _attach_descendants(node_data["id"], node_item)

            parent_item.setExpanded(True)
            node_item.setExpanded(True)
            self.tree.setCurrentItem(node_item)
        finally:
            self.tree.blockSignals(False)
            self._is_syncing = False

    def _on_node_updated(self, item_data: dict):
        item = self.tree_items.get(item_data.get("id"))
        if item:
            new_name = item_data.get("name", "")
            if item.text(0) != new_name:
                item.setText(0, new_name)
            is_visible = bool(item_data.get("visible", True))
            if item.data(0, ROLE_ITEM_VISIBLE) != is_visible:
                item.setData(0, ROLE_ITEM_VISIBLE, is_visible)
                self.tree.viewport().update()

    def delete_node_by_id(self, item_id: str):
        if not item_id:
            return
        deleted = self.manager.delete_item(item_id)
        if deleted or item_id in self.tree_items:
            self._rebuild_all_trees()

    def _on_item_deleted(self, item_id: str, item_type: str):
        self._rebuild_all_trees()

    def _on_item_selected(self, item_data: dict):
        if self._is_syncing:
            return
        item = self.tree_items.get(item_data.get("id"))
        if item and self.tree.currentItem() is not item:
            self._is_syncing = True
            self.tree.blockSignals(True)
            try:
                self.tree.setCurrentItem(item)
            finally:
                self.tree.blockSignals(False)
                self._is_syncing = False

    def _on_selection_cleared(self):
        self._is_syncing = True
        self.tree.blockSignals(True)
        try:
            self.tree.clearSelection()
            self.tree.setCurrentItem(None)
        finally:
            self.tree.blockSignals(False)
            self._is_syncing = False

    def _on_tree_selection_changed(self):
        if self._is_syncing:
            return
        selected = self.tree.selectedItems()
        if not selected:
            return
        item_id = selected[0].data(0, ROLE_ITEM_ID)
        if item_id and item_id != self.manager.selected_item_id:
            self._is_syncing = True
            try:
                self.manager.select_item_by_id(item_id)
            finally:
                self._is_syncing = False

    def on_tree_reordered(self):
        if self._is_syncing:
            return

        scene_updates = []
        needs_rebuild = False

        for top_idx in range(self.tree.topLevelItemCount()):
            top_item = self.tree.topLevelItem(top_idx)
            if top_item is None or top_item.data(0, ROLE_ITEM_TYPE) != "scene":
                needs_rebuild = True
                break

            scene_id = top_item.data(0, ROLE_ITEM_ID)
            if not scene_id:
                needs_rebuild = True
                break

            ordered_entries = []

            def _collect(parent_widget: QTreeWidgetItem, parent_id: str):
                if parent_widget is None:
                    return
                for idx in range(parent_widget.childCount()):
                    child = parent_widget.child(idx)
                    if child is None:
                        continue
                    c_id = child.data(0, ROLE_ITEM_ID)
                    if c_id:
                        ordered_entries.append((c_id, parent_id))
                        _collect(child, c_id)

            _collect(top_item, scene_id)
            scene_updates.append((scene_id, ordered_entries))

        if needs_rebuild:
            self._rebuild_all_trees()
            return

        self._is_syncing = True
        try:
            for scene_id, ordered_entries in scene_updates:
                self.manager.sync_scene_tree_structure(scene_id, ordered_entries)
        finally:
            self._is_syncing = False

        self._rebuild_all_trees()

    def _show_add_menu(self, global_pos, target_scene_id: str = None):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #252526; border: 1px solid #3c3c3c; color: #d4d4d4; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background-color: #37373d; color: #ffffff; }
        """)
        menu.addAction("Add Scene", lambda: self.manager.add_item("scene"))
        menu.addSeparator()
        menu.addAction("Add Panel", lambda: self.manager.add_item("panel", target_scene_id=target_scene_id))
        menu.addAction("Add Dialog", lambda: self.manager.add_item("dialog", target_scene_id=target_scene_id))
        menu.addAction("Add Dialog Template", lambda: self.manager.add_item("dialog_template", target_scene_id=target_scene_id))
        menu.addSeparator()
        menu.addAction("Add Single Text", lambda: self.manager.add_item("single_text", target_scene_id=target_scene_id))
        menu.addAction("Add Single Text Pro", lambda: self.manager.add_item("single_text_pro", target_scene_id=target_scene_id))
        menu.exec(global_pos)

    def _open_context_menu(self, pos):
        clicked = self.tree.itemAt(pos)
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #252526; border: 1px solid #3c3c3c; color: #d4d4d4; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background-color: #37373d; color: #ffffff; }
        """)

        target_scene_id = self.manager.active_scene_id
        clicked_id = None
        if clicked:
            clicked_id = clicked.data(0, ROLE_ITEM_ID)
            item_type = clicked.data(0, ROLE_ITEM_TYPE)
            self.manager.select_item_by_id(clicked_id)
            if item_type == "scene":
                target_scene_id = clicked_id

        menu.addAction("Add Scene", lambda: self.manager.add_item("scene"))
        menu.addSeparator()
        menu.addAction("Add Panel", lambda: self.manager.add_item("panel", target_scene_id=target_scene_id))
        menu.addAction("Add Dialog", lambda: self.manager.add_item("dialog", target_scene_id=target_scene_id))
        menu.addAction("Add Dialog Template", lambda: self.manager.add_item("dialog_template", target_scene_id=target_scene_id))
        menu.addSeparator()
        menu.addAction("Add Single Text", lambda: self.manager.add_item("single_text", target_scene_id=target_scene_id))
        menu.addAction("Add Single Text Pro", lambda: self.manager.add_item("single_text_pro", target_scene_id=target_scene_id))

        act_copy = None
        act_paste = None
        act_duplicate = None
        act_toggle_vis = None
        act_delete = None

        if clicked_id or self.clipboard_ctrl._copied_item_id:
            menu.addSeparator()
            if clicked_id:
                act_copy = menu.addAction("Copy (Ctrl+C)")
            if self.clipboard_ctrl._copied_item_id:
                act_paste = menu.addAction("Paste (Ctrl+V)")
            if clicked_id:
                act_duplicate = menu.addAction("Duplicate")

        if clicked_id:
            menu.addSeparator()
            target_data = self.manager.get_item_by_id(clicked_id) or {}
            is_vis = bool(target_data.get("visible", True))
            act_toggle_vis = menu.addAction("Hide" if is_vis else "Unhide")
            act_delete = menu.addAction("Delete")

        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is not None:
            if chosen == act_copy and clicked_id:
                self.clipboard_ctrl.copy_selected()
            elif chosen == act_paste:
                self.clipboard_ctrl.paste_copied()
            elif chosen == act_duplicate and clicked_id:
                duplicate_hierarchy_item(self.manager, clicked_id, target_scene_id)
            elif chosen == act_toggle_vis and clicked_id:
                self.toggle_item_visibility(clicked_id)
            elif chosen == act_delete and clicked_id:
                self.delete_node_by_id(clicked_id)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy):
            self.clipboard_ctrl.copy_selected()
            event.accept()
            return

        if event.matches(QKeySequence.Paste):
            self.clipboard_ctrl.paste_copied()
            event.accept()
            return

        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.manager.selected_item_id:
            self.delete_node_by_id(self.manager.selected_item_id)
            event.accept()
            return
        super().keyPressEvent(event)