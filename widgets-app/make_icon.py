import struct
import sys

from PySide6.QtCore import Qt, QRectF, QBuffer, QIODevice
from PySide6.QtGui import (
    QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter,
)


def render_icon(size):
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    margin = size * 0.06
    rect = QRectF(margin, margin, size - margin * 2, size - margin * 2)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#6aa1ff"))
    grad.setColorAt(0.55, QColor("#3d7ff6"))
    grad.setColorAt(1.0, QColor("#2457c5"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    radius = size * 0.23
    p.drawRoundedRect(rect, radius, radius)
    p.setPen(QColor(255, 255, 255, 235))
    font = QFont("Segoe UI")
    font.setPixelSize(int(size * 0.56))
    font.setWeight(QFont.Weight.DemiBold)
    p.setFont(font)
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "\u20bd")
    p.end()
    return img


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "icon.ico"
    app = QGuiApplication(sys.argv)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = []
    for size in sizes:
        img = render_icon(size)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        images.append((size, bytes(buf.data())))
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    blobs = b""
    for size, data in images:
        dim = 0 if size == 256 else size
        entries += struct.pack(
            "<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset
        )
        blobs += data
        offset += len(data)
    with open(out, "wb") as f:
        f.write(header + entries + blobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
