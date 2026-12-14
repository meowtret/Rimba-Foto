"""Map tool: arahkan kursor ke titik -> pratinjau foto; klik -> jendela foto."""
import os

from qgis.PyQt.QtCore import QTimer, Qt, pyqtSignal
from qgis.PyQt.QtGui import QCursor
from qgis.core import (
    QgsCoordinateTransform,
    QgsCsException,
    QgsFeatureRequest,
    QgsGeometry,
    QgsProject,
    QgsRectangle,
)
from qgis.gui import QgsMapTool

from .hover_preview import HoverPreview
from .photo_utils import candidate_layers, resolve_path


class PhotoClickTool(QgsMapTool):
    # layer, field foto, feature id
    featureClicked = pyqtSignal(object, str, int)
    nothingFound = pyqtSignal()

    def __init__(self, iface):
        super().__init__(iface.mapCanvas())
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.hover_enabled = True
        self.preview = HoverPreview(self.canvas)
        self._hover_pos = None
        self._hover_timer = QTimer()
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(60)
        self._hover_timer.timeout.connect(self._do_hover)
        self._layers_cache = None

    # ------------------------------------------------------------ pencarian
    def _layers(self):
        if self._layers_cache is None:
            self._layers_cache = candidate_layers(self.canvas, self.iface.activeLayer())
        return self._layers_cache

    def refresh_layers(self):
        self._layers_cache = None

    def find_nearest(self, pos, with_attributes=False):
        map_point = self.toMapCoordinates(pos)
        tolerance = QgsMapTool.searchRadiusMU(self.canvas)
        search_rect = QgsRectangle(
            map_point.x() - tolerance, map_point.y() - tolerance,
            map_point.x() + tolerance, map_point.y() + tolerance,
        )
        click_geom = QgsGeometry.fromPointXY(map_point)
        dest_crs = self.canvas.mapSettings().destinationCrs()

        best = None  # (jarak, layer, field, feature)
        for layer, field in self._layers():
            to_layer = QgsCoordinateTransform(dest_crs, layer.crs(), QgsProject.instance())
            to_map = QgsCoordinateTransform(layer.crs(), dest_crs, QgsProject.instance())
            try:
                layer_rect = to_layer.transformBoundingBox(search_rect)
            except QgsCsException:
                layer_rect = None
            if layer_rect is None:
                continue
            request = QgsFeatureRequest().setFilterRect(layer_rect)
            if not with_attributes:
                request.setNoAttributes()
            for feat in layer.getFeatures(request):
                geom = QgsGeometry(feat.geometry())
                if geom.isEmpty():
                    continue
                geom.transform(to_map)
                dist = geom.distance(click_geom)
                if best is None or dist < best[0]:
                    best = (dist, layer, field, feat)
            if best is not None and layer == self.iface.activeLayer():
                break
        return best

    # ------------------------------------------------------------ event
    def canvasMoveEvent(self, event):
        if not self.hover_enabled:
            return
        self._hover_pos = event.pos()
        self._hover_timer.start()

    def _do_hover(self):
        if self._hover_pos is None:
            return
        best = self.find_nearest(self._hover_pos, with_attributes=True)
        if best is None:
            self.preview.hide_preview()
            return
        _, layer, field, feat = best
        path = resolve_path(feat[field], layer, feat)
        caption = os.path.basename(path) if path else ""
        idx = feat.fields().lookupField("timestamp")
        if idx >= 0 and feat[idx]:
            ts = feat[idx]
            ts = ts.toString("dd-MM-yyyy HH:mm") if hasattr(ts, "toString") else str(ts).replace("T", " ")[:16]
            caption = f"{caption}  •  {ts}"
        self.preview.show_for(path, caption, self.canvas.mapToGlobal(self._hover_pos))

    def canvasReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.preview.hide_preview()
        best = self.find_nearest(event.pos())
        if best is None:
            self.nothingFound.emit()
        else:
            self.featureClicked.emit(best[1], best[2], best[3].id())

    def activate(self):
        self.refresh_layers()
        super().activate()

    def deactivate(self):
        self._hover_timer.stop()
        self.preview.hide_preview()
        super().deactivate()

    def leaveEvent(self, event):  # dipanggil manual dari plugin (lihat plugin.py)
        self.preview.hide_preview()
