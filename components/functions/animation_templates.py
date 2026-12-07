# /components/functions/animation_templates.py
import json
from PySide6.QtCore import Qt, QMimeData, QTimer, QRect, QPoint, QSize, QPropertyAnimation
from PySide6.QtGui import QDrag, QPixmap, QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QAbstractItemView
)

from components.animations import (
    ALL_ANIMATION_TEMPLATES,
    ANIMATION_HANDLERS,
    get_typewriter_updates,
)

ANIMATION_MIME_TYPE = "application/x-nov-animation"

TEXT_NODE_TYPES = {"text", "single_text_pro"}


def _normalize_target_types(raw_targets) -> set[str]:
    targets = set(raw_targets or [])
    if targets & {"text", "dialog_name", "dialog_text", "single_text_pro"}:
        targets.discard("dialog_name")
        targets.discard("dialog_text")
        targets.update(TEXT_NODE_TYPES)
    return targets


ANIMATION_TEMPLATES = [
    {**tpl, "target_types": _normalize_target_types(tpl.get("target_types"))}
    for tpl in ALL_ANIMATION_TEMPLATES
]


def get_template_by_id(template_id: str) -> dict:
    for tpl in ANIMATION_TEMPLATES:
        if tpl["id"] == template_id:
            return tpl
    return None


def apply_animation_template_to_node(manager, item_id: str, template_id: str) -> bool:
    """Memasang template animasi ke node terpilih dengan memanggil konfigurasi modul terkait."""
    node = manager.get_item_by_id(item_id)
    tpl = get_template_by_id(template_id)
    if not node or not tpl or node.get("type") == "scene":
        return False

    if node.get("type", "") not in tpl["target_types"]:
        return False

    anim_list = [a for a in node.get("animations", []) if a.get("type") != template_id]
    anim_list.append(dict(tpl["defaults"]))

    updates = {"animations": anim_list}
    if template_id == "typewriter":
        updates.update(get_typewriter_updates(tpl["defaults"]))

    manager.update_item_properties(item_id, updates, record_history=True)
    return True


def _build_template_tile_pixmap(tpl: dict, size: int = 40) -> QPixmap:
    """Membuat kotak ikon kecil untuk setiap template animasi."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)

    p.setBrush(QColor("#2d2d30"))
    p.setPen(QPen(QColor(tpl.get("accent", "#4da6ff")), 1.4))
    p.drawRoundedRect(2, 2, size - 4, size - 4, 6, 6)

    font = QFont("Segoe UI", 12, QFont.Bold)
    p.setFont(font)
    p.setPen(QColor(tpl.get("accent", "#ffffff")))
    p.drawText(QRect(0, 0, size, size), Qt.AlignCenter, tpl.get("badge", "✦"))
    p.end()
    return pix


class AnimationCardWidget(QWidget):
    """Kartu ringkas: kotak ikon kecil di atas, teks nama animasi di bawahnya."""

    def __init__(self, tpl: dict, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 5, 3, 4)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)

        lbl_icon = QLabel()
        lbl_icon.setFixedSize(40, 40)
        lbl_icon.setAlignment(Qt.AlignCenter)
        lbl_icon.setPixmap(_build_template_tile_pixmap(tpl, 40))
        layout.addWidget(lbl_icon, 0, Qt.AlignHCenter)

        lbl_name = QLabel(tpl["name"])
        lbl_name.setAlignment(Qt.AlignCenter)
        lbl_name.setWordWrap(True)
        lbl_name.setStyleSheet("color: #e0e0e0; font-size: 10px; font-weight: 500; background: transparent;")
        layout.addWidget(lbl_name, 0, Qt.AlignHCenter)


class DraggableAnimationList(QListWidget):
    """Grid horizontal ringkas (beberapa kartu per baris) dengan ikon kecil di atas & nama di bawah."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.IconMode)
        self.setFlow(QListWidget.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setGridSize(QSize(72, 74))
        self.setSpacing(4)
        self.setUniformItemSizes(True)
        self.setDragEnabled(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)

        self.setStyleSheet("""
            QListWidget {
                background-color: #252526;
                border: none;
                padding: 6px;
                outline: none;
            }
            QListWidget::item {
                background-color: #2a2a2d;
                border: 1px solid #38383c;
                border-radius: 5px;
            }
            QListWidget::item:hover {
                background-color: #323236;
                border: 1px solid #4da6ff;
            }
            QListWidget::item:selected {
                background-color: #37373d;
                border: 1px solid #4da6ff;
            }
        """)

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item:
            return
        tpl_id = item.data(Qt.UserRole)
        tpl = get_template_by_id(tpl_id)
        if not tpl:
            return

        mime = QMimeData()
        payload = json.dumps({"template_id": tpl_id}).encode("utf-8")
        mime.setData(ANIMATION_MIME_TYPE, payload)

        pix = _build_template_tile_pixmap(tpl, 42)
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(pix)
        drag.setHotSpot(pix.rect().center())
        drag.exec(Qt.CopyAction)


class AnimationLibraryPanel(QWidget):
    """Panel untuk tab Animation: hanya UI daftar kartu dan pemanggil fungsi apply."""

    def __init__(self, item_manager, parent=None):
        super().__init__(parent)
        self.manager = item_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(28)
        header.setStyleSheet("background-color: #2d2d30; border-bottom: 1px solid #191919;")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(8, 2, 8, 2)
        lbl = QLabel("Animation Templates")
        lbl.setStyleSheet("color: #cccccc; font-size: 11px; font-weight: bold; background: transparent;")
        h_lay.addWidget(lbl)
        layout.addWidget(header)

        self.list_widget = DraggableAnimationList(self)
        for tpl in ANIMATION_TEMPLATES:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, tpl["id"])
            item.setSizeHint(QSize(68, 68))
            item.setToolTip(f"{tpl['name']}: {tpl['description']}\n(Tarik ke item, Hierarchy, atau Inspector)")
            self.list_widget.addItem(item)

            card = AnimationCardWidget(tpl)
            self.list_widget.setItemWidget(item, card)

        self.list_widget.itemDoubleClicked.connect(self._on_double_click_apply)
        layout.addWidget(self.list_widget)

    def _on_double_click_apply(self, item: QListWidgetItem):
        tpl_id = item.data(Qt.UserRole)
        sel_id = self.manager.selected_item_id
        if tpl_id and sel_id:
            apply_animation_template_to_node(self.manager, sel_id, tpl_id)


class AnimationRuntimePlayer:
    """Dispatcher yang mempertahankan posisi & ukuran asli widget lalu menjalankan animasi."""

    def __init__(self, target_widget: QWidget, node_data: dict, scale: float = 1.0):
        self.widget = target_widget
        self.node_data = node_data
        self.scale = scale
        self._active_anims = []
        self._timers = []

    def start(self):
        base_pos = QPoint(self.widget.pos())
        self.widget.setProperty("_nov_base_pos", base_pos)

        for anim_cfg in self.node_data.get("animations", []):
            atype = anim_cfg.get("type")
            handler = ANIMATION_HANDLERS.get(atype)
            if not handler:
                continue

            delay = max(0, int(anim_cfg.get("delay_ms", 0)))
            duration = max(50, int(anim_cfg.get("duration_ms", 400)))

            if delay > 0:
                if atype in ("fade_in", "slide_up", "slide_left"):
                    self.widget.setVisible(False)
                t = QTimer(self.widget)
                t.setSingleShot(True)
                t.timeout.connect(
                    lambda h=handler, cfg=anim_cfg, d=duration: self._dispatch(h, cfg, d)
                )
                t.start(delay)
                self._timers.append(t)
            else:
                self._dispatch(handler, anim_cfg, duration)

    def _dispatch(self, handler, cfg: dict, duration: int):
        self.widget.setVisible(True)
        created_anims = handler(
            self.widget, cfg, duration, node_data=self.node_data, scale=self.scale
        )
        if created_anims:
            self._active_anims.extend(created_anims)

    def finish_all(self):
        for t in self._timers:
            t.stop()
        self.widget.setVisible(True)
        base_pos = self.widget.property("_nov_base_pos")
        if isinstance(base_pos, QPoint):
            self.widget.move(base_pos)
        for a in self._active_anims:
            if a.state() == QPropertyAnimation.Running:
                a.setCurrentTime(a.duration())
                a.stop()