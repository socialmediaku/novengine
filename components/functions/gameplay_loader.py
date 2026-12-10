# /components/functions/gameplay_loader.py
import os
from PySide6.QtCore import Qt, QTimer, QObject, Signal, QPropertyAnimation, QEasingCurve, QRectF
from PySide6.QtGui import QPixmap, QPixmapCache, QPainter, QPen, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QGraphicsOpacityEffect
)


class CircularLoadingSpinner(QWidget):
    """Indikator loading berbentuk lingkaran (arc spinner) yang berputar mulus."""

    def __init__(self, size: int = 38, line_width: int = 3, parent: QWidget | None = None):
        super().__init__(parent)
        self._size = size
        self._line_width = line_width
        self._angle = 0
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(16)  # ~60 FPS
        self._spin_timer.timeout.connect(self._advance_angle)

    def start(self):
        if not self._spin_timer.isActive():
            self._spin_timer.start()

    def stop(self):
        self._spin_timer.stop()

    def _advance_angle(self):
        self._angle = (self._angle - 10) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        margin = self._line_width / 2.0 + 2.0
        rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)

        # Cincin dasar tipis (track lingkaran)
        track_pen = QPen(QColor(255, 255, 255, 38), self._line_width, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(track_pen)
        painter.drawEllipse(rect)

        # Busur aktif berputar (arc 105 derajat)
        arc_pen = QPen(QColor(244, 244, 246, 235), self._line_width, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(arc_pen)
        painter.drawArc(rect, self._angle * 16, 105 * 16)


class GameplayLoadingOverlay(QWidget):
    """
    Overlay layar hitam penuh (#000000) dengan spinner bulat di tengah
    untuk menutupi proses load Scene/Gameplay, lalu fade-out mulus saat siap.
    """

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setStyleSheet("background-color: #000000;")

        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity_effect)

        self._fade_anim = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        self._fade_anim.setDuration(260)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(12)

        self.spinner = CircularLoadingSpinner(size=40, line_width=3, parent=self)
        layout.addWidget(self.spinner, 0, Qt.AlignCenter)

        self.lbl_status = QLabel("Loading...")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setStyleSheet(
            "color: #a1a1aa; font-size: 11.5px; font-weight: 500; "
            "letter-spacing: 0.5px; background: transparent;"
        )
        layout.addWidget(self.lbl_status, 0, Qt.AlignCenter)

        self.hide()

    def show_loading(self, text: str = "Loading..."):
        self._fade_anim.stop()
        self._opacity_effect.setOpacity(1.0)
        self.lbl_status.setText(text)
        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.spinner.start()

    def set_progress(self, percent: int, text: str | None = None):
        if text:
            self.lbl_status.setText(text)

    def fade_out_and_hide(self):
        if not self.isVisible():
            return
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self._opacity_effect.opacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self):
        self.spinner.stop()
        self.hide()
        self._opacity_effect.setOpacity(1.0)


class GameplayPreloader(QObject):
    """
    Menutup layar Gameplay dengan layar hitam + spinner bulat sementara seluruh
    aset gambar & timeline Scene disiapkan di balik layar.
    """

    ready_to_play = Signal()

    def __init__(self, item_manager, gameplay_viewport: QWidget, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.viewport = gameplay_viewport
        self.overlay = GameplayLoadingOverlay(gameplay_viewport)

        QPixmapCache.setCacheLimit(128 * 1024)

        self._pending_paths: list[str] = []
        self._total_assets: int = 0
        self._step_timer = QTimer(self)
        self._step_timer.setInterval(12)
        self._step_timer.timeout.connect(self._process_next_chunk)

        self.viewport.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self.viewport and event.type() == event.Type.Resize:
            if self.overlay.isVisible():
                self.overlay.setGeometry(self.viewport.rect())
        return super().eventFilter(obj, event)

    def _collect_all_project_image_paths(self) -> list[str]:
        paths: list[str] = []
        seen: set[str] = set()

        for scene in self.manager.scenes.values():
            bg = scene.get("bg_image_path", "")
            if bg and bg not in seen and os.path.isfile(bg):
                seen.add(bg)
                paths.append(bg)

            for node in scene.get("nodes", []):
                img = node.get("image_path", "")
                if img and img not in seen and os.path.isfile(img):
                    seen.add(img)
                    paths.append(img)

        return paths

    def start_smooth_play(self):
        """Tampilkan layar hitam + spinner bulat, pre-load aset, lalu fade-in ke Gameplay."""
        self._step_timer.stop()
        self._pending_paths = self._collect_all_project_image_paths()
        self._total_assets = len(self._pending_paths)

        self.overlay.show_loading("Loading Scene...")
        self.overlay.repaint()  # Pastikan layar hitam langsung menggambar sebelum load berjalan

        QTimer.singleShot(25, self._begin_asset_warmup)

    def _begin_asset_warmup(self):
        if self._total_assets == 0:
            QTimer.singleShot(80, self._finish_loading)
            return
        self._step_timer.start()

    def _process_next_chunk(self):
        batch_size = 2
        for _ in range(batch_size):
            if not self._pending_paths:
                break
            path = self._pending_paths.pop(0)
            cache_key = f"nov_preload::{os.path.abspath(path)}"
            if QPixmapCache.find(cache_key) is None:
                pix = QPixmap(path)
                if not pix.isNull():
                    QPixmapCache.insert(cache_key, pix)

        done = self._total_assets - len(self._pending_paths)
        self.overlay.set_progress(0, f"Loading... ({done}/{self._total_assets})")

        if not self._pending_paths:
            self._step_timer.stop()
            QTimer.singleShot(50, self._finish_loading)

    def _finish_loading(self):
        self.ready_to_play.emit()
        QTimer.singleShot(40, self.overlay.fade_out_and_hide)

    def cancel(self):
        self._step_timer.stop()
        self._pending_paths.clear()
        self.overlay.spinner.stop()
        self.overlay.hide()