# /components/functions/inspector/transform_section.py
from PySide6.QtWidgets import QWidget, QVBoxLayout, QFormLayout, QLabel, QSpinBox
from components.functions.inspector.scrubby_widget import ScrubLabel, should_record_history


class TransformSection(QWidget):
    """Komponen reusable Transform (X, Y, Width, Height, Rotation) untuk semua item kanvas."""

    def __init__(self, item_data: dict, manager, parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.manager = manager
        self._is_syncing = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header = QLabel("Transform")
        header.setStyleSheet(
            "color: #cccccc; font-size: 11px; font-weight: bold; "
            "border-bottom: 1px solid #3c3c3c; padding-bottom: 3px; margin-top: 4px;"
        )
        layout.addWidget(header)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        max_w, max_h = self._get_bounds(item_data)

        self.sb_x = self._make_spinbox(item_data.get("x", 0), 0, max_w, "x")
        self.sb_y = self._make_spinbox(item_data.get("y", 0), 0, max_h, "y")
        self.sb_w = self._make_spinbox(item_data.get("width", 100), 20, max_w, "width")
        self.sb_h = self._make_spinbox(item_data.get("height", 40), 20, max_h, "height")
        self.sb_rot = self._make_spinbox(item_data.get("rotation", 0), -360, 360, "rotation")

        form.addRow(ScrubLabel("X:", self.sb_x, self.manager, step_px=2), self.sb_x)
        form.addRow(ScrubLabel("Y:", self.sb_y, self.manager, step_px=2), self.sb_y)
        form.addRow(ScrubLabel("Width:", self.sb_w, self.manager, step_px=2), self.sb_w)
        form.addRow(ScrubLabel("Height:", self.sb_h, self.manager, step_px=2), self.sb_h)
        form.addRow(ScrubLabel("Rotation (°):", self.sb_rot, self.manager, step_px=3), self.sb_rot)

        layout.addLayout(form)

    def _get_bounds(self, data: dict) -> tuple[int, int]:
        max_w = self.manager.canvas_width
        max_h = self.manager.canvas_height
        parent_box = self.manager.get_item_by_id(data.get("parent_id"))
        if parent_box and parent_box.get("type") == "dialog_box":
            max_w = max(80, int(parent_box.get("width", max_w)))
            max_h = max(60, int(parent_box.get("height", max_h)))
        return max_w, max_h

    def _make_spinbox(self, val: int, min_v: int, max_v: int, prop_key: str) -> QSpinBox:
        sb = QSpinBox()
        sb.setRange(min_v, max_v)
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

    def sync_from_data(self, latest: dict):
        if not latest:
            return
        self._is_syncing = True
        try:
            max_w, max_h = self._get_bounds(latest)
            self.sb_x.setMaximum(max_w)
            self.sb_y.setMaximum(max_h)
            self.sb_w.setMaximum(max_w)
            self.sb_h.setMaximum(max_h)

            if not self.sb_x.hasFocus():
                self.sb_x.setValue(int(latest.get("x", 0)))
            if not self.sb_y.hasFocus():
                self.sb_y.setValue(int(latest.get("y", 0)))
            if not self.sb_w.hasFocus():
                self.sb_w.setValue(int(latest.get("width", 100)))
            if not self.sb_h.hasFocus():
                self.sb_h.setValue(int(latest.get("height", 40)))
            if not self.sb_rot.hasFocus():
                self.sb_rot.setValue(int(latest.get("rotation", 0)))
        finally:
            self._is_syncing = False