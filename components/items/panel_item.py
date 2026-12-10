# /components/items/panel_item.py
import os

from PySide6.QtCore import Qt, QRect, QRectF
from PySide6.QtGui import (
    QColor,
    QBrush,
    QPixmap,
    QPainter,
    QPainterPath,
)
from PySide6.QtWidgets import QFormLayout

from components.functions.pixmap_cache import get_pixmap

from components.items.base_item import (
    BaseInspectorSection,
    ColorPickerButton,
    HistorySpinBox,
    BackgroundDropBox,
)
from components.functions.inspector import (
    ScrubLabel,
    should_record_history,
    TransformSection,
    OpacityControl,
)
from components.functions.inspector.animation_section import AnimationSection


def create_panel_data(
    node_id: str,
    scene_id: str,
    name: str,
    canvas_width: int = 1920,
    canvas_height: int = 1080,
) -> dict:
    w, h = 420, 260
    x = int((canvas_width - w) / 2)
    y = int((canvas_height - h) / 2)

    return {
        "id": node_id,
        "scene_id": scene_id,
        "parent_id": scene_id,
        "type": "panel",
        "name": name,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "rotation": 0,
        "bg_color": "#2b2b30",
        "opacity": 100,
        "border_radius": 0,
        "image_path": "",
        "animations": [],
    }


# ==================================================
# PANEL PAINTING
# ==================================================

def paint_panel_item(
    painter: QPainter,
    rect: QRect,
    node_data: dict,
    scale: float = 1.0,
    angle_override: float = None,
):
    """
    Menggambar Panel dengan dukungan rotasi, background color, PNG alpha, opacity (0-100), dan corner radius.
    """
    radius = float(node_data.get("border_radius", 0)) * scale
    opacity = max(
        0.0,
        min(
            1.0,
            float(node_data.get("opacity", 100)) / 100.0,
        ),
    )
    bg_hex = str(node_data.get("bg_color", "#2b2b30") or "#2b2b30")
    img_path = str(node_data.get("image_path", "")).strip()

    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)

    angle = float(node_data.get("rotation", 0)) if angle_override is None else float(angle_override)
    if angle != 0:
        center = rect.center()
        painter.translate(center)
        painter.rotate(angle)
        painter.translate(-center)

    painter.setOpacity(opacity)

    rect_f = QRectF(rect)
    path = QPainterPath()
    if radius > 0:
        path.addRoundedRect(rect_f, radius, radius)
    else:
        path.addRect(rect_f)

    painter.setClipPath(path)

    image_loaded = False
    if img_path and os.path.isfile(img_path):
        pix = get_pixmap(img_path)
        if not pix.isNull():
            painter.drawPixmap(rect, pix)
            image_loaded = True

    if not image_loaded:
        painter.fillPath(path, QBrush(QColor(bg_hex)))

    painter.restore()


# ==================================================
# PANEL DOUBLE CLICK
# ==================================================

def trigger_panel_double_click(
    parent_widget,
    node_data: dict,
    manager,
):
    """
    Pengaturan gambar background Panel dilakukan
    melalui drag & drop ke Background Box di Inspector.
    """
    pass


# ==================================================
# PANEL INSPECTOR
# ==================================================

class PanelInspectorSection(BaseInspectorSection):
    """
    Logika dan tampilan properti khusus Panel di Inspector.
    Menggunakan komponen modular dari components.functions.inspector.
    """

    def __init__(
        self,
        item_data: dict,
        manager,
        parent=None,
    ):
        super().__init__(
            item_data,
            manager,
            parent,
        )

        self._radius_snapshot = None
        self.setAcceptDrops(True)

        # ------------------------------------------
        # TRANSFORM SECTION (Modular)
        # ------------------------------------------
        self.add_divider()
        self.transform_widget = TransformSection(
            self.item_data,
            manager,
        )
        self.root_layout.addWidget(self.transform_widget)

        # ------------------------------------------
        # PANEL APPEARANCE
        # ------------------------------------------
        self.add_divider()
        self.add_section_title("Panel Appearance")

        form_top = QFormLayout()
        form_top.setContentsMargins(0, 0, 0, 0)
        form_top.setSpacing(6)
        form_top.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.btn_panel_color = ColorPickerButton(
            self.item_data,
            "bg_color",
            manager,
            "#2b2b30",
        )
        form_top.addRow("Panel Color:", self.btn_panel_color)
        self.root_layout.addLayout(form_top)

        # Reusable OpacityControl (skala 0-100 dengan ScrubLabel & 1 Undo step)
        self.opacity_control = OpacityControl(
            self.item_id,
            manager,
            initial_alpha=self.item_data.get("opacity", 100),
            prop_key="opacity",
            use_255_scale=False,
        )
        self.root_layout.addWidget(self.opacity_control)

        form_bottom = QFormLayout()
        form_bottom.setContentsMargins(0, 0, 0, 0)
        form_bottom.setSpacing(6)
        form_bottom.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        # Corner Radius dengan ScrubLabel
        self.spin_radius = HistorySpinBox(self._on_radius_finished)
        self.spin_radius.setRange(0, 200)
        self.spin_radius.setValue(int(self.item_data.get("border_radius", 0)))
        self.spin_radius.valueChanged.connect(self._on_radius_changed)

        form_bottom.addRow(
            ScrubLabel("Corner Radius:", self.spin_radius, manager, step_px=3),
            self.spin_radius,
        )
        self.root_layout.addLayout(form_bottom)

        # ------------------------------------------
        # PANEL BACKGROUND IMAGE
        # ------------------------------------------
        self.add_divider()
        self.add_section_title("Panel Background Image")

        self.bg_drop_box = BackgroundDropBox(
            self.item_data,
            "image_path",
            manager,
        )
        self.root_layout.addWidget(self.bg_drop_box)

        # ------------------------------------------
        # APPLIED ANIMATIONS (Modular)
        # ------------------------------------------
        self.add_divider()
        self.animation_section = AnimationSection(
            self.item_data,
            manager,
        )
        self.root_layout.addWidget(self.animation_section)

    # ==========================================
    # DRAG & DROP ANIMATION TEMPLATE
    # ==========================================

    def dragEnterEvent(self, event):
        self.animation_section.dragEnterEvent(event)

    def dragMoveEvent(self, event):
        self.animation_section.dragMoveEvent(event)

    def dropEvent(self, event):
        self.animation_section.dropEvent(event)

    # ==========================================
    # CORNER RADIUS
    # ==========================================

    def _on_radius_changed(self, val: int):
        if self._is_syncing:
            return

        if not should_record_history(self.spin_radius):
            self.manager.update_item_properties(
                self.item_id,
                {"border_radius": int(val)},
                record_history=False,
            )
            return

        if self._radius_snapshot is None:
            self._radius_snapshot = self.manager.capture_snapshot()

        self.manager.update_item_properties(
            self.item_id,
            {"border_radius": int(val)},
            record_history=False,
        )

    def _on_radius_finished(self):
        if self._radius_snapshot is not None:
            self.manager.push_custom_snapshot(self._radius_snapshot)
            self._radius_snapshot = None

    # ==========================================
    # SYNC INSPECTOR
    # ==========================================

    def sync_from_data(self):
        super().sync_from_data()
        latest = self.manager.get_item_by_id(self.item_id) or self.item_data

        self.transform_widget.sync_from_data(latest)
        self.btn_panel_color.sync_from_data()
        self.opacity_control.sync_from_alpha(latest.get("opacity", 100))
        self.bg_drop_box.sync_from_data()
        self.animation_section.sync_from_data(latest)

        self._is_syncing = True
        try:
            if not self.spin_radius.hasFocus():
                self.spin_radius.setValue(int(latest.get("border_radius", 0)))
        finally:
            self._is_syncing = False