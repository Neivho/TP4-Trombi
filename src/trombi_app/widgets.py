from PyQt6.QtCore import QByteArray, QMimeData, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QDrag,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QMouseEvent,
    QPaintEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QLabel, QListWidget, QTableView


PHOTO_MIME_TYPE = "application/x-trombi-photo-path"


class PhotoListWidget(QListWidget):
    def startDrag(self, _supported_actions) -> None:
        item = self.currentItem()
        if item is None:
            return
        photo_path = item.data(Qt.ItemDataRole.UserRole)
        if not photo_path:
            return

        mime_data = QMimeData()
        mime_data.setData(PHOTO_MIME_TYPE, QByteArray(str(photo_path).encode("utf-8")))
        drag = QDrag(self)
        drag.setMimeData(mime_data)
        drag.exec(Qt.DropAction.CopyAction)


class StudentTableView(QTableView):
    photo_dropped = pyqtSignal(int, str)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat(PHOTO_MIME_TYPE):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if event.mimeData().hasFormat(PHOTO_MIME_TYPE):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        index = self.indexAt(event.position().toPoint())
        mime_data = event.mimeData()
        if not index.isValid() or not mime_data.hasFormat(PHOTO_MIME_TYPE):
            event.ignore()
            return

        try:
            photo_path = bytes(mime_data.data(PHOTO_MIME_TYPE)).decode("utf-8")
        except UnicodeDecodeError:
            event.ignore()
            return

        self.photo_dropped.emit(index.row(), photo_path)
        event.acceptProposedAction()


class CropPreview(QLabel):
    crop_selected = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self._pixmap = QPixmap()
        self._message = "Importe un dossier pour afficher ses photos."
        self._crop_mode = False
        self._start_point: QPointF | None = None
        self._selection: QRectF | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(300, 250)
        self.setStyleSheet("border: 1px solid gray;")

    def show_image(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._message = ""
        self._crop_mode = False
        self._start_point = None
        self._selection = None
        self.update()

    def show_message(self, message: str) -> None:
        self._pixmap = QPixmap()
        self._message = message
        self._crop_mode = False
        self._start_point = None
        self._selection = None
        self.update()

    def begin_crop(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._message = ""
        self._crop_mode = True
        self._start_point = None
        self._selection = None
        self.update()

    def _image_rect(self) -> QRectF:
        if self._pixmap.isNull():
            return QRectF()
        scale = min(
            self.width() / self._pixmap.width(),
            self.height() / self._pixmap.height(),
        )
        width = self._pixmap.width() * scale
        height = self._pixmap.height() * scale
        return QRectF(
            (self.width() - width) / 2,
            (self.height() - height) / 2,
            width,
            height,
        )

    def _clamp_to_image(self, point: QPointF) -> QPointF:
        image_rect = self._image_rect()
        return QPointF(
            min(max(point.x(), image_rect.left()), image_rect.right()),
            min(max(point.y(), image_rect.top()), image_rect.bottom()),
        )

    def _to_image_point(self, point: QPointF) -> tuple[int, int]:
        image_rect = self._image_rect()
        x = round((point.x() - image_rect.left()) * self._pixmap.width() / image_rect.width())
        y = round((point.y() - image_rect.top()) * self._pixmap.height() / image_rect.height())
        return (
            min(max(x, 0), self._pixmap.width()),
            min(max(y, 0), self._pixmap.height()),
        )

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.palette().window())
        if self._pixmap.isNull():
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, self._message
            )
        else:
            image_rect = self._image_rect()
            painter.drawPixmap(
                image_rect, self._pixmap, QRectF(self._pixmap.rect())
            )
            if self._crop_mode and self._selection is not None:
                painter.setPen(QPen(Qt.GlobalColor.red, 2))
                painter.drawRect(self._selection)
            if self._crop_mode:
                painter.setPen(Qt.GlobalColor.white)
                painter.drawText(
                    self.rect().adjusted(8, 8, -8, -8),
                    Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter,
                    "Glisse la souris pour choisir le cadrage.",
                )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            self._crop_mode
            and event.button() == Qt.MouseButton.LeftButton
            and self._image_rect().contains(event.position())
        ):
            self._start_point = event.position()
            self._selection = QRectF(self._start_point, self._start_point)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._crop_mode and self._start_point is not None:
            end_point = self._clamp_to_image(event.position())
            self._selection = QRectF(self._start_point, end_point).normalized()
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            self._crop_mode
            and self._start_point is not None
            and event.button() == Qt.MouseButton.LeftButton
        ):
            end_point = self._clamp_to_image(event.position())
            start_x, start_y = self._to_image_point(self._start_point)
            end_x, end_y = self._to_image_point(end_point)
            left, right = sorted((start_x, end_x))
            top, bottom = sorted((start_y, end_y))
            self._crop_mode = False
            self._start_point = None
            self._selection = None
            self.update()
            if right > left and bottom > top:
                self.crop_selected.emit((left, top, right, bottom))
            event.accept()
            return
        super().mouseReleaseEvent(event)
