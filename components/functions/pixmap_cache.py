# /components/functions/pixmap_cache.py
"""
Cache QPixmap agar gambar TIDAK di-decode dari disk pada setiap paintEvent / sync Inspector.
Cache otomatis tervalidasi ulang lewat mtime file, jadi gambar yang ditimpa di disk tetap ter-update.
"""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

_cache: dict[str, tuple[float, QPixmap]] = {}
_scaled_cache: dict[tuple, QPixmap] = {}
_SCALED_LIMIT = 48


def get_pixmap(path: str) -> QPixmap:
    """Mengembalikan QPixmap dari cache (load dari disk hanya saat pertama kali / file berubah)."""
    if not path:
        return QPixmap()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return QPixmap()

    hit = _cache.get(path)
    if hit is not None and hit[0] == mtime:
        return hit[1]

    pix = QPixmap(path)
    _cache[path] = (mtime, pix)
    # Versi scaled milik path ini sudah tidak valid
    for key in [k for k in _scaled_cache if k[0] == path]:
        _scaled_cache.pop(key, None)
    return pix


def get_scaled_pixmap(
    path: str,
    width: int,
    height: int,
    aspect=Qt.KeepAspectRatio,
    smooth: bool = True,
) -> QPixmap:
    """QPixmap.scaled() yang di-cache (key: path, mtime, ukuran, mode)."""
    src = get_pixmap(path)
    if src.isNull():
        return QPixmap()

    width, height = max(1, int(width)), max(1, int(height))
    mtime = _cache[path][0]
    key = (path, mtime, width, height, aspect, smooth)

    hit = _scaled_cache.get(key)
    if hit is not None:
        return hit

    mode = Qt.SmoothTransformation if smooth else Qt.FastTransformation
    scaled = src.scaled(width, height, aspect, mode)
    if len(_scaled_cache) >= _SCALED_LIMIT:
        _scaled_cache.clear()
    _scaled_cache[key] = scaled
    return scaled


def clear_pixmap_cache() -> None:
    _cache.clear()
    _scaled_cache.clear()