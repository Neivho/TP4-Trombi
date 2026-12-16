from io import BytesIO
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageOps
from PyQt6.QtCore import QThread, pyqtSignal

from .logic import ProjectPhoto, calculate_crop_box, calculate_face_crop_box


CASCADE_FILENAME = "haarcascade_frontalface_default.xml"
MAX_JPEG_BYTES = 400 * 1024


def find_cascade_file() -> Path:
    candidates = [
        Path(__file__).resolve().parents[2] / "assets" / CASCADE_FILENAME,
        Path(sys.argv[0]).resolve().parent / CASCADE_FILENAME,
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError(f"Fichier de détection introuvable : {CASCADE_FILENAME}")


def load_oriented_image(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def detect_faces(
    image: Image.Image, cascade_path: Path
) -> list[tuple[int, int, int, int]]:
    classifier = cv2.CascadeClassifier(str(cascade_path))
    if classifier.empty():
        raise FileNotFoundError(f"Impossible de charger le classifieur : {cascade_path}")

    pixels = np.asarray(image.convert("RGB"))
    grayscale = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY)
    faces = classifier.detectMultiScale(
        grayscale,
        scaleFactor=1.1,
        minNeighbors=5,
    )
    return [tuple(int(value) for value in face) for face in faces]


def largest_face(
    faces: list[tuple[int, int, int, int]],
) -> tuple[int, int, int, int] | None:
    if not faces:
        return None
    return max(faces, key=lambda face: face[2] * face[3])


def prepare_photo(
    path: Path,
    aspect_ratio: float | None,
    face_box: tuple[int, int, int, int] | None,
    manual_crop_box: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    image = load_oriented_image(path)
    if manual_crop_box is not None:
        return image.crop(manual_crop_box)
    if aspect_ratio is None:
        return image

    if face_box is None:
        crop_box = calculate_crop_box(image.size, aspect_ratio)
    else:
        crop_box = calculate_face_crop_box(image.size, face_box, aspect_ratio)
    return image.crop(crop_box)


class PhotoImportWorker(QThread):
    progress_changed = pyqtSignal(int, int)
    completed = pyqtSignal(object, object)

    def __init__(self, photo_paths: list[Path], cascade_path: Path, parent=None):
        super().__init__(parent)
        self.photo_paths = photo_paths
        self.cascade_path = cascade_path

    def run(self) -> None:
        photos: list[ProjectPhoto] = []
        errors: list[tuple[Path, str]] = []

        for index, path in enumerate(self.photo_paths):
            if self.isInterruptionRequested():
                break
            try:
                image = load_oriented_image(path)
                faces = detect_faces(image, self.cascade_path)
                photos.append(
                    ProjectPhoto(
                        original_path=path,
                        face_box=largest_face(faces),
                        face_count=len(faces),
                    )
                )
            except (OSError, cv2.error) as error:
                errors.append((path, str(error)))
            self.progress_changed.emit(index + 1, len(self.photo_paths))

        self.completed.emit(photos, errors)


def jpeg_bytes_under_limit(
    image: Image.Image, max_bytes: int = MAX_JPEG_BYTES
) -> bytes:
    if max_bytes <= 0:
        raise ValueError("La taille maximale doit être positive.")

    current_image = image.convert("RGB")
    quality = 90
    while True:
        output = BytesIO()
        current_image.save(output, format="JPEG", quality=quality, optimize=True)
        image_bytes = output.getvalue()
        if len(image_bytes) <= max_bytes:
            return image_bytes

        if quality > 40:
            quality -= 10
            continue

        new_size = (
            max(1, int(current_image.width * 0.85)),
            max(1, int(current_image.height * 0.85)),
        )
        if new_size == current_image.size:
            raise ValueError("Impossible de réduire l'image sous la taille maximale.")
        current_image = current_image.resize(new_size, Image.Resampling.LANCZOS)
        quality = 80
