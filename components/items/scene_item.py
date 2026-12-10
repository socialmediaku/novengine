# /components/items/scene_item.py
import os
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QFormLayout, QLineEdit

from components.functions.pixmap_cache import get_pixmap

from components.items.base_item import (
    BaseInspectorSection, ColorPickerButton, BackgroundDropBox
)


def create_scene_data(scene_id: str, name: str, width: int = 1920, height: int = 1080) -> dict:
    return {
        "id": scene_id,
        "type": "scene",
        "name": name,
        "resolution": (int(width), int(height)),
        "bg_color": "#181818",
        "bg_image_path": "",
        "nodes": [],
    }


def paint_scene_background(painter: QPainter, rect: QRect, scene: dict, default_bg: str = "#181818"):
    """Menggambar warna background & gambar background (.png/.jpeg/.jpg) pada panggung Scene."""
    if not scene:
        painter.fillRect(rect, QColor(default_bg))
        return

    bg_hex = str(scene.get("bg_color", default_bg) or default_bg)
    painter.fillRect(rect, QColor(bg_hex))

    bg_img_path = str(scene.get("bg_image_path", "")).strip()
    if bg_img_path and os.path.isfile(bg_img_path):
        pix = get_pixmap(bg_img_path)
        if not pix.isNull():
            painter.drawPixmap(rect, pix)


class InlineSceneRenameEditor(QLineEdit):
    """Editor nama Scene langsung saat panggung Scene di-double-click."""

    def __init__(self, scene_data: dict, manager, parent=None):
        super().__init__(parent)
        self.scene_id = scene_data["id"]
        self.manager = manager
        self.setText(str(scene_data.get("name", "")))
        self.selectAll()
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("""
            QLineEdit {
                background-color: #252526;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                font-size: 15px;
                font-weight: bold;
                padding: 4px 10px;
            }
        """)
        self.editingFinished.connect(self._commit)

    def _commit(self):
        new_name = self.text().strip()
        if new_name:
            current = self.manager.get_item_by_id(self.scene_id) or {}
            if current.get("name") != new_name:
                self.manager.update_item_properties(
                    self.scene_id, {"name": new_name}, record_history=True
                )
        self.deleteLater()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.deleteLater()
            return
        super().keyPressEvent(event)


class SceneInspectorSection(BaseInspectorSection):
    """Logika & tampilan properti khusus Scene di Inspector."""

    def __init__(self, item_data: dict, manager, parent=None):
        super().__init__(item_data, manager, parent)

        self.add_divider()
        self.add_section_title("Scene Background")

        form = QFormLayout()
        form.setSpacing(8)

        self.btn_bg_color = ColorPickerButton(self.item_data, "bg_color", manager, "#181818")
        form.addRow("Base Color:", self.btn_bg_color)
        self.root_layout.addLayout(form)

        # Box kosong khusus drag & drop .png / .jpeg / .jpg dari Folder Panel
        self.bg_drop_box = BackgroundDropBox(self.item_data, "bg_image_path", manager)
        self.root_layout.addWidget(self.bg_drop_box)

    def sync_from_data(self):
        super().sync_from_data()
        self.btn_bg_color.sync_from_data()
        self.bg_drop_box.sync_from_data()