import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QByteArray, QPoint, QPointF, QMimeData, Qt
from PyQt6.QtGui import QDropEvent, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from trombi_app.logic import Student
from trombi_app.models import StudentTableModel
from trombi_app.widgets import (
    PHOTO_MIME_TYPE,
    CropPreview,
    StudentTableView,
)


def test_crop_preview_converts_widget_drag_to_image_coordinates():
    app = QApplication.instance() or QApplication([])
    preview = CropPreview()
    preview.resize(400, 300)
    pixmap = QPixmap(200, 100)
    pixmap.fill(Qt.GlobalColor.white)
    selected_boxes = []
    preview.crop_selected.connect(selected_boxes.append)

    preview.begin_crop(pixmap)
    preview.show()
    app.processEvents()
    QTest.mousePress(
        preview, Qt.MouseButton.LeftButton, pos=QPoint(100, 90)
    )
    QTest.mouseMove(preview, QPoint(300, 210))
    QTest.mouseRelease(
        preview, Qt.MouseButton.LeftButton, pos=QPoint(300, 210)
    )

    assert selected_boxes == [(50, 20, 150, 80)]
    preview.close()


def test_student_table_handles_photo_drop():
    app = QApplication.instance() or QApplication([])
    table = StudentTableView()
    table.setModel(StudentTableModel([Student("Alice", "BERNARD")]))
    table.resize(300, 120)
    table.show()
    app.processEvents()

    mime_data = QMimeData()
    mime_data.setData(PHOTO_MIME_TYPE, QByteArray(b"C:/photos/alice.jpg"))
    dropped_photos = []
    table.photo_dropped.connect(
        lambda row, path: dropped_photos.append((row, path))
    )
    drop_position = table.visualRect(table.model().index(0, 0)).center()
    event = QDropEvent(
        QPointF(drop_position),
        Qt.DropAction.CopyAction,
        mime_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )

    table.dropEvent(event)

    assert dropped_photos == [(0, "C:/photos/alice.jpg")]
    assert event.isAccepted()
    table.close()
