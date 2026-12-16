import hmac
from functools import wraps
from pathlib import Path
import secrets
import sqlite3

from flask import (
    Flask,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from people import PEOPLE


PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            password = get_db().execute(
                "SELECT value FROM app_settings WHERE key = 'admin_password_hash'"
            ).fetchone()
            page = "admin_login" if password else "admin_setup"
            return redirect(url_for(page))
        return view(*args, **kwargs)

    return wrapped


def get_db():
    if "db" not in g:
        db = sqlite3.connect(current_app.config["DATABASE"])
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        g.db = db
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def initialize_database(app, first_start):
    with app.app_context():
        db = get_db()
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS people (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                photo TEXT,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                class_id INTEGER REFERENCES classes(id)
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )

        columns = {row["name"] for row in db.execute("PRAGMA table_info(people)")}
        for column in ("first_name", "last_name", "phone", "email", "class_id"):
            if column not in columns:
                if column == "class_id":
                    db.execute("ALTER TABLE people ADD COLUMN class_id INTEGER")
                else:
                    db.execute(f"ALTER TABLE people ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

        class_row = db.execute("SELECT id FROM classes ORDER BY id LIMIT 1").fetchone()
        needs_default_class = db.execute(
            "SELECT 1 FROM people WHERE class_id IS NULL LIMIT 1"
        ).fetchone()
        if class_row is None and (first_start or needs_default_class):
            db.execute("INSERT INTO classes (id, name) VALUES (1, 'Classe 1')")
            class_row = db.execute("SELECT id FROM classes WHERE name = 'Classe 1'").fetchone()
        if class_row is not None:
            db.execute(
                "UPDATE people SET class_id = ? WHERE class_id IS NULL",
                (class_row["id"],),
            )

        if first_start:
            db.executemany(
                "INSERT INTO people (name, photo, class_id) VALUES (?, ?, ?)",
                [
                    (
                        person["name"],
                        f"images/{person['photo']}"
                        if (Path(app.static_folder) / "images" / person["photo"]).is_file()
                        else "images/placeholder.svg",
                        class_row["id"],
                    )
                    for person in PEOPLE
                ],
            )
        db.commit()


def person_form_data(form, old_name=""):
    first_name = form.get("first_name", "").strip()
    last_name = form.get("last_name", "").strip()
    phone = form.get("phone", "").strip()
    email = form.get("email", "").strip()

    if not first_name and not last_name:
        if not old_name:
            raise ValueError("Renseigne au moins un prénom ou un nom.")
        name = old_name
    else:
        name = " ".join(part for part in (first_name, last_name) if part)

    if len(first_name) > 60 or len(last_name) > 60 or len(name) > 121:
        raise ValueError("Le nom et le prénom sont trop longs.")
    if len(phone) > 30 or len(email) > 254:
        raise ValueError("Le téléphone ou l’adresse e-mail est trop long.")
    if email and "@" not in email:
        raise ValueError("Saisis une adresse e-mail valide.")

    return name, first_name, last_name, phone, email


def save_photo(upload):
    if upload is None or not upload.filename:
        return None

    extension = Path(secure_filename(upload.filename)).suffix.lower()
    if extension not in PHOTO_EXTENSIONS:
        raise ValueError("Choisis une photo JPG ou PNG.")

    filename = f"{secrets.token_hex(8)}{extension}"
    folder = Path(current_app.static_folder) / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    upload.save(folder / filename)
    return f"uploads/{filename}"


def delete_photo(photo):
    if photo and photo.startswith("uploads/"):
        filename = Path(photo).name
        path = Path(current_app.static_folder) / "uploads" / filename
        if path.exists():
            path.unlink()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=secrets.token_hex(16),
        DATABASE=Path(app.instance_path) / "trombinoscope.sqlite3",
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    database = Path(app.config["DATABASE"])
    first_start = not database.exists()
    database.parent.mkdir(parents=True, exist_ok=True)
    app.config["DATABASE"] = database
    if not test_config or "SECRET_KEY" not in test_config:
        secret_file = database.parent / "flask_secret_key"
        if secret_file.exists():
            app.config["SECRET_KEY"] = secret_file.read_text(encoding="utf-8")
        else:
            app.config["SECRET_KEY"] = secrets.token_hex(32)
            secret_file.write_text(app.config["SECRET_KEY"], encoding="utf-8")

    app.teardown_appcontext(close_db)
    initialize_database(app, first_start)

    @app.context_processor
    def add_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        password = get_db().execute(
            "SELECT 1 FROM app_settings WHERE key = 'admin_password_hash'"
        ).fetchone()
        return {
            "csrf_token": session["csrf_token"],
            "is_admin": bool(session.get("is_admin")),
            "admin_password_set": password is not None,
        }

    @app.before_request
    def check_csrf_token():
        if request.method == "POST":
            expected = session.get("csrf_token", "")
            supplied = request.form.get("csrf_token", "")
            if not expected or not hmac.compare_digest(expected, supplied):
                abort(400)

    @app.route("/admin/setup", methods=["GET", "POST"])
    def admin_setup():
        db = get_db()
        password_exists = db.execute(
            "SELECT 1 FROM app_settings WHERE key = 'admin_password_hash'"
        ).fetchone()
        if password_exists:
            return redirect(url_for("admin_login"))
        if request.remote_addr not in {"127.0.0.1", "::1"}:
            abort(403)
        if request.method == "POST":
            password = request.form.get("password", "")
            confirmation = request.form.get("confirmation", "")
            if len(password) < 10:
                flash("Choisis un mot de passe d’au moins 10 caractères.", "error")
            elif password != confirmation:
                flash("Les deux mots de passe ne correspondent pas.", "error")
            else:
                db.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?)",
                    ("admin_password_hash", generate_password_hash(password)),
                )
                db.commit()
                session.clear()
                session["is_admin"] = True
                flash("L’administration est configurée.", "success")
                return redirect(url_for("admin_dashboard"))
        return render_template("admin_setup.html")

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        db = get_db()
        password_hash = db.execute(
            "SELECT value FROM app_settings WHERE key = 'admin_password_hash'"
        ).fetchone()
        if password_hash is None:
            return redirect(url_for("admin_setup"))
        if request.method == "POST":
            password = request.form.get("password", "")
            if check_password_hash(password_hash["value"], password):
                session.clear()
                session["is_admin"] = True
                return redirect(url_for("admin_dashboard"))
            flash("Mot de passe incorrect.", "error")
        return render_template("admin_login.html")

    @app.route("/admin/logout", methods=["POST"])
    def admin_logout():
        session.clear()
        flash("Tu es déconnecté de l’administration.", "success")
        return redirect(url_for("index"))

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        classes = get_db().execute(
            """
            SELECT classes.id, classes.name, COUNT(people.id) AS people_count
            FROM classes LEFT JOIN people ON people.class_id = classes.id
            GROUP BY classes.id
            ORDER BY classes.name COLLATE NOCASE
            """
        ).fetchall()
        return render_template("admin.html", classes=classes)

    @app.route("/")
    def index():
        classes = get_db().execute(
            """
            SELECT classes.id, classes.name, COUNT(people.id) AS people_count
            FROM classes LEFT JOIN people ON people.class_id = classes.id
            GROUP BY classes.id
            ORDER BY classes.name COLLATE NOCASE
            """
        ).fetchall()
        return render_template("index.html", classes=classes)

    @app.route("/classes/<int:class_id>")
    def class_detail(class_id):
        db = get_db()
        school_class = db.execute(
            "SELECT * FROM classes WHERE id = ?", (class_id,)
        ).fetchone()
        if school_class is None:
            abort(404)
        people = db.execute(
            """
            SELECT * FROM people WHERE class_id = ?
            ORDER BY
                CASE WHEN last_name = '' THEN name ELSE last_name END COLLATE NOCASE,
                first_name COLLATE NOCASE,
                name COLLATE NOCASE
            """,
            (class_id,),
        ).fetchall()
        return render_template(
            "class.html", school_class=school_class, people=people
        )

    @app.route("/classes/<int:class_id>/people/<int:person_id>")
    def person_detail(class_id, person_id):
        person = get_db().execute(
            "SELECT * FROM people WHERE id = ? AND class_id = ?",
            (person_id, class_id),
        ).fetchone()
        if person is None:
            abort(404)
        school_class = get_db().execute(
            "SELECT * FROM classes WHERE id = ?", (class_id,)
        ).fetchone()
        return render_template("person.html", person=person, school_class=school_class)

    @app.route("/classes", methods=["POST"])
    @admin_required
    def add_class():
        name = request.form.get("name", "").strip()
        if not name or len(name) > 60:
            flash("Le nom de la classe est obligatoire (60 caractères maximum).", "error")
            return redirect(url_for("index"))
        try:
            db = get_db()
            db.execute("INSERT INTO classes (name) VALUES (?)", (name,))
            db.commit()
        except sqlite3.IntegrityError:
            flash("Une classe porte déjà ce nom.", "error")
            return redirect(url_for("index"))
        flash(f"{name} a été créée.", "success")
        return redirect(url_for("index"))

    @app.route("/classes/<int:class_id>/rename", methods=["POST"])
    @admin_required
    def rename_class(class_id):
        name = request.form.get("name", "").strip()
        if not name or len(name) > 60:
            flash("Le nom de la classe est obligatoire (60 caractères maximum).", "error")
            return redirect(url_for("admin_dashboard"))

        db = get_db()
        if db.execute(
            "SELECT 1 FROM classes WHERE id = ?", (class_id,)
        ).fetchone() is None:
            abort(404)
        try:
            db.execute("UPDATE classes SET name = ? WHERE id = ?", (name, class_id))
            db.commit()
        except sqlite3.IntegrityError:
            flash("Une classe porte déjà ce nom.", "error")
            return redirect(url_for("admin_dashboard"))
        flash("Le nom de la classe a été modifié.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/classes/<int:class_id>/delete", methods=["POST"])
    @admin_required
    def delete_class(class_id):
        db = get_db()
        school_class = db.execute(
            "SELECT name FROM classes WHERE id = ?", (class_id,)
        ).fetchone()
        if school_class is None:
            abort(404)
        photos = db.execute(
            "SELECT photo FROM people WHERE class_id = ?", (class_id,)
        ).fetchall()
        db.execute("DELETE FROM people WHERE class_id = ?", (class_id,))
        db.execute("DELETE FROM classes WHERE id = ?", (class_id,))
        db.commit()
        for photo in photos:
            delete_photo(photo["photo"])
        flash(f"{school_class['name']} et ses fiches ont été supprimées.", "success")
        return redirect(url_for("index"))

    @app.route("/people", methods=["POST"])
    @admin_required
    def add_person():
        class_id = request.form.get("class_id", type=int)
        if class_id is None or get_db().execute(
            "SELECT id FROM classes WHERE id = ?", (class_id,)
        ).fetchone() is None:
            abort(404)
        try:
            data = person_form_data(request.form)
            photo = save_photo(request.files.get("photo"))
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("class_detail", class_id=class_id))

        db = get_db()
        db.execute(
            """
            INSERT INTO people (name, photo, first_name, last_name, phone, email, class_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (data[0], photo, *data[1:], class_id),
        )
        db.commit()
        flash("La fiche a été ajoutée.", "success")
        return redirect(url_for("class_detail", class_id=class_id))

    @app.route("/classes/<int:class_id>/people/<int:person_id>/edit", methods=["POST"])
    @admin_required
    def edit_person(class_id, person_id):
        db = get_db()
        person = db.execute(
            "SELECT * FROM people WHERE id = ? AND class_id = ?",
            (person_id, class_id),
        ).fetchone()
        if person is None:
            abort(404)

        try:
            data = person_form_data(request.form, person["name"])
            photo = save_photo(request.files.get("photo")) or person["photo"]
        except ValueError as error:
            flash(str(error), "error")
            return redirect(
                url_for("person_detail", class_id=class_id, person_id=person_id)
            )

        db.execute(
            """
            UPDATE people
            SET name = ?, photo = ?, first_name = ?, last_name = ?, phone = ?, email = ?
            WHERE id = ?
            """,
            (*data[:1], photo, *data[1:], person_id),
        )
        db.commit()
        if photo != person["photo"]:
            delete_photo(person["photo"])
        flash("La fiche a été modifiée.", "success")
        return redirect(
            url_for("person_detail", class_id=class_id, person_id=person_id)
        )

    @app.route(
        "/classes/<int:class_id>/people/<int:person_id>/delete", methods=["POST"]
    )
    @admin_required
    def delete_person(class_id, person_id):
        db = get_db()
        person = db.execute(
            "SELECT name, photo FROM people WHERE id = ? AND class_id = ?",
            (person_id, class_id),
        ).fetchone()
        if person is None:
            abort(404)

        db.execute("DELETE FROM people WHERE id = ?", (person_id,))
        db.commit()
        delete_photo(person["photo"])
        flash("La fiche a été supprimée.", "success")
        return redirect(url_for("class_detail", class_id=class_id))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1")
