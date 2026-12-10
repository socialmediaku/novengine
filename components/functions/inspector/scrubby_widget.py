# /components/functions/inspector/scrubby_widget.py
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSpinBox


class ScrubLabel(QLabel):
    """
    Label interaktif: klik lalu geser kiri/kanan untuk mengubah nilai QSpinBox.
    Hanya mencatat 1 langkah Undo/Redo (dari nilai awal ke nilai akhir saat mouse dilepas).
    """

    def __init__(self, text: str, target_spinbox: QSpinBox, manager=None, step_px: int = 3, parent=None):
        super().__init__(text, parent)
        self.target_spinbox = target_spinbox
        self.manager = manager
        self.step_px = max(1, int(step_px))
        self._dragging = False
        self._last_x = 0
        self._accum_dx = 0
        self._start_val = 0
        self._snapshot_before = None

        self.setCursor(Qt.SizeHorCursor)
        self.setToolTip("Klik lalu geser kiri/kanan untuk mengubah nilai (tahan Shift untuk 5x lebih cepat)")
        self.setStyleSheet("""
            QLabel {
                color: #a1a1aa;
                background: transparent;
            }
            QLabel:hover {
                color: #60a5fa;
            }
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.target_spinbox is not None:
            self._dragging = True
            self._last_x = int(event.globalPosition().x())
            self._accum_dx = 0
            self._start_val = self.target_spinbox.value()
            self.target_spinbox.setProperty("_is_scrubbing", True)

            if self.manager is not None and hasattr(self.manager, "capture_snapshot"):
                self._snapshot_before = self.manager.capture_snapshot()
            else:
                self._snapshot_before = None

            self.grabMouse()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and self.target_spinbox is not None:
            curr_x = int(event.globalPosition().x())
            dx = curr_x - self._last_x
            self._last_x = curr_x
            self._accum_dx += dx

            steps = int(self._accum_dx / self.step_px)
            if steps != 0:
                self._accum_dx -= steps * self.step_px
                multiplier = 5 if (event.modifiers() & Qt.ShiftModifier) else 1
                new_val = self.target_spinbox.value() + (steps * self.target_spinbox.singleStep() * multiplier)
                new_val = max(self.target_spinbox.minimum(), min(self.target_spinbox.maximum(), new_val))
                self.target_spinbox.setValue(new_val)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.LeftButton:
            self._dragging = False
            self.releaseMouse()

            if self.target_spinbox is not None:
                self.target_spinbox.setProperty("_is_scrubbing", False)
                end_val = self.target_spinbox.value()
                if (
                    end_val != self._start_val
                    and self._snapshot_before is not None
                    and self.manager is not None
                    and hasattr(self.manager, "push_custom_snapshot")
                ):
                    self.manager.push_custom_snapshot(self._snapshot_before)

            self._snapshot_before = None
            event.accept()
            return
        super().mouseReleaseEvent(event)


def should_record_history(spinbox: QSpinBox) -> bool:
    """Mengembalikan False jika spinbox sedang di-scrub agar tidak membanjiri stack Undo."""
    return not bool(spinbox.property("_is_scrubbing"))