"""Rimba Foto: klik/arahkan kursor ke titik geotag untuk melihat fotonya."""
import os

from qgis.PyQt.QtCore import QEvent, QObject
from qgis.PyQt.QtGui import QIcon
try:  # Qt6 memindahkan QAction ke QtGui
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.core import (
    Qgis,
    QgsMarkerSymbol,
    QgsProperty,
    QgsRasterMarkerSymbolLayer,
    QgsSingleSymbolRenderer,
    QgsSymbolLayer,
)

from .map_tool import PhotoClickTool
from .photo_dialog import PhotoDialog
from .photo_utils import candidate_layers, detect_photo_field

PLUGIN_NAME = "Rimba Foto"
THUMB_MM = 14
NAME_PROPERTY = getattr(QgsSymbolLayer, "Property", QgsSymbolLayer)
NAME_PROPERTY = getattr(NAME_PROPERTY, "Name", None) or QgsSymbolLayer.PropertyName


class _LeaveFilter(QObject):
    """Sembunyikan pratinjau saat kursor keluar dari kanvas."""

    def __init__(self, tool):
        super().__init__()
        self.tool = tool

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Leave:
            self.tool.preview.hide_preview()
        return False


class RimbaFotoPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.plugin_dir = os.path.dirname(__file__)
        self.actions = []
        self.tool = None
        self.dialog = None
        self.saved_renderers = {}  # layer id -> renderer asli

    # -------------------------------------------------------------- GUI
    def initGui(self):
        icon = QIcon(os.path.join(self.plugin_dir, "icon.png"))
        thumb_icon = QIcon(os.path.join(self.plugin_dir, "icon_thumb.png"))

        self.action_tool = QAction(icon, "Rimba Foto: lihat foto geotag", self.iface.mainWindow())
        self.action_tool.setCheckable(True)
        self.action_tool.setToolTip(
            "Arahkan kursor ke titik untuk pratinjau foto, klik untuk membuka jendela foto"
        )
        self.action_tool.triggered.connect(self.toggle_tool)

        self.action_thumb = QAction(thumb_icon, "Rimba Foto: tampilkan thumbnail di peta",
                                    self.iface.mainWindow())
        self.action_thumb.setCheckable(True)
        self.action_thumb.setToolTip("Tampilkan foto langsung sebagai simbol titik (klik lagi untuk kembali)")
        self.action_thumb.triggered.connect(self.toggle_thumbnails)

        for a in (self.action_tool, self.action_thumb):
            self.iface.addToolBarIcon(a)
            self.iface.addPluginToMenu(PLUGIN_NAME, a)
            self.actions.append(a)

        self.tool = PhotoClickTool(self.iface)
        self.tool.setAction(self.action_tool)
        self.tool.featureClicked.connect(self.on_feature_clicked)
        self.tool.nothingFound.connect(self.on_nothing_found)
        self.leave_filter = _LeaveFilter(self.tool)
        self.canvas.viewport().installEventFilter(self.leave_filter)
        self.canvas.layersChanged.connect(self.tool.refresh_layers)
        self.iface.currentLayerChanged.connect(lambda _l: self.tool.refresh_layers())

    def unload(self):
        self.restore_all_renderers()
        if self.canvas.mapTool() == self.tool:
            self.canvas.unsetMapTool(self.tool)
        try:
            self.canvas.viewport().removeEventFilter(self.leave_filter)
            self.canvas.layersChanged.disconnect(self.tool.refresh_layers)
        except Exception:
            pass
        if self.tool is not None:
            self.tool.preview.hide_preview()
            self.tool.preview.deleteLater()
        if self.dialog is not None:
            self.dialog.cleanup()
            self.dialog.close()
            self.dialog.deleteLater()
        for a in self.actions:
            self.iface.removePluginMenu(PLUGIN_NAME, a)
            self.iface.removeToolBarIcon(a)
        self.actions = []

    # -------------------------------------------------------------- tool
    def toggle_tool(self, checked):
        if checked:
            if not candidate_layers(self.canvas, self.iface.activeLayer()):
                self.iface.messageBar().pushWarning(
                    PLUGIN_NAME,
                    "Tidak ada layer titik terlihat yang punya field path foto "
                    "(mis. hasil Processing ▸ Import Geotagged Photos).",
                )
            self.canvas.setMapTool(self.tool)
        else:
            self.canvas.unsetMapTool(self.tool)

    def on_feature_clicked(self, layer, field, fid):
        if self.dialog is None:
            self.dialog = PhotoDialog(self.iface)
        self.dialog.show_feature(layer, field, fid)

    def on_nothing_found(self):
        self.iface.statusBarIface().showMessage("Rimba Foto: tidak ada titik foto di sekitar klik", 2500)

    # -------------------------------------------------------- thumbnail
    def _target_layers(self):
        layer = self.iface.activeLayer()
        if layer is not None and detect_photo_field(layer):
            return [(layer, detect_photo_field(layer))]
        return candidate_layers(self.canvas)

    def toggle_thumbnails(self, checked):
        if not checked:
            self.restore_all_renderers()
            return
        targets = self._target_layers()
        if not targets:
            self.action_thumb.setChecked(False)
            self.iface.messageBar().pushWarning(PLUGIN_NAME, "Tidak ada layer foto yang bisa diberi thumbnail.")
            return
        for layer, field in targets:
            if layer.id() not in self.saved_renderers and layer.renderer() is not None:
                self.saved_renderers[layer.id()] = (layer, layer.renderer().clone())
            layer.setRenderer(self._thumbnail_renderer(field))
            layer.triggerRepaint()
        self.iface.layerTreeView().refreshLayerSymbology(targets[0][0].id())

    def _thumbnail_renderer(self, field):
        raster = QgsRasterMarkerSymbolLayer()
        raster.setSize(THUMB_MM)
        raster.setSizeUnit(Qgis.RenderUnit.Millimeters)
        raster.setDataDefinedProperty(
            NAME_PROPERTY, QgsProperty.fromField(field)
        )
        symbol = QgsMarkerSymbol()
        symbol.changeSymbolLayer(0, raster)
        return QgsSingleSymbolRenderer(symbol)

    def restore_all_renderers(self):
        for layer_id, (layer, renderer) in list(self.saved_renderers.items()):
            try:
                layer.setRenderer(renderer)
                layer.triggerRepaint()
                self.iface.layerTreeView().refreshLayerSymbology(layer_id)
            except RuntimeError:
                pass  # layer sudah dihapus
        self.saved_renderers.clear()
        if hasattr(self, "action_thumb"):
            self.action_thumb.setChecked(False)
