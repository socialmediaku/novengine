# /components/animations/slide_anim.py
from PySide6.QtCore import QPoint, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import QWidget, QGraphicsOpacityEffect

SLIDE_UP_TEMPLATE = {
    "id": "slide_up",
    "name": "Slide Up",
    "badge": "↑",
    "accent": "#d2a8ff",
    "category": "Universal",
    "target_types": ["panel", "dialog_box", "dialog_name", "dialog_text", "text"],
    "description": "Masuk bergeser dari bawah ke titik transform asli item.",
    "defaults": {
        "type": "slide_up",
        "name": "Slide Up",
        "duration_ms": 400,
        "offset_px": 28,
        "delay_ms": 0,
    },
}

SLIDE_LEFT_TEMPLATE = {
    "id": "slide_left",
    "name": "Slide Left",
    "badge": "←",
    "accent": "#ffd166",
    "category": "Universal",
    "target_types": ["panel", "dialog_box", "dialog_name", "dialog_text", "text"],
    "description": "Masuk bergeser dari samping kanan ke titik transform asli item.",
    "defaults": {
        "type": "slide_left",
        "name": "Slide Left",
        "duration_ms": 400,
        "offset_px": 40,
        "delay_ms": 0,
    },
}


def run_slide_animation(
    widget: QWidget,
    cfg: dict,
    duration: int,
    node_data: dict = None,
    scale: float = 1.0
) -> list:
    """Menggeser posisi (pos) menuju titik asli widget tanpa mengubah width/height maupun offset kanvas."""
    atype = cfg.get("type")
    raw_offset = int(cfg.get("offset_px", 30))
    scaled_offset = round(raw_offset * scale)

    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)

    # Ambil titik posisi asli widget yang sudah terpasang di kanvas (mempertahankan offset_x/offset_y)
    stored_pos = widget.property("_nov_base_pos")
    if isinstance(stored_pos, QPoint):
        end_pos = QPoint(stored_pos)
    else:
        end_pos = QPoint(widget.pos())
        widget.setProperty("_nov_base_pos", QPoint(end_pos))

    start_pos = QPoint(end_pos)
    if atype == "slide_up":
        start_pos.setY(end_pos.y() + scaled_offset)
    else:  # slide_left
        start_pos.setX(end_pos.x() + scaled_offset)

    # Hanya ubah posisi (move), ukuran (width & height) tetap utuh
    widget.move(start_pos)
    effect.setOpacity(0.0)

    anim_pos = QPropertyAnimation(widget, b"pos", widget)
    anim_pos.setDuration(duration)
    anim_pos.setStartValue(start_pos)
    anim_pos.setEndValue(end_pos)
    anim_pos.setEasingCurve(QEasingCurve.OutCubic)
    anim_pos.start()

    anim_op = QPropertyAnimation(effect, b"opacity", widget)
    anim_op.setDuration(duration)
    anim_op.setStartValue(0.0)
    anim_op.setEndValue(1.0)
    anim_op.setEasingCurve(QEasingCurve.OutCubic)
    anim_op.start()

    return [anim_pos, anim_op]