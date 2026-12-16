from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Sequence
import tomllib
import unicodedata


PHOTO_FORMATS: dict[str, float | None] = {
    "Originale": None,
    "Carré": 1.0,
    "3:4": 3 / 4,
    "Identité 35 x 45 mm": 35 / 45,
}


@dataclass
class Student:
    first_name: str
    last_name: str
    photo_path: Path | None = None

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


@dataclass
class ProjectPhoto:
    original_path: Path
    aspect_ratio: float | None = None
    face_box: tuple[int, int, int, int] | None = None
    face_count: int = 0
    manual_crop_box: tuple[int, int, int, int] | None = None


@dataclass
class TrombiProject:
    name: str
    students: list[Student] = field(default_factory=list)
    photos: list[ProjectPhoto] = field(default_factory=list)

    def apply_photo_format(self, aspect_ratio: float | None) -> None:
        if aspect_ratio is not None and (
            not math.isfinite(aspect_ratio) or aspect_ratio <= 0
        ):
            raise ValueError("Le ratio doit être un nombre positif.")

        for photo in self.photos:
            photo.aspect_ratio = aspect_ratio

    def restore_photo(self, index: int) -> None:
        self.photos[index].aspect_ratio = None
        self.photos[index].manual_crop_box = None


def calculate_crop_box(
    image_size: tuple[int, int], aspect_ratio: float
) -> tuple[int, int, int, int]:
    width, height = image_size
    if (
        width <= 0
        or height <= 0
        or not math.isfinite(aspect_ratio)
        or aspect_ratio <= 0
    ):
        raise ValueError("Les dimensions et le ratio doivent être positifs.")

    if width / height > aspect_ratio:
        crop_width = max(1, min(width, round(height * aspect_ratio)))
        left = (width - crop_width) // 2
        return left, 0, left + crop_width, height

    crop_height = max(1, min(height, round(width / aspect_ratio)))
    top = (height - crop_height) // 2
    return 0, top, width, top + crop_height


def calculate_face_crop_box(
    image_size: tuple[int, int],
    face_box: tuple[int, int, int, int],
    aspect_ratio: float,
) -> tuple[int, int, int, int]:
    width, height = image_size
    face_x, face_y, face_width, face_height = face_box
    if (
        width <= 0
        or height <= 0
        or face_width <= 0
        or face_height <= 0
        or face_x < 0
        or face_y < 0
        or face_x + face_width > width
        or face_y + face_height > height
        or not math.isfinite(aspect_ratio)
        or aspect_ratio <= 0
    ):
        raise ValueError("Les dimensions, le visage et le ratio doivent être valides.")

    padding = 0.3
    crop_width = max(
        face_width * (1 + padding * 2),
        face_height * (1 + padding * 2) * aspect_ratio,
    )
    crop_height = crop_width / aspect_ratio

    scale = min(1.0, width / crop_width, height / crop_height)
    crop_width = max(1, round(crop_width * scale))
    crop_height = max(1, round(crop_height * scale))

    center_x = face_x + face_width / 2
    center_y = face_y + face_height / 2
    left = round(center_x - crop_width / 2)
    top = round(center_y - crop_height / 2)
    left = max(0, min(left, width - crop_width))
    top = max(0, min(top, height - crop_height))
    return left, top, left + crop_width, top + crop_height


def detect_name_columns(columns: Sequence[str]) -> tuple[int, int] | None:
    normalized = [
        unicodedata.normalize("NFKD", column)
        .encode("ascii", "ignore")
        .decode("ascii")
        .strip()
        .casefold()
        .replace("_", " ")
        for column in columns
    ]
    first_names = {"prenom", "first name", "firstname"}
    last_names = {"nom", "last name", "lastname"}

    first_index = next(
        (index for index, name in enumerate(normalized) if name in first_names),
        None,
    )
    last_index = next(
        (index for index, name in enumerate(normalized) if name in last_names),
        None,
    )
    if first_index is None or last_index is None:
        return None
    return first_index, last_index


def name_sort_key(name: str) -> str:
    return (
        unicodedata.normalize("NFKD", name)
        .encode("ascii", "ignore")
        .decode("ascii")
        .casefold()
    )


def read_project_version(pyproject_path: Path) -> str:
    with pyproject_path.open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])
