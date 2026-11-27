"""Programmsymbol: ein Fenster mit zwei Dateiansichten nebeneinander.

Wird zur Laufzeit gezeichnet, so braucht es weder Bilddateien noch das SVG-Modul von Qt.
"""
import struct

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap

SIZES = (16, 24, 32, 48, 64, 128, 256)

_FRAME = QColor("#26394d")
_TITLE = QColor("#2f6fb5")
_BODY = QColor("#e8edf3")
_PANE = QColor("#ffffff")
_ACTIVE = QColor("#2f6fb5")
_ROW = QColor("#9fb0c2")
_ROW_SEL = QColor("#cfe0f4")


def render(size: int) -> QImage:
    """Zeichnet das Symbol in der Größe size×size (Koordinaten intern 0…64)."""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    small = size < 32

    # Fensterrahmen mit Titelleiste
    outer = QRectF(3, 6, 58, 52)
    p.setPen(QPen(_FRAME, 3 if small else 2))
    p.setBrush(_BODY)
    p.drawRoundedRect(outer, 6, 6)
    p.setPen(Qt.NoPen)
    p.setBrush(_TITLE)
    p.drawRoundedRect(QRectF(4, 7, 56, 11), 5, 5)
    p.drawRect(QRectF(4, 12, 56, 6))

    # zwei Dateiansichten, die linke ist aktiv (blauer Rand)
    for i, x in enumerate((8, 34)):
        pane = QRectF(x, 22, 22, 32)
        active = i == 0
        p.setPen(QPen(_ACTIVE if active else _FRAME, 3 if small else (2 if active else 1.2)))
        p.setBrush(_PANE)
        p.drawRoundedRect(pane, 2, 2)
        if small:
            continue
        # Dateizeilen
        p.setPen(Qt.NoPen)
        for r in range(5):
            y = 26 + r * 5.5
            if active and r == 1:
                p.setBrush(_ROW_SEL)
                p.drawRect(QRectF(x + 1.5, y - 1.5, 19, 5))
            p.setBrush(_ROW)
            p.drawRoundedRect(QRectF(x + 3, y, 16 - (r % 3) * 3, 2), 1, 1)
    p.end()
    return img


def app_icon() -> QIcon:
    icon = QIcon()
    for s in SIZES:
        icon.addPixmap(QPixmap.fromImage(render(s)))
    return icon


def write_ico(path: str, sizes=SIZES):
    """Schreibt eine Windows-.ico mit allen Größen (PNG-komprimierte Einträge, ab Windows Vista)."""
    images = []
    for s in sizes:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        render(s).save(buf, "PNG")
        images.append((s, bytes(buf.data())))
    offset = 6 + 16 * len(images)
    head, data = [struct.pack("<HHH", 0, 1, len(images))], []
    for s, png in images:
        b = s if s < 256 else 0  # 0 bedeutet 256
        head.append(struct.pack("<BBBBHHII", b, b, 0, 0, 1, 32, len(png), offset))
        data.append(png)
        offset += len(png)
    with open(path, "wb") as f:
        f.write(b"".join(head + data))
