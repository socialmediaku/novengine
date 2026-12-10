# /components/functions/inspector/opacity_section.pyS
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QFormLayout, QHBoxLayout, QSlider, QSpinBox
from components.functions.inspector.scrubby_widget import ScrubLabel, should_record_history


def alpha_to_percent(alpha_255: int) -> int:
    return max(0, min(100, round(int(alpha_255) * 100 / 255)))


def percent_to_alpha(percent_100: int) -> int:
    return max(0, min(255, round(int(percent_100) * 255 / 100)))


class OpacityControl(QWidget):
    """
    Kontrol Opacity 0-100% dengan QSlider + QSpinBox + ScrubLabel.
    - use_255_scale=True  : otomatis mengonversi 0-100% <-> 0-255 (untuk fill_opacity / text_opacity).
    - use_255_scale=False : menyimpan langsung skala 0-100 (untuk panel opacity).
    - Menggeser slider atau scrub label hanya mencatat 1 langkah Undo/Redo.
    """

    def __init__(
        self,
        item_id: str,
        manager,
        initial_alpha: int = 255,
        prop_key: str = "fill_opacity",
        use_255_scale: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.item_id = item_id
        self.manager = manager
        self.prop_key = prop_key
        self.use_255_scale = use_255_scale
        self._is_syncing = False
        self._slider_dragging = False
        self._slider_start_val = 0
        self._slider_snapshot = None

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        initial_pct = (
            alpha_to_percent(initial_alpha)
            if self.use_255_scale
            else max(0, min(100, int(initial_alpha)))
        )

        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(initial_pct)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.slider.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 4px;
                background: #3a3a40;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #3b82f6;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #e4e4e7;
                border: 1px solid #3b82f6;
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            QSlider::handle:horizontal:hover {
                background: #ffffff;
            }
        """)

        self.sb_opacity = QSpinBox()
        self.sb_opacity.setRange(0, 100)
        self.sb_opacity.setSuffix("%")
        self.sb_opacity.setFixedWidth(62)
        self.sb_opacity.setValue(initial_pct)

        row_layout.addWidget(self.slider, 1)
        row_layout.addWidget(self.sb_opacity, 0)

        # Koneksi Slider (dengan snapshot Undo/Redo saat pressed -> released)
        self.slider.sliderPressed.connect(self._on_slider_pressed)
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.slider.sliderReleased.connect(self._on_slider_released)

        # Koneksi SpinBox & ScrubLabel
        self.sb_opacity.valueChanged.connect(self._on_spinbox_changed)

        self.label = ScrubLabel("Opacity:", self.sb_opacity, self.manager, step_px=3)
        form.addRow(self.label, row_widget)

    def _apply_value(self, pct: int, record_history: bool):
        stored_val = percent_to_alpha(pct) if self.use_255_scale else max(0, min(100, int(pct)))
        self.manager.update_item_properties(
            self.item_id,
            {self.prop_key: stored_val},
            record_history=record_history,
        )

    def _on_slider_pressed(self):
        self._slider_dragging = True
        self._slider_start_val = self.slider.value()
        if hasattr(self.manager, "capture_snapshot"):
            self._slider_snapshot = self.manager.capture_snapshot()
        else:
            self._slider_snapshot = None

    def _on_slider_changed(self, pct: int):
        if self._is_syncing:
            return
        self._is_syncing = True
        try:
            self.sb_opacity.setValue(pct)
        finally:
            self._is_syncing = False

        # Jika klik langsung pada track slider (bukan drag), langsung catat history
        record = not self._slider_dragging
        self._apply_value(pct, record_history=record)

    def _on_slider_released(self):
        if not self._slider_dragging:
            return
        self._slider_dragging = False
        if (
            self.slider.value() != self._slider_start_val
            and self._slider_snapshot is not None
            and hasattr(self.manager, "push_custom_snapshot")
        ):
            self.manager.push_custom_snapshot(self._slider_snapshot)
        self._slider_snapshot = None

    def _on_spinbox_changed(self, pct: int):
        if self._is_syncing:
            return
        self._is_syncing = True
        try:
            self.slider.setValue(pct)
        finally:
            self._is_syncing = False

        self._apply_value(pct, record_history=should_record_history(self.sb_opacity))

    def sync_from_alpha(self, raw_val: int):
        if self.sb_opacity.hasFocus() or self._slider_dragging:
            return
        self._is_syncing = True
        try:
            pct = (
                alpha_to_percent(raw_val)
                if self.use_255_scale
                else max(0, min(100, int(raw_val)))
            )
            self.slider.setValue(pct)
            self.sb_opacity.setValue(pct)
        finally:
            self._is_syncing = False