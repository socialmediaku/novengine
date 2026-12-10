# /components/items/text_item.py
import os
import json
from PySide6.QtCore import Qt, QRect, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont, QPixmap, QPainterPath
from components.functions.pixmap_cache import get_pixmap, get_scaled_pixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QLabel,
    QLineEdit, QTextEdit, QSpinBox, QCheckBox, QPushButton,
    QComboBox, QColorDialog, QSizePolicy
)

from components.functions.animation_templates import (
    ANIMATION_MIME_TYPE,
    apply_animation_template_to_node,
)
from components.functions.inspector import (
    ScrubLabel,
    should_record_history,
    TransformSection,
    OpacityControl,
    TypographySection,
)
from components.functions.inspector.animation_section import AnimationSection
from components.items.dialog_template_item import create_dialogue_bundle

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def create_text_data(node_id: str, scene_id: str, name: str, canvas_w: int, canvas_h: int) -> dict:
    """Membuat item Single Text tunggal (tanpa Dialogue Box)."""
    w = round(canvas_w * 0.42)
    h = round(canvas_h * 0.12)
    return {
        "id": node_id,
        "scene_id": scene_id,
        "parent_id": scene_id,
        "type": "text",
        "name": name,
        "x": (canvas_w - w) // 2,
        "y": (canvas_h - h) // 2,
        "width": w,
        "height": h,
        "rotation": 0,
        "text": "Single Text",
        "font_family": "Segoe UI",
        "font_size": max(24, round(canvas_h * 0.032)),
        "text_color": "#ffffff",
        "text_opacity": 255,
        "align": "center",
        "bold": False,
        "italic": False,
        "underline": False,
        "typewriter": False,
        "type_speed": 30,
        "animations": [],
    }


def create_text_data_at(
    node_id: str,
    scene_id: str,
    name: str,
    click_x: int,
    click_y: int,
    canvas_w: int,
    canvas_h: int
) -> dict:
    """Membuat item Single Text tepat pada koordinat klik kanvas."""
    data = create_text_data(node_id, scene_id, name, canvas_w, canvas_h)
    w, h = data["width"], data["height"]
    data["x"] = max(0, min(canvas_w - w, click_x - w // 2))
    data["y"] = max(0, min(canvas_h - h, click_y - h // 2))
    return data


def clamp_child_inside_box(child_node: dict, parent_box: dict):
    """Memastikan posisi dan ukuran child text tidak pernah melampaui batas Dialogue Box."""
    box_w = max(80, int(parent_box.get("width", 400)))
    box_h = max(60, int(parent_box.get("height", 150)))

    cw = max(30, min(int(child_node.get("width", 120)), box_w))
    ch = max(24, min(int(child_node.get("height", 40)), box_h))
    cx = max(0, min(int(child_node.get("x", 0)), box_w - cw))
    cy = max(0, min(int(child_node.get("y", 0)), box_h - ch))

    child_node["x"] = cx
    child_node["y"] = cy
    child_node["width"] = cw
    child_node["height"] = ch


def build_qfont(node_data: dict, scale: float = 1.0) -> QFont:
    font = QFont(node_data.get("font_family", "Segoe UI"))
    px_size = max(8, round(int(node_data.get("font_size", 22)) * scale))
    font.setPixelSize(px_size)
    font.setBold(bool(node_data.get("bold", False)))
    font.setItalic(bool(node_data.get("italic", False)))
    font.setUnderline(bool(node_data.get("underline", False)))
    return font


def get_qt_alignment(align_str: str) -> Qt.AlignmentFlag:
    mapping = {
        "left": Qt.AlignLeft | Qt.AlignTop,
        "center": Qt.AlignHCenter | Qt.AlignVCenter,
        "right": Qt.AlignRight | Qt.AlignTop,
    }
    return mapping.get(str(align_str).lower(), Qt.AlignLeft | Qt.AlignTop)


def paint_dialog_box(painter: QPainter, rect: QRect, box_data: dict, scale: float = 1.0, angle_override: float = None):
    """Merender kotak dialog dengan opsi Fill, Box Image, Stroke, dan rotasi."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)

    angle = float(box_data.get("rotation", 0)) if angle_override is None else float(angle_override)
    if angle != 0:
        center = rect.center()
        painter.translate(center)
        painter.rotate(angle)
        painter.translate(-center)

    radius = round(int(box_data.get("border_radius", 8)) * scale)
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect.adjusted(1, 1, -1, -1)), radius, radius)
    painter.setClipPath(path)

    if box_data.get("use_fill", True):
        fill_col = QColor(box_data.get("fill_color", "#14161c"))
        fill_col.setAlpha(max(0, min(255, int(box_data.get("fill_opacity", 220)))))
        painter.fillPath(path, QBrush(fill_col))

    img_path = box_data.get("image_path", "")
    has_valid_img = bool(img_path and os.path.isfile(img_path))
    if has_valid_img:
        pix = get_pixmap(img_path)
        if not pix.isNull():
            fit = box_data.get("image_fit", "stretch")
            if fit == "contain":
                scaled = get_scaled_pixmap(img_path, rect.width(), rect.height(), Qt.KeepAspectRatio)
                tx = rect.x() + (rect.width() - scaled.width()) // 2
                ty = rect.y() + (rect.height() - scaled.height()) // 2
                painter.drawPixmap(tx, ty, scaled)
            elif fit == "cover":
                scaled = get_scaled_pixmap(img_path, rect.width(), rect.height(), Qt.KeepAspectRatioByExpanding)
                sx = max(0, (scaled.width() - rect.width()) // 2)
                sy = max(0, (scaled.height() - rect.height()) // 2)
                painter.drawPixmap(rect, scaled, QRect(sx, sy, rect.width(), rect.height()))
            else:
                painter.drawPixmap(rect, pix)

    painter.setClipping(False)

    if box_data.get("use_stroke", False):
        stroke_col = QColor(box_data.get("stroke_color", "#4da6ff"))
        stroke_w = max(1.0, float(box_data.get("stroke_width", 2)) * scale)
        pen = QPen(stroke_col, stroke_w)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)
    elif not box_data.get("use_fill", True) and not has_valid_img:
        pen = QPen(QColor(180, 180, 180, 90), 1, Qt.DotLine)
        painter.setPen(pen)
        painter.drawRect(rect.adjusted(1, 1, -2, -2))

    painter.restore()


def paint_text_item(
    painter: QPainter,
    rect: QRect,
    node_data: dict,
    scale: float = 1.0,
    hide_text: bool = False,
    angle_override: float = None
):
    """Merender teks dengan rotasi global (parent + child), opacity teks, dan clipping di dalam rect."""
    if hide_text:
        return

    painter.save()
    angle = float(node_data.get("rotation", 0)) if angle_override is None else float(angle_override)
    if angle != 0:
        center = rect.center()
        painter.translate(center)
        painter.rotate(angle)
        painter.translate(-center)

    painter.setClipRect(rect)
    painter.setFont(build_qfont(node_data, scale))

    text_col = QColor(node_data.get("text_color", "#ffffff"))
    alpha = max(0, min(255, int(node_data.get("text_opacity", 255))))
    text_col.setAlpha(round((text_col.alpha() / 255.0) * alpha))
    painter.setPen(text_col)

    flags = get_qt_alignment(node_data.get("align", "left")) | Qt.TextWordWrap
    painter.drawText(rect.adjusted(2, 2, -2, -2), flags, str(node_data.get("text", "")))
    painter.restore()


class InlineTextCanvasEditor(QTextEdit):
    """Editor teks langsung di atas kanvas saat double-click pada teks (background polos/transparan)."""

    def __init__(self, node_data: dict, manager, scale: float, parent=None):
        super().__init__(parent)
        self.node_data = node_data
        self.manager = manager
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.viewport().setAutoFillBackground(False)
        self.setFrameShape(QTextEdit.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setPlainText(str(node_data.get("text", "")))
        self.apply_visual_style(scale)

    def apply_visual_style(self, scale: float):
        self.setFont(build_qfont(self.node_data, scale))
        align_map = {
            "left": Qt.AlignLeft,
            "center": Qt.AlignHCenter,
            "right": Qt.AlignRight,
        }
        self.setAlignment(align_map.get(self.node_data.get("align", "left"), Qt.AlignLeft))
        color = self.node_data.get("text_color", "#ffffff")
        self.setStyleSheet(f"""
            QTextEdit {{
                background: transparent;
                color: {color};
                border: 1px dashed #3b82f6;
                padding: 2px;
            }}
            QTextEdit QWidget {{
                background: transparent;
            }}
        """)

    def focusOutEvent(self, event):
        new_text = self.toPlainText()
        if new_text != self.node_data.get("text", ""):
            self.manager.update_item_properties(self.node_data["id"], {"text": new_text})
        super().focusOutEvent(event)
        self.deleteLater()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.clearFocus()
            event.accept()
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and (event.modifiers() & Qt.ControlModifier):
            self.clearFocus()
            event.accept()
            return
        super().keyPressEvent(event)


class DialogBoxImageDropZone(QLabel):
    """Drop zone khusus drag-and-drop gambar dari tab Folder untuk Dialogue Box."""

    def __init__(self, assets_dir: str, on_image_dropped, parent=None):
        super().__init__(parent)
        self.assets_dir = assets_dir
        self.on_image_dropped = on_image_dropped
        self.setAcceptDrops(True)
        self.setFixedHeight(64)
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setText("Drag & Drop gambar\ndari menu Folder ke sini")
        self._set_highlight(False)

    def _set_highlight(self, active: bool):
        border_col = "#3b82f6" if active else "#3e3e44"
        bg_col = "#2a2d35" if active else "#1e1e20"
        self.setStyleSheet(f"""
            QLabel {{
                background-color: {bg_col};
                border: 1px dashed {border_col};
                border-radius: 5px;
                color: #9ca3af;
                font-size: 11px;
                padding: 4px;
            }}
        """)

    def update_preview(self, img_path: str):
        if img_path and os.path.isfile(img_path):
            pix = get_scaled_pixmap(img_path, 160, 52, Qt.KeepAspectRatio)
            if not pix.isNull():
                self.setPixmap(pix)
                self.setToolTip(img_path)
                return
        self.setPixmap(QPixmap())
        self.setText("Drag & Drop gambar\ndari menu Folder ke sini")
        self.setToolTip("Masukkan gambar ke menu Folder terlebih dahulu, lalu drag ke sini.")

    def _extract_folder_image_path(self, mime_data) -> str:
        candidates = []
        if mime_data.hasUrls():
            for url in mime_data.urls():
                fp = url.toLocalFile()
                if fp:
                    candidates.append(fp)
        if mime_data.hasText():
            txt = mime_data.text().strip()
            if txt:
                candidates.append(txt)

        assets_abs = os.path.abspath(self.assets_dir)
        for fp in candidates:
            if os.path.splitext(fp)[1].lower() in IMAGE_EXTS and os.path.isfile(fp):
                if os.path.abspath(fp).startswith(assets_abs):
                    return fp
        return ""

    def dragEnterEvent(self, event):
        if self._extract_folder_image_path(event.mimeData()):
            self._set_highlight(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._extract_folder_image_path(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_highlight(False)
        fp = self._extract_folder_image_path(event.mimeData())
        if fp:
            self.on_image_dropped(fp)
            event.acceptProposedAction()
            return
        event.ignore()


class TextInspectorSection(QWidget):
    """Section Inspector untuk dialog_box, single_text_pro, dan Single Text."""

    def __init__(self, item_data: dict, manager, parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.manager = manager
        self._is_syncing = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAcceptDrops(True)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(8)

        self._build_controls(item_data)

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

    def _section_header(self, title: str) -> QLabel:
        lbl = QLabel(title)
        lbl.setStyleSheet(
            "color: #cccccc; font-size: 11px; font-weight: bold; "
            "border-bottom: 1px solid #3c3c3c; padding-bottom: 3px; margin-top: 4px;"
        )
        return lbl

    def _spinbox(self, val: int, min_v: int, max_v: int, prop_key: str, suffix: str = "") -> QSpinBox:
        sb = QSpinBox()
        sb.setRange(min_v, max_v)
        if suffix:
            sb.setSuffix(suffix)
        sb.setValue(int(val))
        sb.valueChanged.connect(
            lambda v, s=sb, k=prop_key: (
                not self._is_syncing
                and self.manager.update_item_properties(
                    self.item_id, {k: v}, record_history=should_record_history(s)
                )
            )
        )
        return sb

    def _style_color_btn(self, btn: QPushButton, hex_color: str):
        col = QColor(hex_color)
        text_col = "#111111" if col.isValid() and col.lightness() > 140 else "#f4f4f5"
        btn.setText(hex_color)
        btn.setStyleSheet(
            f"background-color: {hex_color}; color: {text_col}; "
            "border: 1px solid #555555; border-radius: 4px; padding: 3px 6px; font-size: 11px;"
        )

    def _pick_color(self, key: str):
        latest = self.manager.get_item_by_id(self.item_id)
        if not latest:
            return
        col = QColorDialog.getColor(QColor(latest.get(key, "#ffffff")), self, "Pilih Warna")
        if col.isValid():
            self.manager.update_item_properties(self.item_id, {key: col.name()})
            self.sync_from_data()

    def _apply_box_image(self, fp: str):
        if not fp or not os.path.isfile(fp):
            return
        self.manager.update_item_properties(self.item_id, {"image_path": fp})
        self.sync_from_data()

    def _clear_box_image(self):
        self.manager.update_item_properties(self.item_id, {"image_path": ""})
        self.sync_from_data()

    def _build_controls(self, data: dict):
        item_type = data.get("type", "text")

        self.layout.addWidget(self._section_header("Node Identity"))
        form_id = QFormLayout()
        form_id.setSpacing(6)
        form_id.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.edit_name = QLineEdit(str(data.get("name", "")))
        self.edit_name.editingFinished.connect(
            lambda: not self._is_syncing and self.manager.update_item_properties(
                self.item_id, {"name": self.edit_name.text().strip() or "Item"}
            )
        )
        form_id.addRow("Name:", self.edit_name)
        self.layout.addLayout(form_id)

        self.transform_section = TransformSection(data, self.manager)
        self.layout.addWidget(self.transform_section)

        if item_type == "dialog_box":
            self.layout.addWidget(self._section_header("Dialogue Box Style"))
            form_box = QFormLayout()
            form_box.setSpacing(6)
            form_box.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

            self.sb_radius = self._spinbox(data.get("border_radius", 10), 0, 120, "border_radius")
            form_box.addRow(ScrubLabel("Radius:", self.sb_radius, self.manager, step_px=3), self.sb_radius)

            self.chk_fill = QCheckBox("Enable Fill")
            self.chk_fill.setChecked(bool(data.get("use_fill", True)))
            self.chk_fill.toggled.connect(
                lambda c: not self._is_syncing and self.manager.update_item_properties(self.item_id, {"use_fill": c})
            )
            form_box.addRow("Fill:", self.chk_fill)

            self.btn_fill_col = QPushButton()
            self.btn_fill_col.setCursor(Qt.PointingHandCursor)
            self._style_color_btn(self.btn_fill_col, str(data.get("fill_color", "#14161c")))
            self.btn_fill_col.clicked.connect(lambda: self._pick_color("fill_color"))
            form_box.addRow("Fill Color:", self.btn_fill_col)

            self.layout.addLayout(form_box)

            self.opacity_control = OpacityControl(
                self.item_id, self.manager, initial_alpha=data.get("fill_opacity", 220)
            )
            self.layout.addWidget(self.opacity_control)

            form_box_bottom = QFormLayout()
            form_box_bottom.setSpacing(6)
            form_box_bottom.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

            self.chk_stroke = QCheckBox("Enable Stroke")
            self.chk_stroke.setChecked(bool(data.get("use_stroke", False)))
            self.chk_stroke.toggled.connect(
                lambda c: not self._is_syncing and self.manager.update_item_properties(self.item_id, {"use_stroke": c})
            )
            form_box_bottom.addRow("Stroke:", self.chk_stroke)

            self.btn_stroke_col = QPushButton()
            self.btn_stroke_col.setCursor(Qt.PointingHandCursor)
            self._style_color_btn(self.btn_stroke_col, str(data.get("stroke_color", "#4da6ff")))
            self.btn_stroke_col.clicked.connect(lambda: self._pick_color("stroke_color"))
            form_box_bottom.addRow("Stroke Color:", self.btn_stroke_col)

            self.sb_stroke_w = self._spinbox(data.get("stroke_width", 2), 1, 30, "stroke_width")
            form_box_bottom.addRow(
                ScrubLabel("Stroke Width:", self.sb_stroke_w, self.manager, step_px=4), self.sb_stroke_w
            )

            self.drop_box_img = DialogBoxImageDropZone(
                self.manager.current_assets_dir, self._apply_box_image
            )
            self.drop_box_img.update_preview(str(data.get("image_path", "")))
            form_box_bottom.addRow("Box Image:", self.drop_box_img)

            btn_img_clear = QPushButton("Clear Box Image")
            btn_img_clear.clicked.connect(self._clear_box_image)
            form_box_bottom.addRow("", btn_img_clear)

            self.cmb_fit = QComboBox()
            self.cmb_fit.addItems(["stretch", "contain", "cover"])
            self.cmb_fit.setCurrentText(str(data.get("image_fit", "stretch")))
            self.cmb_fit.currentTextChanged.connect(
                lambda val: not self._is_syncing and self.manager.update_item_properties(self.item_id, {"image_fit": val})
            )
            form_box_bottom.addRow("Image Fit:", self.cmb_fit)

            self.layout.addLayout(form_box_bottom)
            self._init_animations_section(data)
            return

        self.typography_section = TypographySection(data, self.manager)
        self.layout.addWidget(self.typography_section)
        self._init_animations_section(data)

    def _init_animations_section(self, data: dict):
        self.animation_section = AnimationSection(data, self.manager)
        # Alias kompatibilitas agar subclass (TextProInspectorSection) tetap dapat menyisipkan widget sebelum section animasi
        self.anim_header = self.animation_section
        self.layout.addWidget(self.animation_section)

    def sync_from_data(self):
        latest = self.manager.get_item_by_id(self.item_id)
        if not latest:
            return
        self._is_syncing = True
        try:
            if not self.edit_name.hasFocus():
                self.edit_name.setText(str(latest.get("name", "")))

            self.transform_section.sync_from_data(latest)

            item_type = latest.get("type", "text")
            if item_type == "dialog_box":
                if not self.sb_radius.hasFocus():
                    self.sb_radius.setValue(int(latest.get("border_radius", 10)))
                self.chk_fill.setChecked(bool(latest.get("use_fill", True)))
                self._style_color_btn(self.btn_fill_col, str(latest.get("fill_color", "#14161c")))
                self.opacity_control.sync_from_alpha(latest.get("fill_opacity", 220))
                self.chk_stroke.setChecked(bool(latest.get("use_stroke", False)))
                self._style_color_btn(self.btn_stroke_col, str(latest.get("stroke_color", "#4da6ff")))
                if not self.sb_stroke_w.hasFocus():
                    self.sb_stroke_w.setValue(int(latest.get("stroke_width", 2)))
                self.drop_box_img.update_preview(str(latest.get("image_path", "")))
                self.cmb_fit.setCurrentText(str(latest.get("image_fit", "stretch")))
            elif hasattr(self, "typography_section"):
                self.typography_section.sync_from_data(latest)

            self.animation_section.sync_from_data(latest)
        finally:
            self._is_syncing = False