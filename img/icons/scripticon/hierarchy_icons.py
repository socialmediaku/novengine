import os
from PySide6.QtCore import Qt, QRect, QPoint
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QBrush, QFont, QPolygon


# Mapping tipe node ke nama file icon di folder img/icons/ (tanpa ekstensi)
NODE_ICON_FILENAMES = {
    "scene": ["scene_item", "scene", "logo"],
    "panel": ["panel", "image"],
    "dialog_box": ["dialog_box", "textbox", "chat"],
    "text_pro": ["text_pro", "text pro", "text"],
    "text": ["text", "single_text"],
}


def resolve_hierarchy_node_icon(
    item_type: str,
    load_icon_fn=None,
    icons_dir: str = os.path.join("img", "icons"),
) -> QIcon:
    """
    Memuat custom icon dari folder img/icons/ berdasarkan tipe item.
    Urutan pencarian:
    1. File langsung di img/icons/<nama>.(svg|png|ico|webp) sesuai prioritas NODE_ICON_FILENAMES
    2. Fungsi load_icon_fn bawaan aplikasi (jika ada)
    3. Fallback ikon vektor bawaan
    """
    lookup_type = "text_pro" if item_type in ("text_pro", "single_text_pro", "dialog_name", "dialog_text") else item_type
    candidates = NODE_ICON_FILENAMES.get(lookup_type, [lookup_type])

    if os.path.isdir(icons_dir):
        for key in candidates:
            for ext in (".svg", ".png", ".ico", ".webp"):
                full_path = os.path.join(icons_dir, f"{key}{ext}")
                if os.path.isfile(full_path):
                    ic = QIcon(full_path)
                    if not ic.isNull():
                        return ic

    if callable(load_icon_fn):
        for key in candidates:
            ic = load_icon_fn(key)
            if ic and not ic.isNull():
                return ic

    return build_node_fallback_icon(lookup_type)


def build_node_fallback_icon(item_type: str) -> QIcon:
    """Membuat ikon vektor 16x16 jika file asset gambar di img/icons belum tersedia."""
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    if item_type == "scene":
        p.setPen(QPen(QColor("#4da6ff"), 1.4))
        p.setBrush(QColor(77, 166, 255, 45))
        p.drawRoundedRect(2, 3, 12, 10, 2, 2)
        p.drawLine(2, 6, 14, 6)
    elif item_type == "panel":
        p.setPen(QPen(QColor("#3fb950"), 1.4))
        p.setBrush(QColor(63, 185, 80, 45))
        p.drawRect(2, 2, 12, 12)
        p.setBrush(QColor("#3fb950"))
        p.drawEllipse(4, 4, 3, 3)
        p.drawPolygon(QPolygon([
            QPoint(3, 13), QPoint(7, 8), QPoint(10, 11), QPoint(12, 9), QPoint(13, 13)
        ]))
    elif item_type == "dialog_box":
        p.setPen(QPen(QColor("#ffd166"), 1.4))
        p.setBrush(QColor(255, 209, 102, 45))
        p.drawRoundedRect(2, 3, 12, 8, 2, 2)
        p.drawLine(5, 11, 4, 14)
        p.drawLine(4, 14, 8, 11)
    elif item_type == "text_pro":
        # Text Pro (single_text_pro, dialog_name, dialog_text)
        p.setPen(QPen(QColor("#a5d6ff"), 1.3))
        p.setBrush(QColor(165, 214, 255, 35))
        p.drawRoundedRect(2, 2, 12, 12, 2, 2)
        p.setFont(QFont("Segoe UI", 9, QFont.Bold))
        p.drawText(QRect(0, 0, 16, 16), Qt.AlignCenter, "T")
    elif item_type == "text":
        # Single text biasa
        p.setPen(QColor("#e0e0e0"))
        p.setFont(QFont("Segoe UI", 10, QFont.Bold))
        p.drawText(QRect(0, 0, 16, 16), Qt.AlignCenter, "T")
    else:
        p.setPen(QPen(QColor("#b0b0b0"), 1.3))
        p.drawRect(3, 3, 10, 10)

    p.end()
    return QIcon(pm)


def paint_eye_visibility_icon(
    painter: QPainter,
    rect: QRect,
    own_visible: bool,
    effectively_visible: bool,
    is_hovered: bool = False,
    is_selected: bool = False,
) -> None:
    """Menggambar ikon mata (Hide / Unhide) di sisi kanan baris item Hierarchy."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    cx = rect.center().x()
    cy = rect.center().y()

    if own_visible:
        if is_hovered or is_selected:
            col = QColor("#d4d4d4")
        elif effectively_visible:
            col = QColor("#8c8c8c")
        else:
            col = QColor("#555555")

        painter.setPen(QPen(col, 1.3))
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(cx - 6, cy - 4, 12, 8, 0, 180 * 16)
        painter.drawArc(cx - 6, cy - 4, 12, 8, 180 * 16, 180 * 16)
        painter.setBrush(QBrush(col))
        painter.drawEllipse(QPoint(cx, cy), 2, 2)
    else:
        col = QColor("#ff7b72") if is_hovered else QColor("#686868")
        painter.setPen(QPen(col, 1.3))
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(cx - 6, cy - 4, 12, 8, 180 * 16, 180 * 16)
        painter.drawLine(cx - 5, cy + 4, cx + 5, cy - 4)

    painter.restore()