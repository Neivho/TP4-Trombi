from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PIL import Image

from trombi_app.logic import (
    ProjectPhoto,
    Student,
    TrombiProject,
    calculate_crop_box,
    calculate_face_crop_box,
    detect_name_columns,
    name_sort_key,
)
from trombi_app.image_processing import (
    detect_faces,
    find_cascade_file,
    jpeg_bytes_under_limit,
    largest_face,
    load_oriented_image,
)
from trombi_app.models import StudentTableModel


@pytest.mark.parametrize(
    ("columns", "expected"),
    [
        (["Nom", "Prénom"], (1, 0)),
        (["FIRST NAME", "Last Name"], (0, 1)),
        (["nom", "nom", "prénom"], (2, 0)),
        (["Classe", "Groupe"], None),
        (["Nom"], None),
    ],
)
def test_detect_name_columns(columns: list[str], expected: tuple[int, int] | None):
    assert detect_name_columns(columns) == expected


def test_name_sort_key_ignores_accents_and_case():
    assert sorted(["Émilie", "Eric", "alice"], key=name_sort_key) == [
        "alice",
        "Émilie",
        "Eric",
    ]


def test_calculate_crop_box_crops_wide_photo_from_center():
    assert calculate_crop_box((400, 200), 3 / 4) == (125, 0, 275, 200)


def test_calculate_crop_box_crops_tall_photo_from_center():
    assert calculate_crop_box((200, 400), 1.0) == (0, 100, 200, 300)


def test_face_crop_box_keeps_face_and_stays_inside_image():
    crop = calculate_face_crop_box((400, 300), (160, 80, 80, 100), 3 / 4)
    left, top, right, bottom = crop

    assert 0 <= left < right <= 400
    assert 0 <= top < bottom <= 300
    assert left <= 160 and right >= 240
    assert top <= 80 and bottom >= 180
    assert (right - left) / (bottom - top) == pytest.approx(3 / 4, abs=0.01)


def test_largest_face_selects_the_biggest_detection():
    faces = [(10, 10, 30, 30), (50, 50, 80, 80)]

    assert largest_face(faces) == (50, 50, 80, 80)
    assert largest_face([]) is None


def test_load_oriented_image_applies_exif_rotation(tmp_path: Path):
    photo_path = tmp_path / "photo.jpg"
    image = Image.new("RGB", (20, 40), "white")
    exif = Image.Exif()
    exif[274] = 6
    image.save(photo_path, exif=exif)

    assert load_oriented_image(photo_path).size == (40, 20)


def test_jpeg_export_stays_under_400_kilobytes():
    image = Image.effect_noise((1200, 900), 100).convert("RGB")

    jpeg_data = jpeg_bytes_under_limit(image)

    assert len(jpeg_data) <= 400 * 1024
    assert jpeg_data.startswith(b"\xff\xd8")


def test_face_detector_loads_project_cascade():
    image = Image.new("RGB", (100, 100), "white")

    assert detect_faces(image, find_cascade_file()) == []


@pytest.mark.parametrize(
    ("image_size", "aspect_ratio"),
    [
        ((0, 100), 1.0),
        ((100, 0), 1.0),
        ((100, 100), 0.0),
        ((100, 100), float("inf")),
    ],
)
def test_calculate_crop_box_rejects_invalid_values(
    image_size: tuple[int, int], aspect_ratio: float
):
    with pytest.raises(ValueError):
        calculate_crop_box(image_size, aspect_ratio)


def test_project_applies_format_and_restores_one_photo():
    project = TrombiProject(
        name="Classe",
        photos=[
            ProjectPhoto(Path("a.jpg"), manual_crop_box=(1, 2, 3, 4)),
            ProjectPhoto(Path("b.jpg")),
        ],
    )

    project.apply_photo_format(1.0)
    project.restore_photo(0)

    assert [photo.aspect_ratio for photo in project.photos] == [None, 1.0]
    assert project.photos[0].manual_crop_box is None


def test_student_table_model_shows_names_and_photo_status():
    model = StudentTableModel(
        [
            Student("Alice", "BERNARD"),
            Student("Emma", "DURAND", Path("emma.jpg")),
        ]
    )

    assert model.rowCount() == 2
    assert model.columnCount() == 2
    assert model.headerData(0, Qt.Orientation.Horizontal) == "Élève"
    assert model.data(model.index(0, 0)) == "Alice BERNARD"
    assert model.data(model.index(0, 1)) == "Non associée"
    assert model.data(model.index(1, 1)) == "emma.jpg"


def test_student_table_model_removes_student_from_shared_list():
    students = [Student("Alice", "BERNARD"), Student("Emma", "DURAND")]
    model = StudentTableModel(students)

    removed = model.remove_student(0)

    assert removed.display_name == "Alice BERNARD"
    assert students == [Student("Emma", "DURAND")]
    assert model.rowCount() == 1
