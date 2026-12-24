"""动态矢量图标生成（高 DPI 清晰，零外部素材依赖）."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)


def create_app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = size * 0.06
        rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
        radius = size * 0.24

        bg_path = QPainterPath()
        bg_path.addRoundedRect(rect, radius, radius)
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#2563EB"))
        grad.setColorAt(0.55, QColor("#0EA5E9"))
        grad.setColorAt(1.0, QColor("#14B8A6"))
        painter.fillPath(bg_path, grad)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 235))
        sun_r = size * 0.11
        painter.drawEllipse(QPointF(size * 0.70, size * 0.30), sun_r, sun_r)

        painter.setClipPath(bg_path)
        far_hill = QPainterPath()
        far_hill.moveTo(size * 0.32, size * 0.96)
        far_hill.lineTo(size * 0.66, size * 0.48)
        far_hill.lineTo(size * 1.02, size * 0.96)
        far_hill.closeSubpath()
        painter.fillPath(far_hill, QColor(255, 255, 255, 115))

        near_hill = QPainterPath()
        near_hill.moveTo(-size * 0.02, size * 0.96)
        near_hill.lineTo(size * 0.38, size * 0.44)
        near_hill.lineTo(size * 0.80, size * 0.96)
        near_hill.closeSubpath()
        painter.fillPath(near_hill, QColor(255, 255, 255, 220))

        painter.end()
        icon.addPixmap(pixmap)
    return icon
