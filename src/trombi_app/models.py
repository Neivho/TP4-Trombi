from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt

from .logic import Student


class StudentTableModel(QAbstractTableModel):
    headers = ("Élève", "Photo")

    def __init__(self, students: list[Student]) -> None:
        super().__init__()
        self.students = students

    def remove_student(self, row: int) -> Student:
        self.beginRemoveRows(QModelIndex(), row, row)
        student = self.students.pop(row)
        self.endRemoveRows()
        return student

    def refresh(self) -> None:
        self.beginResetModel()
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.students)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.headers)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None

        student = self.students[index.row()]
        if index.column() == 0:
            return student.display_name
        if index.column() == 1:
            return student.photo_path.name if student.photo_path else "Non associée"
        return None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return self.headers[section]
        return str(section + 1)
