from io import BytesIO
import sys
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from docx import Document
from PyQt6.QtGui import QCloseEvent, QPageSize, QPainter, QPdfWriter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from PIL import Image

from .image_processing import (
    PhotoImportWorker,
    find_cascade_file,
    jpeg_bytes_under_limit,
    load_oriented_image,
    prepare_photo,
)
from .logic import (
    PHOTO_FORMATS,
    ProjectPhoto,
    Student,
    TrombiProject,
    name_sort_key,
    read_project_version,
)
from .models import StudentTableModel
from .widgets import CropPreview, PhotoListWidget, StudentTableView


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Trombinoscope")
        self.resize(800, 500)
        self.project = TrombiProject(
            name="Trombinoscope",
            students=[
                Student("Alice", "BERNARD"),
                Student("Emma", "DURAND"),
                Student("Lucas", "MARTIN"),
                Student("Noah", "PETIT"),
            ],
        )
        self.project.students.sort(
            key=lambda student: name_sort_key(student.display_name)
        )
        self.update_student_names()
        self.app_version = self.find_app_version()

        photos_tab = QWidget()
        self.photo_list = PhotoListWidget()
        self.photo_list.setDragEnabled(True)
        self.photo_list.setDragDropMode(
            QAbstractItemView.DragDropMode.DragOnly
        )
        self.photo_list.currentItemChanged.connect(self.show_preview)

        self.preview = CropPreview()
        self.preview.crop_selected.connect(self.apply_manual_crop)
        self._cropping_photo: ProjectPhoto | None = None
        self._import_worker: PhotoImportWorker | None = None
        self._import_progress: QProgressDialog | None = None

        self.import_button = QPushButton("Importer un dossier")
        self.import_button.clicked.connect(self.import_photos)

        self.crop_button = QPushButton("Recadrer à la souris")
        self.crop_button.clicked.connect(self.start_manual_crop)

        self.toggle_button = QPushButton("Afficher en grille")
        self.toggle_button.clicked.connect(self.toggle_view)

        self.format_combo = QComboBox()
        for format_name, aspect_ratio in PHOTO_FORMATS.items():
            self.format_combo.addItem(format_name, aspect_ratio)

        self.apply_format_button = QPushButton("Appliquer à toutes les photos")
        self.apply_format_button.clicked.connect(self.apply_photo_format)

        self.restore_button = QPushButton("Revenir à l'originale")
        self.restore_button.clicked.connect(self.restore_current_photo)

        self.optimize_button = QPushButton("Exporter les photos (max. 400 Ko)")
        self.optimize_button.clicked.connect(self.export_optimized_photos)

        self.remove_photo_button = QPushButton("Supprimer la photo du projet")
        self.remove_photo_button.clicked.connect(self.remove_current_photo)

        left_layout = QVBoxLayout()
        left_layout.addWidget(QLabel("Photos importées"))
        left_layout.addWidget(self.import_button)
        left_layout.addWidget(self.crop_button)
        left_layout.addWidget(self.toggle_button)
        left_layout.addWidget(QLabel("Format des photos :"))
        left_layout.addWidget(self.format_combo)
        left_layout.addWidget(self.apply_format_button)
        left_layout.addWidget(self.restore_button)
        left_layout.addWidget(self.optimize_button)
        left_layout.addWidget(self.remove_photo_button)
        left_layout.addWidget(self.photo_list)

        photos_layout = QHBoxLayout(photos_tab)
        photos_layout.addLayout(left_layout, 1)
        photos_layout.addWidget(self.preview, 2)

        organisation_tab = QWidget()
        organisation_layout = QVBoxLayout(organisation_tab)
        self.student_table = StudentTableView()
        self.student_model = StudentTableModel(self.project.students)
        self.student_table.setModel(self.student_model)
        self.student_table.setAcceptDrops(True)
        self.student_table.setDragDropMode(
            QAbstractItemView.DragDropMode.DropOnly
        )
        self.student_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.student_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.student_table.horizontalHeader().setStretchLastSection(True)
        self.student_table.resizeColumnsToContents()
        self.student_table.photo_dropped.connect(self.associate_photo)
        organisation_layout.addWidget(
            QLabel("Glisse une photo sur un élève pour l'associer.")
        )
        self.remove_student_button = QPushButton("Supprimer l'élève sélectionné")
        self.remove_student_button.clicked.connect(self.remove_selected_student)
        organisation_layout.addWidget(self.remove_student_button)
        organisation_layout.addWidget(self.student_table)

        export_tab = QWidget()
        self.title_input = QLineEdit("Trombinoscope")
        self.column_count = QSpinBox()
        self.column_count.setRange(1, 4)
        self.column_count.setValue(2)

        export_form = QFormLayout()
        export_form.addRow("Titre :", self.title_input)
        export_form.addRow("Nombre de colonnes :", self.column_count)

        word_button = QPushButton("Enregistrer en Word")
        word_button.clicked.connect(self.export_word)
        pdf_button = QPushButton("Enregistrer en PDF")
        pdf_button.clicked.connect(self.export_pdf)

        export_layout = QVBoxLayout(export_tab)
        export_layout.addLayout(export_form)
        export_layout.addWidget(
            QLabel("Le PDF présente les photos importées avec leur nom de fichier.")
        )
        export_layout.addWidget(word_button)
        export_layout.addWidget(pdf_button)
        export_layout.addStretch()

        tabs = QTabWidget()
        tabs.addTab(photos_tab, "Photos")
        tabs.addTab(organisation_tab, "Organisation")
        tabs.addTab(export_tab, "Export")
        self.setCentralWidget(tabs)

        about_action = self.menuBar().addMenu("Aide").addAction("À propos")
        about_action.triggered.connect(self.show_about)

    @staticmethod
    def find_app_version() -> str:
        project_file = Path(__file__).resolve().parents[2] / "pyproject.toml"
        if not project_file.is_file():
            project_file = Path(sys.executable).resolve().parent / "pyproject.toml"
        if not project_file.is_file():
            raise FileNotFoundError("Le fichier pyproject.toml est introuvable.")
        return read_project_version(project_file)

    def show_about(self) -> None:
        QMessageBox.about(
            self, "À propos", f"Trombinoscope\nVersion {self.app_version}"
        )

    def update_student_names(self) -> None:
        self.student_names = sorted(
            (student.display_name for student in self.project.students),
            key=name_sort_key,
        )

    def import_photos(self) -> None:
        default_folder = Path(__file__).resolve().parents[3] / "seance-02"
        if not default_folder.is_dir():
            default_folder = Path.home()

        folder = QFileDialog.getExistingDirectory(
            self, "Choisir un dossier de photos", str(default_folder)
        )
        if not folder:
            return

        try:
            photo_paths = sorted(
                path
                for path in Path(folder).iterdir()
                if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
            )
        except OSError as error:
            QMessageBox.critical(self, "Erreur", f"Impossible de lire le dossier : {error}")
            return

        if not photo_paths:
            self.project.photos = []
            for student in self.project.students:
                student.photo_path = None
            self.photo_list.clear()
            self.student_model.refresh()
            self.preview.show_message("Aucune image JPG ou PNG dans ce dossier.")
            return

        try:
            cascade_path = find_cascade_file()
        except OSError as error:
            QMessageBox.critical(
                self, "Erreur", f"Impossible de préparer les photos : {error}"
            )
            return

        self.import_button.setEnabled(False)
        self._import_progress = QProgressDialog(
            "Analyse des photos...", "", 0, len(photo_paths), self
        )
        self._import_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self._import_progress.setMinimumDuration(0)
        self._import_progress.setCancelButton(None)

        self._import_worker = PhotoImportWorker(photo_paths, cascade_path, self)
        self._import_worker.progress_changed.connect(self.update_import_progress)
        self._import_worker.completed.connect(self.finish_import_photos)
        self._import_worker.finished.connect(self.clear_import_worker)
        self._import_worker.start()

    def update_import_progress(self, current: int, total: int) -> None:
        if self._import_progress is None:
            return
        self._import_progress.setLabelText(
            f"Analyse des photos : {current} sur {total}"
        )
        self._import_progress.setValue(current)

    def finish_import_photos(
        self, photos: list[ProjectPhoto], errors: list[tuple[Path, str]]
    ) -> None:
        if self._import_progress is not None:
            self._import_progress.setValue(self._import_progress.maximum())
            self._import_progress.close()
            self._import_progress = None
        self.import_button.setEnabled(True)

        self.project.photos = photos
        available_paths = {photo.original_path for photo in photos}
        for student in self.project.students:
            if student.photo_path not in available_paths:
                student.photo_path = None
        self.student_model.refresh()
        self.photo_list.clear()
        for photo in self.project.photos:
            item = QListWidgetItem(photo.original_path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(photo.original_path))
            self.photo_list.addItem(item)

        if self.project.photos:
            self.photo_list.setCurrentRow(0)
            no_face_count = sum(photo.face_count == 0 for photo in self.project.photos)
            multiple_face_count = sum(
                photo.face_count > 1 for photo in self.project.photos
            )
            if no_face_count or multiple_face_count:
                QMessageBox.information(
                    self,
                    "Détection des visages",
                    f"Aucun visage détecté dans {no_face_count} photo(s) : "
                    "le recadrage sera centré. "
                    f"Le plus grand visage sera choisi dans "
                    f"{multiple_face_count} photo(s) avec plusieurs visages.",
                )
        else:
            self.preview.show_message("Aucune photo n'a pu être chargée.")

        if errors:
            error_names = ", ".join(path.name for path, _ in errors[:3])
            QMessageBox.warning(
                self,
                "Photos ignorées",
                f"{len(errors)} photo(s) n'ont pas pu être lues : {error_names}",
            )

    def clear_import_worker(self) -> None:
        self._import_worker = None

    def associate_photo(self, student_row: int, photo_path: str) -> None:
        if not 0 <= student_row < len(self.project.students):
            return

        path = Path(photo_path)
        if not any(photo.original_path == path for photo in self.project.photos):
            QMessageBox.warning(
                self, "Photo inconnue", "Cette photo n'est plus dans le projet."
            )
            return

        for student in self.project.students:
            if student.photo_path == path:
                student.photo_path = None

        student = self.project.students[student_row]
        student.photo_path = path
        self.student_model.refresh()

    def remove_selected_student(self) -> None:
        row = self.student_table.currentIndex().row()
        if not 0 <= row < len(self.project.students):
            QMessageBox.information(
                self, "Élève", "Sélectionne d'abord un élève dans le tableau."
            )
            return

        answer = QMessageBox.question(
            self,
            "Supprimer l'élève",
            "Supprimer cet élève du projet ? Sa photo importée restera disponible.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self.student_model.remove_student(row)
        self.update_student_names()

    def remove_current_photo(self) -> None:
        row = self.photo_list.currentRow()
        if not 0 <= row < len(self.project.photos):
            QMessageBox.information(
                self, "Photo", "Sélectionne d'abord une photo dans la liste."
            )
            return

        answer = QMessageBox.question(
            self,
            "Supprimer la photo",
            "Retirer cette photo du projet ? Le fichier original ne sera pas supprimé.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        removed_photo = self.project.photos.pop(row)
        for student in self.project.students:
            if student.photo_path == removed_photo.original_path:
                student.photo_path = None

        self.photo_list.blockSignals(True)
        self.photo_list.takeItem(row)
        self.photo_list.blockSignals(False)
        self.student_model.refresh()

        if self.project.photos:
            self.photo_list.setCurrentRow(min(row, len(self.project.photos) - 1))
        else:
            self.preview.show_message("Importe un dossier pour afficher ses photos.")

    def show_preview(self, item, _previous=None) -> None:
        self._cropping_photo = None
        if item is None:
            self.preview.show_message("Importe un dossier pour afficher ses photos.")
            return

        photo = self.project.photos[self.photo_list.row(item)]
        try:
            image = self.photo_pixmap(photo)
        except (OSError, ValueError) as error:
            self.preview.show_message(f"Impossible de lire la photo : {error}")
            return
        if image.isNull():
            self.preview.show_message(
                f"Impossible de lire {photo.original_path.name}."
            )
            return

        self.preview.show_image(image)

    @staticmethod
    def photo_pixmap(photo: ProjectPhoto) -> QPixmap:
        image = prepare_photo(
            photo.original_path,
            photo.aspect_ratio,
            photo.face_box,
            photo.manual_crop_box,
        )
        return MainWindow.image_to_pixmap(image)

    @staticmethod
    def image_to_pixmap(image: Image.Image) -> QPixmap:
        output = BytesIO()
        image.save(output, format="PNG")
        pixmap = QPixmap()
        pixmap.loadFromData(output.getvalue(), "PNG")
        return pixmap

    def start_manual_crop(self) -> None:
        row = self.photo_list.currentRow()
        if row < 0:
            QMessageBox.information(self, "Recadrage", "Sélectionne d'abord une photo.")
            return

        photo = self.project.photos[row]
        try:
            original = load_oriented_image(photo.original_path)
        except OSError as error:
            QMessageBox.critical(self, "Erreur", f"Impossible de lire la photo : {error}")
            return

        self._cropping_photo = photo
        self.preview.begin_crop(self.image_to_pixmap(original))

    def apply_manual_crop(self, crop_box: tuple[int, int, int, int]) -> None:
        if self._cropping_photo is None:
            return
        self._cropping_photo.manual_crop_box = crop_box
        self._cropping_photo = None
        self.show_preview(self.photo_list.currentItem())

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._import_worker is not None and self._import_worker.isRunning():
            self._import_worker.requestInterruption()
            self._import_worker.wait()
        event.accept()

    def apply_photo_format(self) -> None:
        if not self.project.photos:
            QMessageBox.information(self, "Photos", "Importe d'abord des photos.")
            return
        self.project.apply_photo_format(self.format_combo.currentData())
        self.show_preview(self.photo_list.currentItem())

    def restore_current_photo(self) -> None:
        row = self.photo_list.currentRow()
        if row < 0:
            QMessageBox.information(self, "Photos", "Sélectionne une photo.")
            return
        self.project.restore_photo(row)
        self.show_preview(self.photo_list.currentItem())

    def export_optimized_photos(self) -> None:
        if not self.project.photos:
            QMessageBox.information(self, "Photos", "Importe d'abord des photos.")
            return

        folder = QFileDialog.getExistingDirectory(
            self, "Choisir le dossier de destination"
        )
        if not folder:
            return

        output_folder = Path(folder)
        output_paths = [
            output_folder / f"{photo.original_path.stem}.jpg"
            for photo in self.project.photos
        ]
        if any(path.exists() for path in output_paths):
            QMessageBox.warning(
                self,
                "Fichiers déjà présents",
                "Le dossier contient déjà un fichier avec le même nom. "
                "Choisis un autre dossier pour éviter de remplacer des fichiers.",
            )
            return

        try:
            for photo, output_path in zip(self.project.photos, output_paths):
                image = prepare_photo(
                    photo.original_path,
                    photo.aspect_ratio,
                    photo.face_box,
                    photo.manual_crop_box,
                )
                output_path.write_bytes(jpeg_bytes_under_limit(image))
        except OSError as error:
            QMessageBox.critical(
                self, "Erreur", f"Impossible d'enregistrer les photos : {error}"
            )
            return
        except ValueError as error:
            QMessageBox.critical(self, "Erreur", str(error))
            return

        QMessageBox.information(
            self,
            "Terminé",
            f"Les photos optimisées ont été enregistrées dans : {output_folder}",
        )

    def toggle_view(self) -> None:
        if self.toggle_button.text() == "Afficher en grille":
            self.photo_list.setViewMode(QListWidget.ViewMode.IconMode)
            self.photo_list.setGridSize(QSize(140, 70))
            self.toggle_button.setText("Afficher en liste")
        else:
            self.photo_list.setViewMode(QListWidget.ViewMode.ListMode)
            self.toggle_button.setText("Afficher en grille")

    def export_word(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le document",
            "trombinoscope.docx",
            "Document Word (*.docx)",
        )
        if not path:
            return
        if not path.lower().endswith(".docx"):
            path += ".docx"

        columns = self.column_count.value()
        rows = (len(self.student_names) + columns - 1) // columns
        document = Document()
        document.add_heading(self.title_input.text(), level=1)
        table = document.add_table(rows=rows, cols=columns)
        table.style = "Table Grid"

        for index, name in enumerate(self.student_names):
            cell = table.cell(index // columns, index % columns)
            cell.text = f"Photo à ajouter\n{name}"

        try:
            document.save(path)
        except OSError as error:
            QMessageBox.critical(self, "Erreur", f"Impossible d'enregistrer : {error}")
            return

        QMessageBox.information(self, "Terminé", "Le document Word a été créé.")

    def export_pdf(self) -> None:
        if not self.project.photos:
            QMessageBox.information(self, "PDF", "Importe d'abord des photos.")
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le document",
            "trombinoscope.pdf",
            "Document PDF (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"

        photos: list[tuple[str, QPixmap]] = []
        for photo in self.project.photos:
            image = self.photo_pixmap(photo)
            if image.isNull():
                QMessageBox.critical(
                    self,
                    "Erreur",
                    f"Impossible de lire {photo.original_path.name}.",
                )
                return
            photos.append((photo.original_path.stem, image))

        columns = self.column_count.value()
        rows_per_page = 3
        items_per_page = columns * rows_per_page
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setResolution(96)
        painter = QPainter(writer)
        if not painter.isActive():
            QMessageBox.critical(self, "Erreur", "Impossible de créer le PDF.")
            return

        page_width = writer.width()
        page_height = writer.height()
        margin = 32
        header_height = 64
        cell_width = (page_width - 2 * margin) / columns
        cell_height = (page_height - header_height - margin) / rows_per_page

        painter.drawText(
            0,
            20,
            page_width,
            32,
            Qt.AlignmentFlag.AlignCenter,
            self.title_input.text(),
        )
        for index, (photo_name, image) in enumerate(photos):
            if index > 0 and index % items_per_page == 0:
                writer.newPage()
                painter.drawText(
                    0,
                    20,
                    page_width,
                    32,
                    Qt.AlignmentFlag.AlignCenter,
                    self.title_input.text(),
                )

            page_index = index % items_per_page
            row = page_index // columns
            column = page_index % columns
            x = margin + column * cell_width
            y = header_height + row * cell_height
            image_width = int(cell_width - 16)
            image_height = int(cell_height - 48)
            scaled_image = image.scaled(
                image_width,
                image_height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            image_x = int(x + (cell_width - scaled_image.width()) / 2)
            painter.drawPixmap(image_x, int(y + 8), scaled_image)
            painter.drawText(
                int(x + 8),
                int(y + cell_height - 32),
                int(cell_width - 16),
                24,
                Qt.AlignmentFlag.AlignCenter,
                photo_name,
            )

        painter.end()
        output_file = Path(path)
        if not output_file.is_file() or output_file.stat().st_size == 0:
            QMessageBox.critical(self, "Erreur", "Le PDF n'a pas pu être enregistré.")
            return
        QMessageBox.information(self, "Terminé", "Le document PDF a été créé.")


def main() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
