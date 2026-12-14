"""Fungsi bantu: mendeteksi field foto dan memilih layer yang relevan."""
import os

from qgis.core import Qgis, QgsVectorLayer, QgsWkbTypes, QgsProject

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp", ".gif")

# Urutan prioritas nama field yang umum dipakai untuk path foto
PREFERRED_FIELDS = (
    "photo", "foto", "path", "filepath", "file_path", "fullpath",
    "image", "gambar", "img", "picture", "pic", "url",
)


def looks_like_image(value):
    if value is None:
        return False
    text = str(value).strip().lower()
    return text.endswith(IMAGE_EXT)


def detect_photo_field(layer):
    """Kembalikan nama field yang berisi path foto, atau None."""
    if not isinstance(layer, QgsVectorLayer):
        return None
    names = [f.name() for f in layer.fields()]
    lower = {n.lower(): n for n in names}

    # 1) Nama field yang dikenal + isinya memang path gambar
    for key in PREFERRED_FIELDS:
        if key in lower and _field_has_images(layer, lower[key]):
            return lower[key]

    # 2) Field teks apa pun yang isinya path gambar
    for field in layer.fields():
        if field.type() in (10,) or field.typeName().lower() in ("string", "text", "varchar"):
            if _field_has_images(layer, field.name()):
                return field.name()
    return None


def _field_has_images(layer, field_name, sample=20):
    idx = layer.fields().indexOf(field_name)
    if idx < 0:
        return False
    count = 0
    for feat in layer.getFeatures():
        if looks_like_image(feat[idx]):
            return True
        count += 1
        if count >= sample:
            break
    return False


def resolve_path(raw_value, layer, feature=None):
    """Ubah nilai field menjadi path absolut (mendukung path relatif terhadap project/layer)."""
    if raw_value is None:
        return None
    path = str(raw_value).strip()
    if not path:
        return None
    if path.lower().startswith("file:///"):
        path = path[8:]
    path = os.path.normpath(path)
    if os.path.isabs(path):
        return path

    candidates = []
    if feature is not None:
        idx = feature.fields().indexOf("directory")
        if idx >= 0 and feature[idx]:
            candidates.append(os.path.join(str(feature[idx]), path))
    project_dir = QgsProject.instance().homePath()
    if project_dir:
        candidates.append(os.path.join(project_dir, path))
    source = layer.source().split("|")[0]
    if os.path.exists(source):
        candidates.append(os.path.join(os.path.dirname(source), path))
    for c in candidates:
        if os.path.exists(c):
            return os.path.normpath(c)
    return path


def candidate_layers(canvas, active_layer=None):
    """Layer titik yang terlihat dan punya field foto. Layer aktif didahulukan."""
    result = []
    seen = set()
    ordered = []
    if active_layer is not None:
        ordered.append(active_layer)
    ordered.extend(canvas.layers())
    for layer in ordered:
        if layer is None or layer.id() in seen:
            continue
        seen.add(layer.id())
        if layer.type() != Qgis.LayerType.Vector:
            continue
        if QgsWkbTypes.geometryType(layer.wkbType()) != Qgis.GeometryType.Point:
            continue
        if layer not in canvas.layers():
            continue
        field = detect_photo_field(layer)
        if field:
            result.append((layer, field))
    return result
