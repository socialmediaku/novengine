# /components/items/base_item.py
import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from components.functions.pixmap_cache import get_scaled_pixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit,
    QLabel, QPushButton, QSlider, QSpinBox, QColorDialog, QFrame, QSizePolicy
)

ALLOWED_BG_EXTENSIONS = {".png", ".jpeg", ".jpg"}


class HistoryLineEdit(QLineEdit):
    """QLineEdit yang menyimpan snapshot Undo saat selesai mengetik (editingFinished)."""

    def __init__(self, on_commit_fn, parent=None):
        super().__init__(parent)
        self._on_commit_fn = on_commit_fn
        self.editingFinished.connect(self._handle_finished)

    def _handle_finished(self):
        if callable(self._on_commit_fn):
            self._on_commit_fn()


class HistorySpinBox(QSpinBox):
    """QSpinBox yang menyimpan snapshot Undo saat selesai diubah (editingFinished)."""

    def __init__(self, on_commit_fn, parent=None):
        super().__init__(parent)
        self._on_commit_fn = on_commit_fn
        self.editingFinished.connect(self._handle_finished)

    def _handle_finished(self):
        if callable(self._on_commit_fn):
            self._on_commit_fn()


class ColorPickerButton(QPushButton):
    """Tombol pemilih warna dengan preview swatch & pencatatan Undo/Redo otomatis."""

    def __init__(self, item_data: dict, field_key: str, manager, default_hex: str = "#ffffff", parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.field_key = field_key
        self.manager = manager
        self.default_hex = default_hex
        self.setFixedHeight(26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self._pick_color)
        self.sync_from_data()

    def _pick_color(self):
        current = self.manager.get_item_by_id(self.item_id) or {}
        curr_hex = str(current.get(self.field_key, self.default_hex))
        color = QColorDialog.getColor(QColor(curr_hex), self, "Pilih Warna")
        if color.isValid():
            new_hex = color.name().lower()
            if new_hex != curr_hex.lower():
                self.manager.update_item_properties(
                    self.item_id, {self.field_key: new_hex}, record_history=True
                )
                self.sync_from_data()

    def sync_from_data(self):
        current = self.manager.get_item_by_id(self.item_id) or {}
        hex_val = str(current.get(self.field_key, self.default_hex))
        qcol = QColor(hex_val)
        text_col = "#000000" if qcol.lightness() > 140 else "#ffffff"
        self.setText(hex_val.upper())
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {hex_val};
                color: {text_col};
                border: 1px solid #4a4a4a;
                border-radius: 3px;
                font-size: 11px;
                font-weight: bold;
                padding: 2px 8px;
            }}
            QPushButton:hover {{
                border: 1px solid #888888;
            }}
        """)


class OpacitySliderRow(QWidget):
    """Baris slider + spinbox responsif untuk mengatur Opacity (0 - 100%)."""

    def __init__(self, item_data: dict, field_key: str, manager, default_val: int = 100, parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.field_key = field_key
        self.manager = manager
        self.default_val = default_val
        self._is_syncing = False
        self._drag_snapshot = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.sliderPressed.connect(self._on_slider_pressed)
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.slider.sliderReleased.connect(self._on_slider_released)
        layout.addWidget(self.slider, 1)

        self.spin = QSpinBox()
        self.spin.setRange(0, 100)
        self.spin.setSuffix("%")
        self.spin.setFixedWidth(54)
        self.spin.valueChanged.connect(self._on_spin_changed)
        layout.addWidget(self.spin)

        self.sync_from_data()

    def _on_slider_pressed(self):
        self._drag_snapshot = self.manager.capture_snapshot()

    def _on_slider_changed(self, val: int):
        if self._is_syncing:
            return
        self._is_syncing = True
        self.spin.setValue(val)
        self._is_syncing = False
        self.manager.update_item_properties(
            self.item_id, {self.field_key: int(val)}, record_history=False
        )

    def _on_slider_released(self):
        if self._drag_snapshot is not None:
            self.manager.push_custom_snapshot(self._drag_snapshot)
            self._drag_snapshot = None

    def _on_spin_changed(self, val: int):
        if self._is_syncing:
            return
        self._is_syncing = True
        self.slider.setValue(val)
        self._is_syncing = False
        self.manager.update_item_properties(
            self.item_id, {self.field_key: int(val)}, record_history=True
        )

    def sync_from_data(self):
        current = self.manager.get_item_by_id(self.item_id) or {}
        val = int(current.get(self.field_key, self.default_val))
        self._is_syncing = True
        self.slider.setValue(val)
        self.spin.setValue(val)
        self._is_syncing = False


class TransformSectionWidget(QWidget):
    """Widget responsif pengatur posisi (X, Y), ukuran (Width, Height), dan rotasi (Rotation)."""

    def __init__(self, item_data: dict, manager, parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.manager = manager
        self._is_syncing = False
        self._pending_snapshot = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QLabel("Transform")
        title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 12px;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        row_pos = QHBoxLayout()
        row_pos.setSpacing(4)
        self.spin_x = HistorySpinBox(self._commit_snapshot)
        self.spin_x.setRange(-10000, 10000)
        self.spin_x.setMinimumWidth(45)
        self.spin_x.valueChanged.connect(lambda v: self._on_field_changed("x", v))

        self.spin_y = HistorySpinBox(self._commit_snapshot)
        self.spin_y.setRange(-10000, 10000)
        self.spin_y.setMinimumWidth(45)
        self.spin_y.valueChanged.connect(lambda v: self._on_field_changed("y", v))

        row_pos.addWidget(QLabel("X:"))
        row_pos.addWidget(self.spin_x, 1)
        row_pos.addWidget(QLabel("Y:"))
        row_pos.addWidget(self.spin_y, 1)
        form.addRow("Position:", row_pos)

        row_size = QHBoxLayout()
        row_size.setSpacing(4)
        self.spin_w = HistorySpinBox(self._commit_snapshot)
        self.spin_w.setRange(10, 10000)
        self.spin_w.setMinimumWidth(45)
        self.spin_w.valueChanged.connect(lambda v: self._on_field_changed("width", v))

        self.spin_h = HistorySpinBox(self._commit_snapshot)
        self.spin_h.setRange(10, 10000)
        self.spin_h.setMinimumWidth(45)
        self.spin_h.valueChanged.connect(lambda v: self._on_field_changed("height", v))

        row_size.addWidget(QLabel("W:"))
        row_size.addWidget(self.spin_w, 1)
        row_size.addWidget(QLabel("H:"))
        row_size.addWidget(self.spin_h, 1)
        form.addRow("Size:", row_size)

        self.spin_rot = HistorySpinBox(self._commit_snapshot)
        self.spin_rot.setRange(-360, 360)
        self.spin_rot.setSuffix("°")
        self.spin_rot.valueChanged.connect(lambda v: self._on_field_changed("rotation", v))
        form.addRow("Rotation:", self.spin_rot)

        layout.addLayout(form)
        self.sync_from_data()

    def _on_field_changed(self, key: str, val: int):
        if self._is_syncing:
            return
        if self._pending_snapshot is None:
            self._pending_snapshot = self.manager.capture_snapshot()
        self.manager.update_item_properties(
            self.item_id, {key: int(val)}, record_history=False
        )

    def _commit_snapshot(self):
        if self._pending_snapshot is not None:
            self.manager.push_custom_snapshot(self._pending_snapshot)
            self._pending_snapshot = None

    def sync_from_data(self):
        current = self.manager.get_item_by_id(self.item_id) or {}
        self._is_syncing = True
        self.spin_x.setValue(int(current.get("x", 0)))
        self.spin_y.setValue(int(current.get("y", 0)))
        self.spin_w.setValue(int(current.get("width", 200)))
        self.spin_h.setValue(int(current.get("height", 200)))
        self.spin_rot.setValue(int(current.get("rotation", 0)))
        self._is_syncing = False


class BackgroundDropBox(QWidget):
    """
    Kotak kosong (Drop Zone) responsif untuk Background (.png, .jpeg, .jpg)
    dengan pencatatan Undo dan Redo penuh saat gambar diisi maupun di-clear.
    """

    def __init__(self, item_data: dict, field_key: str, manager, parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.field_key = field_key
        self.manager = manager
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setStyleSheet("background: transparent;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.drop_box = QLabel()
        self.drop_box.setMinimumHeight(96)
        self.drop_box.setAlignment(Qt.AlignCenter)
        self.drop_box.setWordWrap(True)
        self.drop_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.drop_box.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.drop_box)

        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)
        bottom_row.setSpacing(6)

        self.lbl_filename = QLabel("Kosong")
        self.lbl_filename.setStyleSheet("color: #888888; font-size: 11px; background: transparent;")
        bottom_row.addWidget(self.lbl_filename, 1)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setFixedHeight(22)
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.setStyleSheet("""
            QPushButton {
                background-color: #333337;
                color: #cccccc;
                border: 1px solid #4a4a4a;
                border-radius: 3px;
                padding: 1px 8px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #a83232;
                color: #ffffff;
                border: 1px solid #d9534f;
            }
        """)
        self.btn_clear.clicked.connect(self._clear_background)
        bottom_row.addWidget(self.btn_clear)

        layout.addLayout(bottom_row)

        self._set_box_style(state="normal")
        self.sync_from_data()

    def _set_box_style(self, state: str = "normal"):
        if state == "valid":
            border = "2px dashed #3fb950"
            bg = "rgba(63, 185, 80, 0.14)"
        elif state == "invalid":
            border = "2px dashed #f85149"
            bg = "rgba(248, 81, 73, 0.14)"
        else:
            border = "1.5px dashed #555555"
            bg = "#1b1b1d"

        self.drop_box.setStyleSheet(f"""
            QLabel {{
                background-color: {bg};
                border: {border};
                border-radius: 6px;
                color: #777777;
                font-size: 11px;
                padding: 6px;
            }}
        """)

    def _extract_valid_image_path(self, mime_data) -> str:
        candidate_paths = []
        if mime_data.hasUrls():
            for url in mime_data.urls():
                if url.isLocalFile():
                    candidate_paths.append(url.toLocalFile())
        if not candidate_paths and mime_data.hasText():
            txt = mime_data.text().strip()
            if txt:
                candidate_paths.append(txt)

        for local_path in candidate_paths:
            if os.path.isfile(local_path):
                ext = os.path.splitext(local_path)[1].lower()
                if ext in ALLOWED_BG_EXTENSIONS:
                    return os.path.abspath(local_path)
        return ""

    def dragEnterEvent(self, event):
        valid_path = self._extract_valid_image_path(event.mimeData())
        if valid_path:
            self._set_box_style(state="valid")
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            self._set_box_style(state="invalid")
            event.ignore()

    def dragMoveEvent(self, event):
        valid_path = self._extract_valid_image_path(event.mimeData())
        if valid_path:
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_box_style(state="normal")
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_box_style(state="normal")
        valid_path = self._extract_valid_image_path(event.mimeData())
        if valid_path:
            current = self.manager.get_item_by_id(self.item_id) or {}
            if str(current.get(self.field_key, "")) != valid_path:
                self.manager.update_item_properties(
                    self.item_id, {self.field_key: valid_path}, record_history=True
                )
                self.sync_from_data()
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def _clear_background(self):
        current = self.manager.get_item_by_id(self.item_id) or {}
        if current.get(self.field_key):
            self.manager.update_item_properties(
                self.item_id, {self.field_key: ""}, record_history=True
            )
            self.sync_from_data()

    def sync_from_data(self):
        current = self.manager.get_item_by_id(self.item_id) or {}
        img_path = str(current.get(self.field_key, "")).strip()

        # Lewati kerja ulang (decode/scale/setStyleSheet) jika gambar tidak berubah.
        try:
            mtime = os.path.getmtime(img_path) if img_path else 0
        except OSError:
            mtime = -1
        sync_key = (img_path, mtime)
        if getattr(self, "_last_sync_key", None) == sync_key:
            return
        self._last_sync_key = sync_key

        if img_path and os.path.isfile(img_path):
            scaled = get_scaled_pixmap(img_path, 200, 84, Qt.KeepAspectRatio)
            if not scaled.isNull():
                self.drop_box.setPixmap(scaled)
                self.drop_box.setText("")
                self.lbl_filename.setText(os.path.basename(img_path))
                self.lbl_filename.setStyleSheet("color: #cccccc; font-size: 11px; background: transparent;")
                self.btn_clear.setVisible(True)
                return

        self.drop_box.setPixmap(QPixmap())
        self.drop_box.setText("Drop Background Image\n(.png, .jpeg, .jpg)")
        self.lbl_filename.setText("Kosong")
        self.lbl_filename.setStyleSheet("color: #777777; font-size: 11px; background: transparent;")
        self.btn_clear.setVisible(False)


class BaseInspectorSection(QWidget):
    """Base Inspector Section untuk semua item (Scene, Panel, Text Box)."""

    def __init__(self, item_data: dict, manager, parent=None):
        super().__init__(parent)
        self.item_data = item_data
        self.item_id = item_data["id"]
        self.manager = manager
        self._is_syncing = False
        self._name_snapshot = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(8)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.edit_name = HistoryLineEdit(self._commit_name_snapshot)
        self.edit_name.setText(str(self.item_data.get("name", "")))
        self.edit_name.textEdited.connect(self._on_name_edited)
        form.addRow("Name:", self.edit_name)

        lbl_type = QLabel(str(self.item_data.get("type", "")).capitalize())
        lbl_type.setStyleSheet("color: #9e9e9e;")
        form.addRow("Type:", lbl_type)

        self.root_layout.addLayout(form)

    def _on_name_edited(self, text: str):
        if self._is_syncing:
            return
        if self._name_snapshot is None:
            self._name_snapshot = self.manager.capture_snapshot()
        self.manager.update_item_properties(
            self.item_id, {"name": text}, record_history=False
        )

    def _commit_name_snapshot(self):
        if self._name_snapshot is not None:
            self.manager.push_custom_snapshot(self._name_snapshot)
            self._name_snapshot = None

    def add_divider(self):
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("background-color: #333333; max-height: 1px;")
        self.root_layout.addWidget(line)

    def add_section_title(self, text: str):
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 12px;")
        self.root_layout.addWidget(lbl)

    def sync_from_data(self):
        current = self.manager.get_item_by_id(self.item_id) or self.item_data
        self.item_data = current
        self._is_syncing = True
        if not self.edit_name.hasFocus():
            self.edit_name.setText(str(current.get("name", "")))
        self._is_syncing = False