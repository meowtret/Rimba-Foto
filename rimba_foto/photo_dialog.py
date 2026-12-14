"""Jendela pop-up untuk menampilkan foto geotag."""
import os

from qgis.PyQt.QtCore import QSettings, QSize, Qt, QUrl
from qgis.PyQt.QtGui import (
    QColor,
    QDesktopServices,
    QGuiApplication,
    QImageReader,
    QKeySequence,
    QPainter,
    QPixmap,
    QTransform,
)
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeatureRequest,
    QgsGeometry,
    QgsProject,
    Qgis,
)
from qgis.gui import QgsRubberBand

try:  # Qt6 memindahkan QShortcut ke QtGui
    from qgis.PyQt.QtGui import QShortcut
except ImportError:
    from qgis.PyQt.QtWidgets import QShortcut

from .photo_utils import resolve_path

MAX_DECODE = 2400  # sisi terpanjang saat decode, supaya foto 12+ MP tetap cepat
COMPASS = ["U", "UTL", "TL", "TTL", "T", "TTg", "Tg", "STg",
           "S", "SBD", "BD", "BBD", "B", "BBL", "BL", "UBL"]


def compass_label(deg):
    try:
        d = float(deg) % 360
    except (TypeError, ValueError):
        return ""
    return COMPASS[int((d + 11.25) // 22.5) % 16]


class ImageView(QWidget):
    """Area gambar yang menyesuaikan ukuran jendela dan tetap proporsional."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = None
        self._message = ""
        self.on_double_click = None
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_pixmap(self, pixmap):
        self._pixmap = pixmap
        self._message = ""
        self.update()

    def set_message(self, text):
        self._pixmap = None
        self._message = text
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(30, 30, 30))
        if self._pixmap is not None and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        elif self._message:
            painter.setPen(QColor(220, 220, 220))
            painter.drawText(
                self.rect().adjusted(16, 16, -16, -16),
                int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
                self._message,
            )
        painter.end()

    def mouseDoubleClickEvent(self, event):
        if self.on_double_click:
            self.on_double_click()


class PhotoDialog(QDialog):
    SETTINGS_KEY = "RimbaFoto/geometry"

    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.layer = None
        self.field = None
        self.order = []      # daftar feature id urut waktu
        self.index = -1
        self.current_path = None
        self.current_latlon = None
        self.extra_rotation = 0
        self._base_pixmap = None

        self.setWindowTitle("Rimba Foto")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.Tool)
        self.setModal(False)

        # --- komponen ---
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: bold; font-size: 11pt;")
        self.counter = QLabel()
        self.counter.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.image = ImageView()
        self.image.on_double_click = self.open_photo
        self.image.setToolTip("Klik dua kali untuk membuka foto di aplikasi bawaan Windows")

        self.lbl_time = QLabel()
        self.lbl_coord = QLabel()
        self.lbl_coord.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_alt = QLabel()
        self.lbl_dir = QLabel()
        self.lbl_path = QLabel()
        self.lbl_path.setWordWrap(True)
        self.lbl_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_path.setStyleSheet("color: gray;")

        form = QFormLayout()
        form.addRow("Waktu", self.lbl_time)
        form.addRow("Koordinat", self.lbl_coord)
        form.addRow("Ketinggian", self.lbl_alt)
        form.addRow("Arah", self.lbl_dir)
        form.addRow("File", self.lbl_path)

        self.btn_prev = QPushButton("◀ Sebelumnya")
        self.btn_next = QPushButton("Berikutnya ▶")
        self.btn_rot_l = QPushButton("⟲")
        self.btn_rot_r = QPushButton("⟳")
        self.btn_rot_l.setToolTip("Putar 90° ke kiri")
        self.btn_rot_r.setToolTip("Putar 90° ke kanan")
        self.btn_zoom = QPushButton("Zoom ke titik")
        self.btn_open = QPushButton("Buka foto")
        self.btn_folder = QPushButton("Buka folder")
        self.btn_copy = QPushButton("Salin koordinat")
        for b in (self.btn_rot_l, self.btn_rot_r):
            b.setFixedWidth(36)

        nav = QHBoxLayout()
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.btn_next)
        nav.addStretch()
        nav.addWidget(self.btn_rot_l)
        nav.addWidget(self.btn_rot_r)

        actions = QHBoxLayout()
        actions.addWidget(self.btn_zoom)
        actions.addWidget(self.btn_copy)
        actions.addStretch()
        actions.addWidget(self.btn_open)
        actions.addWidget(self.btn_folder)

        header = QHBoxLayout()
        header.addWidget(self.title, 1)
        header.addWidget(self.counter)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self.image, 1)
        layout.addLayout(nav)
        layout.addLayout(form)
        layout.addLayout(actions)

        # --- sinyal ---
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.btn_rot_l.clicked.connect(lambda: self.rotate(-90))
        self.btn_rot_r.clicked.connect(lambda: self.rotate(90))
        self.btn_zoom.clicked.connect(self.zoom_to_feature)
        self.btn_open.clicked.connect(self.open_photo)
        self.btn_folder.clicked.connect(self.open_folder)
        self.btn_copy.clicked.connect(self.copy_coordinate)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, activated=lambda: self.step(-1))
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, activated=lambda: self.step(1))

        # --- sorot titik aktif di peta ---
        self.marker = QgsRubberBand(self.canvas, Qgis.GeometryType.Point)
        self.marker.setColor(QColor(255, 230, 0))
        self.marker.setStrokeColor(QColor(200, 0, 0))
        self.marker.setIcon(QgsRubberBand.IconType.ICON_CIRCLE)
        self.marker.setIconSize(18)
        self.marker.setWidth(3)

        geom = QSettings().value(self.SETTINGS_KEY)
        if geom:
            self.restoreGeometry(geom)
        else:
            self.resize(QSize(720, 760))

    # ------------------------------------------------------------------ data
    def show_feature(self, layer, field, fid):
        if layer is not self.layer or field != self.field or fid not in self.order:
            self.layer = layer
            self.field = field
            self.order = self._build_order(layer)
        self.index = self.order.index(fid) if fid in self.order else 0
        self._load_current()
        self.show()
        self.raise_()
        self.activateWindow()

    def _build_order(self, layer):
        names = [f.name().lower() for f in layer.fields()]
        time_field = None
        for cand in ("timestamp", "datetime", "date_time", "waktu", "tanggal", "date"):
            if cand in names:
                time_field = layer.fields()[names.index(cand)].name()
                break
        request = QgsFeatureRequest().setFlags(QgsFeatureRequest.Flag.NoGeometry)
        items = []
        for feat in layer.getFeatures(request):
            val = feat[time_field] if time_field else None
            if hasattr(val, "toString"):
                key = val.toString("yyyy-MM-ddTHH:mm:ss")
            else:
                key = "" if val is None else str(val)
            items.append((key, feat.id()))
        items.sort()
        return [fid for _, fid in items]

    def step(self, delta):
        if not self.order:
            return
        self.index = (self.index + delta) % len(self.order)
        self._load_current()

    def _attr(self, feat, *names):
        fields = feat.fields()
        for n in names:
            idx = fields.lookupField(n)
            if idx >= 0:
                val = feat[idx]
                if val is not None and str(val) not in ("", "NULL"):
                    return val
        return None

    def _load_current(self):
        if self.layer is None or not self.order:
            return
        fid = self.order[self.index]
        feat = self.layer.getFeature(fid)
        self.current_fid = fid
        self.extra_rotation = 0

        path = resolve_path(feat[self.field], self.layer, feat)
        self.current_path = path
        name = os.path.basename(path) if path else "(tanpa path)"
        self.title.setText(name)
        self.counter.setText(f"{self.index + 1} / {len(self.order)}")
        self.lbl_path.setText(path or "-")

        # waktu
        t = self._attr(feat, "timestamp", "datetime", "date_time", "waktu", "tanggal", "date")
        if hasattr(t, "toString"):
            t = t.toString("dd-MM-yyyy HH:mm:ss")
        elif t is not None:
            t = str(t).replace("T", " ")
        self.lbl_time.setText(t or "-")

        # koordinat dari geometri (selalu ditampilkan dalam WGS84)
        geom = feat.geometry()
        self.current_latlon = None
        if geom and not geom.isEmpty():
            g = QgsGeometry(geom)
            wgs = QgsCoordinateReferenceSystem("EPSG:4326")
            if self.layer.crs() != wgs:
                g.transform(QgsCoordinateTransform(self.layer.crs(), wgs, QgsProject.instance()))
            p = g.asPoint()
            self.current_latlon = (p.y(), p.x())
            ns = "LS" if p.y() < 0 else "LU"
            ew = "BB" if p.x() < 0 else "BT"
            self.lbl_coord.setText(
                f"{abs(p.y()):.6f}° {ns}, {abs(p.x()):.6f}° {ew}   ({p.y():.6f}, {p.x():.6f})"
            )
            self._update_marker(geom)
        else:
            self.lbl_coord.setText("-")
            self.marker.reset(Qgis.GeometryType.Point)

        alt = self._attr(feat, "altitude", "elevation", "elevasi", "ketinggian", "alt")
        try:
            self.lbl_alt.setText(f"{float(alt):.1f} m dpl" if alt is not None else "-")
        except (TypeError, ValueError):
            self.lbl_alt.setText(str(alt))

        direction = self._attr(feat, "direction", "arah", "bearing", "azimuth", "heading")
        try:
            self.lbl_dir.setText(
                f"{float(direction):.1f}° ({compass_label(direction)})" if direction is not None else "-"
            )
        except (TypeError, ValueError):
            self.lbl_dir.setText(str(direction))

        self._load_image(path)

    def _load_image(self, path):
        self._base_pixmap = None
        if not path or not os.path.exists(path):
            self.image.set_message(f"Foto tidak ditemukan:\n{path or '-'}")
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)  # ikuti orientasi EXIF
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > MAX_DECODE:
            size.scale(MAX_DECODE, MAX_DECODE, Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(size)
        img = reader.read()
        if img.isNull():
            self.image.set_message(
                f"Foto tidak bisa dibaca ({reader.errorString()}).\n"
                "Klik dua kali untuk membuka di aplikasi lain."
            )
            return
        self._base_pixmap = QPixmap.fromImage(img)
        self._apply_rotation()

    def rotate(self, deg):
        if self._base_pixmap is None:
            return
        self.extra_rotation = (self.extra_rotation + deg) % 360
        self._apply_rotation()

    def _apply_rotation(self):
        pix = self._base_pixmap
        if self.extra_rotation:
            pix = pix.transformed(
                QTransform().rotate(self.extra_rotation),
                Qt.TransformationMode.SmoothTransformation,
            )
        self.image.set_pixmap(pix)

    # --------------------------------------------------------------- peta
    def _update_marker(self, geom):
        g = QgsGeometry(geom)
        dest = self.canvas.mapSettings().destinationCrs()
        if self.layer.crs() != dest:
            g.transform(QgsCoordinateTransform(self.layer.crs(), dest, QgsProject.instance()))
        self.marker.reset(Qgis.GeometryType.Point)
        self.marker.addPoint(g.asPoint())
        if not self.canvas.extent().contains(g.asPoint()):
            self.canvas.setCenter(g.asPoint())
            self.canvas.refresh()

    def zoom_to_feature(self):
        if self.layer is None:
            return
        feat = self.layer.getFeature(self.current_fid)
        g = QgsGeometry(feat.geometry())
        dest = self.canvas.mapSettings().destinationCrs()
        if self.layer.crs() != dest:
            g.transform(QgsCoordinateTransform(self.layer.crs(), dest, QgsProject.instance()))
        self.canvas.setCenter(g.asPoint())
        if self.canvas.scale() > 2500:
            self.canvas.zoomScale(1000)
        self.canvas.refresh()

    # ------------------------------------------------------------- aksi
    def open_photo(self):
        if self.current_path and os.path.exists(self.current_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.current_path))

    def open_folder(self):
        if not self.current_path:
            return
        if os.name == "nt" and os.path.exists(self.current_path):
            import subprocess
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.current_path)])
        else:
            folder = os.path.dirname(self.current_path)
            if os.path.isdir(folder):
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def copy_coordinate(self):
        if self.current_latlon:
            lat, lon = self.current_latlon
            QGuiApplication.clipboard().setText(f"{lat:.6f}, {lon:.6f}")
            self.iface.messageBar().pushInfo("Rimba Foto", "Koordinat disalin (lat, lon).")

    # ------------------------------------------------------------- tutup
    def clear_marker(self):
        self.marker.reset(Qgis.GeometryType.Point)

    def closeEvent(self, event):
        QSettings().setValue(self.SETTINGS_KEY, self.saveGeometry())
        self.clear_marker()
        super().closeEvent(event)

    def cleanup(self):
        self.clear_marker()
        self.canvas.scene().removeItem(self.marker)
