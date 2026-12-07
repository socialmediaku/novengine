# /components/panels/inspector_panel.py
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QComboBox, QSizePolicy, QFrame, QLineEdit, QPushButton, QCheckBox
)

from components.functions.add_item import RESOLUTION_PRESETS
from components.functions.animation_templates import (
    ANIMATION_MIME_TYPE, apply_animation_template_to_node
)
from components.functions.inspector.animation_section import AnimationSection
from components.items.scene_item import SceneInspectorSection
from components.items.panel_item import PanelInspectorSection
from components.items.text_item import TextInspectorSection
from components.items.text_pro_item import is_text_pro_type, TextProInspectorSection


INSPECTOR_STYLESHEET = """
QWidget#InspectorRoot, QWidget#InspectorContent {
    background-color: #1e1e20;
    color: #d4d4d8;
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
}

QWidget#InspectorHeader {
    background-color: #242427;
    border-bottom: 1px solid #2e2e32;
}

QLabel {
    color: #a1a1aa;
    background: transparent;
}

QLineEdit, QSpinBox, QComboBox, QTextEdit {
    background-color: #27272a;
    border: 1px solid #35353a;
    border-radius: 5px;
    color: #e4e4e7;
    padding: 3px 7px;
    min-height: 22px;
    selection-background-color: #3f3f46;
}

QLineEdit:hover, QSpinBox:hover, QComboBox:hover, QTextEdit:hover {
    border: 1px solid #48484f;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #3b82f6;
    background-color: #2a2a2e;
}

QSpinBox::up-button, QSpinBox::down-button {
    width: 14px;
    border: none;
    background: transparent;
}

QComboBox::drop-down {
    border: none;
    width: 18px;
}

QComboBox QAbstractItemView {
    background-color: #27272a;
    border: 1px solid #3c3c42;
    color: #e4e4e7;
    selection-background-color: #3a3a40;
    outline: none;
}

QPushButton {
    background-color: #2b2b2f;
    border: 1px solid #3a3a40;
    border-radius: 5px;
    color: #d4d4d8;
    padding: 3px 8px;
    min-height: 22px;
}

QPushButton:hover {
    background-color: #343439;
    border: 1px solid #4b4b52;
    color: #f4f4f5;
}

QPushButton:pressed {
    background-color: #232326;
}

QPushButton:checked {
    background-color: #3f3f46;
    border: 1px solid #63636e;
    color: #ffffff;
    font-weight: 600;
}

QPushButton:disabled {
    background-color: #222225;
    border: 1px solid #2c3030;
    color: #52525b;
}

QCheckBox {
    color: #d4d4d8;
    spacing: 6px;
}

QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border-radius: 4px;
    border: 1px solid #45454b;
    background-color: #27272a;
}

QCheckBox::indicator:hover {
    border: 1px solid #60a5fa;
}

QCheckBox::indicator:checked {
    background-color: #3b82f6;
    border: 1px solid #60a5fa;
}

QScrollArea {
    background-color: #1e1e20;
    border: none;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 1px 2px 1px;
}

QScrollBar::handle:vertical {
    background: #38383e;
    border-radius: 3px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #4e4e56;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
"""


class DialogSequenceInspectorSection(QWidget):
    """
    Inspector khusus untuk Dialog Sequence Container (Empty GameObject / Wadah Sequence).
    Otomatis menyegarkan daftar elemen child/descendant setiap kali ada item baru ditambahkan,
    dipindahkan ke dalam dialog, diubah namanya, atau dihapus.
    """

    def __init__(self, item_data: dict, item_manager, parent=None):
        super().__init__(parent)
        self.item_data = item_data
        self.item_id = item_data.get("id", "")
        self.manager = item_manager
        self._syncing = False
        self._children_signature = ""
        self._connected_signals = []

        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # --- Kartu Identitas Sequence ---
        card_info = QFrame()
        card_info.setStyleSheet(
            "QFrame { background-color: #242427; border: 1px solid #2f2f35; border-radius: 6px; }"
        )
        info_lay = QVBoxLayout(card_info)
        info_lay.setContentsMargins(10, 10, 10, 10)
        info_lay.setSpacing(8)

        lbl_sec = QLabel("DIALOG SEQUENCE CONTAINER")
        lbl_sec.setStyleSheet(
            "color: #a1a1aa; font-size: 10px; font-weight: 700; letter-spacing: 0.6px; border: none;"
        )
        info_lay.addWidget(lbl_sec)

        row_name = QHBoxLayout()
        row_name.setSpacing(8)
        lbl_name = QLabel("Name")
        lbl_name.setFixedWidth(54)
        lbl_name.setStyleSheet("border: none;")
        self.edit_name = QLineEdit()
        self.edit_name.editingFinished.connect(self._on_name_edited)
        row_name.addWidget(lbl_name)
        row_name.addWidget(self.edit_name, 1)
        info_lay.addLayout(row_name)

        row_vis = QHBoxLayout()
        row_vis.setSpacing(8)
        lbl_vis = QLabel("Active")
        lbl_vis.setFixedWidth(54)
        lbl_vis.setStyleSheet("border: none;")
        self.chk_visible = QCheckBox("Tampilkan Sequence di Viewport")
        self.chk_visible.toggled.connect(self._on_visible_toggled)
        row_vis.addWidget(lbl_vis)
        row_vis.addWidget(self.chk_visible, 1)
        info_lay.addLayout(row_vis)

        self.lbl_seq_order = QLabel("Sequence Order: #1")
        self.lbl_seq_order.setStyleSheet(
            "color: #a1a1aa; background-color: #1e1e20; border: 1px solid #323238; "
            "border-radius: 4px; padding: 4px 8px; font-size: 11px;"
        )
        info_lay.addWidget(self.lbl_seq_order)

        layout.addWidget(card_info)

        # --- Kartu Daftar Child Nodes di dalam Dialog ---
        card_children = QFrame()
        card_children.setStyleSheet(
            "QFrame { background-color: #242427; border: 1px solid #2f2f35; border-radius: 6px; }"
        )
        child_lay = QVBoxLayout(card_children)
        child_lay.setContentsMargins(10, 10, 10, 10)
        child_lay.setSpacing(6)

        lbl_child_title = QLabel("ELEMEN DI DALAM SEQUENCE")
        lbl_child_title.setStyleSheet(
            "color: #a1a1aa; font-size: 10px; font-weight: 700; letter-spacing: 0.6px; border: none;"
        )
        child_lay.addWidget(lbl_child_title)

        lbl_hint = QLabel(
            "Wadah ini tidak memiliki ukuran (Width/Height) maupun kotak visual. "
            "Pilih elemen di bawah untuk mengatur posisi, ukuran, gambar, dan teks:"
        )
        lbl_hint.setWordWrap(True)
        lbl_hint.setStyleSheet("color: #71717a; font-size: 10px; border: none;")
        child_lay.addWidget(lbl_hint)

        self.children_container = QVBoxLayout()
        self.children_container.setContentsMargins(0, 2, 0, 0)
        self.children_container.setSpacing(4)
        child_lay.addLayout(self.children_container)

        layout.addWidget(card_children)

        # --- Applied Animations (Modular) ---
        self.animation_section = AnimationSection(self.item_data, self.manager)
        layout.addWidget(self.animation_section)

        self._bind_manager_signals()
        self.sync_from_data(force_rebuild_children=True)

    def _bind_manager_signals(self):
        """Menghubungkan sinyal perubahan struktur scene/hierarchy agar daftar child selalu real-time."""
        candidate_signals = (
            "node_updated",
            "item_added",
            "node_added",
            "item_deleted",
            "item_removed",
            "node_deleted",
            "hierarchy_changed",
            "scene_updated",
        )
        for sig_name in candidate_signals:
            sig = getattr(self.manager, sig_name, None)
            if sig is not None and hasattr(sig, "connect"):
                try:
                    sig.connect(self._on_hierarchy_or_node_changed)
                    self._connected_signals.append(sig)
                except Exception:
                    pass

    def closeEvent(self, event):
        self._unbind_manager_signals()
        super().closeEvent(event)

    def deleteLater(self):
        self._unbind_manager_signals()
        super().deleteLater()

    def _unbind_manager_signals(self):
        for sig in self._connected_signals:
            try:
                sig.disconnect(self._on_hierarchy_or_node_changed)
            except Exception:
                pass
        self._connected_signals.clear()

    def _on_hierarchy_or_node_changed(self, *args):
        if self._syncing:
            return
        self.sync_from_data()

    def dragEnterEvent(self, event):
        self.animation_section.dragEnterEvent(event)

    def dragMoveEvent(self, event):
        self.animation_section.dragMoveEvent(event)

    def dropEvent(self, event):
        self.animation_section.dropEvent(event)

    def _on_name_edited(self):
        if self._syncing:
            return
        new_name = self.edit_name.text().strip()
        if new_name and new_name != self.item_data.get("name"):
            self.manager.update_item_properties(self.item_id, {"name": new_name})

    def _on_visible_toggled(self, checked: bool):
        if self._syncing:
            return
        self.manager.update_item_properties(self.item_id, {"visible": checked})

    def _collect_descendants(self) -> list[tuple[dict, int]]:
        scene_id = self.item_data.get("scene_id")
        scene = self.manager.scenes.get(scene_id)
        if not scene:
            return []

        nodes = scene.get("nodes", [])
        result = []

        def _walk(parent_id: str, depth: int):
            for n in nodes:
                if n.get("parent_id") == parent_id:
                    result.append((n, depth))
                    _walk(n.get("id"), depth + 1)

        _walk(self.item_id, 0)
        return result

    def _get_sequence_position_text(self) -> str:
        scene_id = self.item_data.get("scene_id")
        scene = self.manager.scenes.get(scene_id)
        if not scene:
            return "Sequence Order: -"
        seq = scene.get("dialog_sequence", [])
        for idx, step in enumerate(seq):
            if step.get("dialog_id") == self.item_id:
                return f"Sequence Order: #{idx + 1} dari {len(seq)} Dialog"
        dialog_boxes = [
            n for n in reversed(scene.get("nodes", [])) if n.get("type") == "dialog_box"
        ]
        for idx, box in enumerate(dialog_boxes):
            if box.get("id") == self.item_id:
                return f"Sequence Order: #{idx + 1} dari {len(dialog_boxes)} Dialog"
        return "Sequence Order: -"

    def _rebuild_children_list(self, descendants: list[tuple[dict, int]]):
        while self.children_container.count():
            item = self.children_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not descendants:
            lbl_none = QLabel("Belum ada elemen child di dalam sequence ini.")
            lbl_none.setStyleSheet("color: #71717a; font-size: 10px; border: none;")
            self.children_container.addWidget(lbl_none)
            return

        for child_node, depth in descendants:
            cid = child_node.get("id")
            cname = child_node.get("name", "Element")
            ctype = child_node.get("type", "")
            prefix = "   ↳ " * depth
            btn = QPushButton(f"{prefix}{cname}  ({ctype})")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { text-align: left; padding: 4px 8px; font-size: 11px; }"
            )
            btn.clicked.connect(
                lambda _=False, target_id=cid: self.manager.select_item_by_id(target_id)
            )
            self.children_container.addWidget(btn)

    def sync_from_data(self, force_rebuild_children: bool = False):
        latest = self.manager.get_item_by_id(self.item_id)
        if latest:
            self.item_data = latest

        self._syncing = True
        try:
            if not self.edit_name.hasFocus():
                self.edit_name.setText(self.item_data.get("name", "Dialog Template"))
            self.chk_visible.setChecked(bool(self.item_data.get("visible", True)))
            self.lbl_seq_order.setText(self._get_sequence_position_text())

            descendants = self._collect_descendants()
            new_sig = "|".join(
                f"{n.get('id')}:{n.get('name')}:{n.get('type')}:{d}"
                for n, d in descendants
            )
            if force_rebuild_children or new_sig != self._children_signature:
                self._children_signature = new_sig
                self._rebuild_children_list(descendants)

            self.animation_section.sync_from_data(self.item_data)
        finally:
            self._syncing = False


class InspectorPanel(QWidget):
    """Panel Inspector minimalis, modern, dan responsif dengan palet netral yang nyaman dilihat."""

    def __init__(self, item_manager, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.current_section = None
        self.setObjectName("InspectorRoot")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAcceptDrops(True)
        self.setStyleSheet(INSPECTOR_STYLESHEET)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header Bar: Judul Inspector & Resolusi Project
        header_bar = QWidget()
        header_bar.setObjectName("InspectorHeader")
        header_lay = QVBoxLayout(header_bar)
        header_lay.setContentsMargins(12, 8, 12, 8)
        header_lay.setSpacing(6)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(6)

        lbl_title = QLabel("INSPECTOR")
        lbl_title.setStyleSheet(
            "color: #8e8e98; font-size: 10px; font-weight: 700; letter-spacing: 0.8px;"
        )
        title_row.addWidget(lbl_title)
        title_row.addStretch(1)

        self.lbl_type_badge = QLabel("No Selection")
        self.lbl_type_badge.setStyleSheet(
            "background-color: #29292d; color: #9ca3af; border: 1px solid #34343a; "
            "border-radius: 4px; padding: 1px 6px; font-size: 10px;"
        )
        title_row.addWidget(self.lbl_type_badge)
        header_lay.addLayout(title_row)

        res_row = QHBoxLayout()
        res_row.setContentsMargins(0, 0, 0, 0)
        res_row.setSpacing(8)

        lbl_res = QLabel("Canvas")
        lbl_res.setStyleSheet("color: #9ca3af; font-size: 11px;")
        res_row.addWidget(lbl_res)

        self.combo_res = QComboBox()
        self.combo_res.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for label, w, h in RESOLUTION_PRESETS:
            self.combo_res.addItem(label, (w, h))
        self.combo_res.currentIndexChanged.connect(self._on_resolution_changed)
        res_row.addWidget(self.combo_res, 1)

        header_lay.addLayout(res_row)
        main_layout.addWidget(header_bar)

        # Scroll Area Responsif untuk Properti Item Terpilih
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setAcceptDrops(True)

        self.content_widget = QWidget()
        self.content_widget.setObjectName("InspectorContent")
        self.content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.content_widget.setAcceptDrops(True)

        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(12, 10, 12, 14)
        self.content_layout.setSpacing(10)

        # Empty State Card yang rapi dan tidak mencolok
        self.empty_card = QFrame()
        self.empty_card.setStyleSheet(
            "QFrame { background-color: #232326; border: 1px solid #2e2e33; border-radius: 6px; }"
        )
        empty_lay = QVBoxLayout(self.empty_card)
        empty_lay.setContentsMargins(14, 18, 14, 18)
        empty_lay.setSpacing(4)

        lbl_empty_title = QLabel("Tidak ada item terpilih")
        lbl_empty_title.setAlignment(Qt.AlignCenter)
        lbl_empty_title.setStyleSheet("color: #b4b4bc; font-size: 11px; font-weight: 600; border: none;")
        empty_lay.addWidget(lbl_empty_title)

        self.lbl_empty = QLabel("Pilih Scene, Panel, Dialog, atau Text pada Hierarchy maupun kanvas untuk mengatur propertinya.")
        self.lbl_empty.setWordWrap(True)
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #71717a; font-size: 11px; border: none;")
        empty_lay.addWidget(self.lbl_empty)

        self.content_layout.addWidget(self.empty_card)
        self.content_layout.addStretch(1)

        self.scroll_area.setWidget(self.content_widget)
        main_layout.addWidget(self.scroll_area, 1)

        # Sinyal dari ItemManager (termasuk project_reloaded saat Undo / Redo)
        self.manager.item_selected.connect(self.load_item)
        self.manager.node_updated.connect(self._on_node_updated)
        self.manager.selection_cleared.connect(self.clear_inspector)
        self.manager.resolution_changed.connect(self._sync_resolution_combo)
        self.manager.project_reloaded.connect(self._on_project_reloaded)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE) and self.manager.selected_item_id:
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE) and self.manager.selected_item_id:
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE) and self.manager.selected_item_id:
            raw = bytes(event.mimeData().data(ANIMATION_MIME_TYPE)).decode("utf-8")
            tpl_id = json.loads(raw).get("template_id")
            if apply_animation_template_to_node(self.manager, self.manager.selected_item_id, tpl_id):
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _on_resolution_changed(self, idx: int):
        data = self.combo_res.itemData(idx)
        if data:
            w, h = data
            if (w, h) != (self.manager.canvas_width, self.manager.canvas_height):
                self.manager.set_resolution(w, h)

    def _sync_resolution_combo(self, width: int, height: int):
        self.combo_res.blockSignals(True)
        for i in range(self.combo_res.count()):
            if self.combo_res.itemData(i) == (width, height):
                self.combo_res.setCurrentIndex(i)
                break
        self.combo_res.blockSignals(False)

    def _is_dialog_container(self, item_data: dict) -> bool:
        if item_data.get("type") != "dialog_box":
            return False
        return bool(
            item_data.get("is_container")
            or item_data.get("empty_object")
            or item_data.get("render_box") is False
            or int(item_data.get("width", 1)) == 0
        )

    def _format_type_badge(self, item_data: dict) -> str:
        item_type = item_data.get("type", "")
        role = item_data.get("role", "")
        if self._is_dialog_container(item_data):
            return "Dialog Sequence"
        labels = {
            "scene": "Scene",
            "panel": "Panel",
            "dialog_box": "Dialog Box",
            "text": "Text",
            "single_text_pro": "Text Pro",
        }
        if item_type == "single_text_pro" and role in ("dialog_name", "dialog_text"):
            return "Text Pro · Dialog"
        return labels.get(item_type, item_type.replace("_", " ").title() or "Item")

    def _clear_section_widget(self):
        if self.current_section is not None:
            self.content_layout.removeWidget(self.current_section)
            self.current_section.deleteLater()
            self.current_section = None

    def clear_inspector(self):
        self._clear_section_widget()
        self.lbl_type_badge.setText("No Selection")
        self.empty_card.setVisible(True)

    def load_item(self, item_data: dict):
        if not item_data:
            self.clear_inspector()
            return

        self._clear_section_widget()
        self.empty_card.setVisible(False)
        self.lbl_type_badge.setText(self._format_type_badge(item_data))

        item_type = item_data.get("type", "")
        if item_type == "scene":
            self.current_section = SceneInspectorSection(item_data, self.manager)
        elif self._is_dialog_container(item_data):
            self.current_section = DialogSequenceInspectorSection(item_data, self.manager)
        elif item_type == "panel":
            self.current_section = PanelInspectorSection(item_data, self.manager)
        elif is_text_pro_type(item_type):
            self.current_section = TextProInspectorSection(item_data, self.manager)
        elif item_type in ("text", "dialog_box"):
            self.current_section = TextInspectorSection(item_data, self.manager)

        if self.current_section is not None:
            self.content_layout.insertWidget(0, self.current_section)

    def _on_node_updated(self, item_data: dict):
        if self.current_section is None:
            return
        if self.current_section.item_id == item_data.get("id"):
            self.lbl_type_badge.setText(self._format_type_badge(item_data))
            self.current_section.sync_from_data()
        elif isinstance(self.current_section, DialogSequenceInspectorSection):
            # Jika child/descendant baru ditambahkan, dipindah parent-nya, atau diubah namanya
            self.current_section.sync_from_data()

    def _on_project_reloaded(self):
        sel_id = self.manager.selected_item_id
        if sel_id:
            latest = self.manager.get_item_by_id(sel_id)
            if latest:
                self.load_item(latest)
                return
        self.clear_inspector()