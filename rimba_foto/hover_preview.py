"""Pratinjau thumbnail kecil yang muncul di dekat kursor saat melayang di atas titik foto."""
import os
from collections import OrderedDict

from qgis.PyQt.QtCore import QPoint, Qt
from qgis.PyQt.QtGui import QImageReader, QPixmap
from qgis.PyQt.QtWidgets import QFrame, QLabel, QVBoxLayout

THUMB = 280
CACHE_SIZE = 80


class ThumbCache:
    def __init__(self):
        self._items = OrderedDict()

    def get(self, path):
        if path in self._items:
            self._items.move_to_end(path)
            return self._items[path]
        pix = None
        if path and os.path.exists(path):
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                size.scale(THUMB * 2, THUMB * 2, Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(size)
            img = reader.read()
            if not img.isNull():
                pix = QPixmap.fromImage(img).scaled(
                    THUMB, THUMB,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
        self._items[path] = pix
        if len(self._items) > CACHE_SIZE:
            self._items.popitem(last=False)
        return pix


class HoverPreview(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet(
            "QFrame { background: #202020; border: 1px solid #888; }"
            "QLabel { color: #eee; border: none; }"
        )
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption = QLabel()
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)
        layout.addWidget(self.image)
        layout.addWidget(self.caption)
        self.cache = ThumbCache()
        self.current_path = None

    def show_for(self, path, caption, global_pos):
        if path != self.current_path:
            self.current_path = path
            pix = self.cache.get(path)
            if pix is None:
                self.image.setPixmap(QPixmap())
                self.image.setText("Foto tidak ditemukan")
            else:
                self.image.setText("")
                self.image.setPixmap(pix)
            self.caption.setText(caption)
            self.adjustSize()
        self.move(self._place(global_pos))
        if not self.isVisible():
            self.show()

    def _place(self, gp):
        pos = gp + QPoint(18, 18)
        screen = self.screen().availableGeometry() if hasattr(self, "screen") and self.screen() else None
        if screen is not None:
            if pos.x() + self.width() > screen.right():
                pos.setX(gp.x() - self.width() - 18)
            if pos.y() + self.height() > screen.bottom():
                pos.setY(gp.y() - self.height() - 18)
        return pos

    def hide_preview(self):
        self.current_path = None
        self.hide()
