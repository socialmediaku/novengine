# /components/items/text_pro_item.py
import json
import uuid
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QWidget, QLayout, QVBoxLayout, QFormLayout, QCheckBox, QPushButton, QColorDialog, QHBoxLayout, QLabel
)

from components.items.text_item import (
    paint_text_item,
    TextInspectorSection,
)
from components.items.dialog_single_item import (
    create_single_dialog_data,
    ensure_dialog_folder_and_file,
)
from components.items.dialog_template_item import create_dialog_template_bundle
from components.functions.inspector import OpacityControl
from components.functions.animation_templates import (
    ANIMATION_MIME_TYPE,
    apply_animation_template_to_node,
)


TEXT_PRO_TYPES = ("single_text_pro",)


def is_text_pro_type(item_type: str) -> bool:
    """Mengembalikan True jika item termasuk kategori Text Pro (mendukung Hover Color & Opacity)."""
    return item_type in TEXT_PRO_TYPES


def create_single_text_pro_data(
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    count: int = 1,
    initial_props: dict = None,
) -> dict:
    """Membuat data node Single Text Pro dengan dukungan warna hover (hover_color) dan text_opacity."""
    w = max(180, round(canvas_w * 0.28))
    h = max(54, round(canvas_h * 0.08))
    x = (canvas_w - w) // 2
    y = (canvas_h - h) // 2

    data = {
        "id": f"node_{uuid.uuid4().hex[:8]}",
        "name": f"Single Text Pro {count}",
        "type": "single_text_pro",
        "role": "single",
        "visible": True,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "rotation": 0,
        "text": "Hover Me (Text Pro)",
        "font_family": "Segoe UI",
        "font_size": max(24, round(canvas_h * 0.032)),
        "bold": True,
        "italic": False,
        "underline": False,
        "align": "center",
        "text_color": "#ffffff",
        "text_opacity": 255,
        "hover_enabled": True,
        "hover_color": "#ffd166",
        "typewriter": False,
        "type_speed": 30,
        "animations": [],
    }
    if initial_props:
        data.update(initial_props)
    return data


def paint_text_pro_item(
    painter: QPainter,
    rect: QRect,
    node_data: dict,
    scale: float,
    is_hovered: bool = False,
    hide_text: bool = False,
    angle_override: float = None,
) -> None:
    """
    Merender node Text Pro.
    Jika is_hovered=True dan hover_enabled=True, warna teks otomatis beralih ke hover_color.
    """
    render_data = dict(node_data)
    node_type = render_data.get("type", "")
    hover_enabled = bool(render_data.get("hover_enabled", True))

    if is_text_pro_type(node_type) and is_hovered and hover_enabled:
        hover_col = render_data.get("hover_color") or "#ffd166"
        render_data["text_color"] = hover_col

    paint_text_item(
        painter,
        rect,
        render_data,
        scale,
        hide_text=hide_text,
        angle_override=angle_override,
    )


class TextProInspectorSection(TextInspectorSection):
    """
    Section Inspector khusus single_text_pro (berdiri sendiri maupun di dalam dialog_box).
    Mewarisi seluruh kontrol TextInspectorSection + menambahkan kontrol Text Opacity & Hover Text Color.
    """

    def __init__(self, item_data: dict, item_manager, parent=None):
        super().__init__(item_data, item_manager, parent)
        self.setAcceptDrops(True)
        self._build_opacity_group(item_data)
        self._build_hover_group()
        self.sync_from_data()

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
            return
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

    def _build_opacity_group(self, item_data: dict):
        self.text_opacity_control = OpacityControl(
            self.item_id,
            self.manager,
            initial_alpha=item_data.get("text_opacity", 255),
            prop_key="text_opacity",
        )
        target_layout = self.layout if isinstance(self.layout, QLayout) else QWidget.layout(self)
        if target_layout is not None:
            insert_idx = target_layout.indexOf(self.anim_header) if hasattr(self, "anim_header") else -1
            if insert_idx >= 0:
                target_layout.insertWidget(insert_idx, self.text_opacity_control)
            else:
                target_layout.addWidget(self.text_opacity_control)

    def _build_hover_group(self):
        hover_wrap = QWidget()
        hover_lay = QVBoxLayout(hover_wrap)
        hover_lay.setContentsMargins(0, 0, 0, 0)
        hover_lay.setSpacing(6)

        hover_lay.addWidget(self._section_header("Hover Effect (Text Pro)"))

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.chk_hover_enabled = QCheckBox("Enable Hover Color")
        self.chk_hover_enabled.setStyleSheet("color: #d4d4d4; font-size: 11px;")
        self.chk_hover_enabled.toggled.connect(self._on_hover_toggled)
        form.addRow("Hover:", self.chk_hover_enabled)

        color_row = QHBoxLayout()
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.setSpacing(6)

        self.btn_hover_color = QPushButton()
        self.btn_hover_color.setFixedHeight(22)
        self.btn_hover_color.setCursor(Qt.PointingHandCursor)
        self.btn_hover_color.clicked.connect(self._pick_hover_color)
        color_row.addWidget(self.btn_hover_color, 1)

        self.lbl_hover_hex = QLabel("#ffd166")
        self.lbl_hover_hex.setStyleSheet("color: #a1a1aa; font-family: Consolas, monospace; font-size: 11px;")
        color_row.addWidget(self.lbl_hover_hex)

        form.addRow("Hover Color:", color_row)
        hover_lay.addLayout(form)

        target_layout = self.layout if isinstance(self.layout, QLayout) else QWidget.layout(self)
        if target_layout is not None:
            insert_idx = target_layout.indexOf(self.anim_header) if hasattr(self, "anim_header") else -1
            if insert_idx >= 0:
                target_layout.insertWidget(insert_idx, hover_wrap)
            else:
                target_layout.addWidget(hover_wrap)

    def _update_hover_color_btn(self, hex_color: str):
        clean_hex = hex_color or "#ffd166"
        self.btn_hover_color.setStyleSheet(
            f"background-color: {clean_hex}; border: 1px solid #555555; border-radius: 4px;"
        )
        self.lbl_hover_hex.setText(clean_hex.lower())

    def _on_hover_toggled(self, checked: bool):
        if self._is_syncing:
            return
        self.btn_hover_color.setEnabled(checked)
        self.manager.update_item_properties(self.item_id, {"hover_enabled": bool(checked)})

    def _pick_hover_color(self):
        latest = self.manager.get_item_by_id(self.item_id) or {}
        curr = QColor(latest.get("hover_color", "#ffd166"))
        chosen = QColorDialog.getColor(curr, self, "Pilih Hover Text Color", QColorDialog.ShowAlphaChannel)
        if chosen.isValid():
            hex_val = chosen.name(QColor.HexArgb) if chosen.alpha() < 255 else chosen.name(QColor.HexRgb)
            self._update_hover_color_btn(hex_val)
            self.manager.update_item_properties(self.item_id, {"hover_color": hex_val})

    def sync_from_data(self):
        super().sync_from_data()
        latest = self.manager.get_item_by_id(self.item_id)
        if not latest:
            return

        if hasattr(self, "text_opacity_control"):
            self.text_opacity_control.sync_from_alpha(latest.get("text_opacity", 255))

        if not hasattr(self, "chk_hover_enabled"):
            return

        hover_enabled = bool(latest.get("hover_enabled", True))
        hover_color = latest.get("hover_color", "#ffd166")

        self.chk_hover_enabled.blockSignals(True)
        self.chk_hover_enabled.setChecked(hover_enabled)
        self.chk_hover_enabled.blockSignals(False)

        self.btn_hover_color.setEnabled(hover_enabled)
        self._update_hover_color_btn(hover_color)


__all__ = [
    "TEXT_PRO_TYPES",
    "is_text_pro_type",
    "create_single_text_pro_data",
    "paint_text_pro_item",
    "TextProInspectorSection",
    "create_single_dialog_data",
    "create_dialog_template_bundle",
    "ensure_dialog_folder_and_file",
    
]