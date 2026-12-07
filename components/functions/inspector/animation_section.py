# /components/functions/inspector/animation_section.py
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QPushButton,
    QSizePolicy,
)

from components.functions.animation_templates import (
    ANIMATION_MIME_TYPE,
    apply_animation_template_to_node,
)
from components.functions.inspector import ScrubLabel, should_record_history


class AnimationDropZoneWidget(QWidget):
    """Area khusus di Inspector yang menerima drag-and-drop template animasi."""

    def __init__(self, item_id: str, manager, on_dropped=None, parent=None):
        super().__init__(parent)
        self.item_id = item_id
        self.manager = manager
        self.on_dropped = on_dropped
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            raw = bytes(event.mimeData().data(ANIMATION_MIME_TYPE)).decode("utf-8")
            tpl_id = json.loads(raw).get("template_id")
            if apply_animation_template_to_node(self.manager, self.item_id, tpl_id):
                if callable(self.on_dropped):
                    self.on_dropped()
                event.acceptProposedAction()
                return
        super().dropEvent(event)


class AnimationSection(QWidget):
    """
    Komponen UI Inspector modular untuk Applied Animations (Drag & Drop template animasi).
    Dapat dipakai ulang oleh Panel, Dialog Box, Dialog Text, Single Text, dan Text Pro.
    """

    def __init__(
        self,
        item_data: dict,
        manager,
        title: str = "Applied Animations",
        parent=None,
    ):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.manager = manager
        self._is_syncing = False
        self._anim_signature = ""

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        self.header_label = QLabel(title)
        self.header_label.setStyleSheet(
            "color: #cccccc; font-size: 11px; font-weight: bold; "
            "border-bottom: 1px solid #3c3c3c; padding-bottom: 3px; margin-top: 4px;"
        )
        root.addWidget(self.header_label)

        self.container = AnimationDropZoneWidget(
            self.item_id, self.manager, on_dropped=self.sync_from_data
        )
        self.container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.anim_layout = QVBoxLayout(self.container)
        self.anim_layout.setContentsMargins(0, 2, 0, 2)
        self.anim_layout.setSpacing(6)
        root.addWidget(self.container)

        self.rebuild(item_data)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            raw = bytes(event.mimeData().data(ANIMATION_MIME_TYPE)).decode("utf-8")
            tpl_id = json.loads(raw).get("template_id")
            if apply_animation_template_to_node(self.manager, self.item_id, tpl_id):
                self.sync_from_data()
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _make_signature(self, anims: list) -> str:
        return json.dumps(anims, sort_keys=True, ensure_ascii=False)

    def rebuild(self, data: dict):
        while self.anim_layout.count():
            child = self.anim_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        anims = data.get("animations", [])
        self._anim_signature = self._make_signature(anims)

        if not anims:
            lbl = QLabel("Drag & drop template animasi ke sini")
            lbl.setWordWrap(True)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setMinimumHeight(46)
            lbl.setStyleSheet("""
                QLabel {
                    color: #8a8a8e;
                    background-color: #1e1e20;
                    font-size: 11px;
                    border: 1px dashed #3e3e42;
                    border-radius: 6px;
                    padding: 10px 8px;
                }
            """)
            self.anim_layout.addWidget(lbl)
            return

        spin_style = """
            QSpinBox {
                background-color: #1e1e22;
                border: 1px solid #3a3a40;
                border-radius: 4px;
                color: #e4e4e7;
                padding: 2px 6px;
                font-size: 11px;
                min-height: 22px;
            }
            QSpinBox:focus {
                border: 1px solid #3b82f6;
            }
        """

        for idx, anim in enumerate(anims):
            card = QWidget()
            card.setObjectName("AnimCard")
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            card.setStyleSheet("""
                QWidget#AnimCard {
                    background-color: #2a2a2e;
                    border: 1px solid #3c3c42;
                    border-radius: 6px;
                }
                QWidget#AnimCard:hover {
                    border: 1px solid #4e4e58;
                }
            """)

            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(8, 6, 8, 8)
            c_lay.setSpacing(6)

            top_row = QHBoxLayout()
            top_row.setContentsMargins(0, 0, 0, 0)
            top_row.setSpacing(6)

            dot = QLabel("●")
            dot.setStyleSheet("color: #3b82f6; font-size: 9px; border: none; background: transparent;")
            top_row.addWidget(dot)

            lbl_name = QLabel(str(anim.get("name", anim.get("type", "Animation"))))
            lbl_name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            lbl_name.setStyleSheet(
                "color: #f0f0f0; font-size: 11px; font-weight: 600; border: none; background: transparent;"
            )
            top_row.addWidget(lbl_name)

            btn_del = QPushButton("✕")
            btn_del.setFixedSize(20, 20)
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setToolTip("Hapus Animasi")
            btn_del.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    border: none;
                    border-radius: 4px;
                    color: #9e9e9e;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #3f282a;
                    color: #ff6b6b;
                }
            """)
            btn_del.clicked.connect(lambda _, i=idx: self._remove_animation(i))
            top_row.addWidget(btn_del)
            c_lay.addLayout(top_row)

            params_row = QHBoxLayout()
            params_row.setContentsMargins(0, 0, 0, 0)
            params_row.setSpacing(6)
            atype = anim.get("type", "")

            col1 = QVBoxLayout()
            col1.setSpacing(2)
            if atype == "typewriter":
                sb1 = QSpinBox()
                sb1.setRange(5, 300)
                sb1.setValue(int(anim.get("speed_ms", 30)))
                sb1.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                sb1.setStyleSheet(spin_style)
                sb1.valueChanged.connect(
                    lambda v, i=idx, s=sb1: not self._is_syncing
                    and self._update_anim_param(i, "speed_ms", v, record_history=should_record_history(s))
                )
                lbl1 = ScrubLabel("Speed (ms)", sb1, self.manager, step_px=3)
                lbl1.setStyleSheet("color: #9ca3af; font-size: 10px; border: none; background: transparent;")
            else:
                sb1 = QSpinBox()
                sb1.setRange(50, 5000)
                sb1.setSingleStep(10)
                sb1.setValue(int(anim.get("duration_ms", 450)))
                sb1.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                sb1.setStyleSheet(spin_style)
                sb1.valueChanged.connect(
                    lambda v, i=idx, s=sb1: not self._is_syncing
                    and self._update_anim_param(i, "duration_ms", v, record_history=should_record_history(s))
                )
                lbl1 = ScrubLabel("Duration (ms)", sb1, self.manager, step_px=2)
                lbl1.setStyleSheet("color: #9ca3af; font-size: 10px; border: none; background: transparent;")
            col1.addWidget(lbl1)
            col1.addWidget(sb1)
            params_row.addLayout(col1, 1)

            col2 = QVBoxLayout()
            col2.setSpacing(2)
            sb2 = QSpinBox()
            sb2.setRange(0, 10000)
            sb2.setSingleStep(10)
            sb2.setValue(int(anim.get("delay_ms", 0)))
            sb2.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            sb2.setStyleSheet(spin_style)
            sb2.valueChanged.connect(
                lambda v, i=idx, s=sb2: not self._is_syncing
                and self._update_anim_param(i, "delay_ms", v, record_history=should_record_history(s))
            )
            lbl2 = ScrubLabel("Delay (ms)", sb2, self.manager, step_px=2)
            lbl2.setStyleSheet("color: #9ca3af; font-size: 10px; border: none; background: transparent;")
            col2.addWidget(lbl2)
            col2.addWidget(sb2)
            params_row.addLayout(col2, 1)

            c_lay.addLayout(params_row)
            self.anim_layout.addWidget(card)

    def _update_anim_param(self, index: int, key: str, value: int, record_history: bool = True):
        latest = self.manager.get_item_by_id(self.item_id)
        if not latest:
            return
        anims = [dict(a) for a in latest.get("animations", [])]
        if 0 <= index < len(anims):
            anims[index][key] = value
            self._anim_signature = self._make_signature(anims)
            updates = {"animations": anims}
            if anims[index].get("type") == "typewriter" and key == "speed_ms":
                updates["type_speed"] = value
            self.manager.update_item_properties(self.item_id, updates, record_history=record_history)

    def _remove_animation(self, index: int):
        latest = self.manager.get_item_by_id(self.item_id)
        if not latest:
            return
        anims = [dict(a) for a in latest.get("animations", [])]
        if 0 <= index < len(anims):
            removed = anims.pop(index)
            updates = {"animations": anims}
            if removed.get("type") == "typewriter":
                updates["typewriter"] = False
            self.manager.update_item_properties(self.item_id, updates, record_history=True)
            self.rebuild(self.manager.get_item_by_id(self.item_id) or latest)

    def sync_from_data(self, latest_data: dict | None = None):
        latest = latest_data or self.manager.get_item_by_id(self.item_id)
        if not latest:
            return
        new_sig = self._make_signature(latest.get("animations", []))
        if new_sig != self._anim_signature:
            self._is_syncing = True
            try:
                self.rebuild(latest)
            finally:
                self._is_syncing = False