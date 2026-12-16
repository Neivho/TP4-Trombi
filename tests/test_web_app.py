import sqlite3
from io import BytesIO

from PIL import Image
import pytest

from people import PEOPLE
from web_app import create_app


@pytest.fixture
def app_and_client(tmp_path):
    database = tmp_path / "trombinoscope.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": database})
    with app.test_client() as client:
        client.get("/admin/setup")
        client.post(
            "/admin/setup",
            data={
                "csrf_token": csrf_token(client),
                "password": "un-mot-de-passe-solide",
                "confirmation": "un-mot-de-passe-solide",
            },
        )
        client.get("/")
        yield app, client


def csrf_token(client):
    with client.session_transaction() as session:
        return session["csrf_token"]


def person_rows(app):
    with sqlite3.connect(app.config["DATABASE"]) as db:
        db.row_factory = sqlite3.Row
        return db.execute(
            """
            SELECT id, name, photo, first_name, last_name, phone, email, class_id
            FROM people ORDER BY id
            """
        ).fetchall()


def classes(app):
    with sqlite3.connect(app.config["DATABASE"]) as db:
        db.row_factory = sqlite3.Row
        return db.execute("SELECT id, name FROM classes ORDER BY id").fetchall()


def make_png():
    image = BytesIO()
    Image.new("RGB", (20, 20), (90, 110, 180)).save(image, format="PNG")
    image.seek(0)
    return image


def test_home_page_lists_existing_class_and_links_to_its_students(app_and_client):
    app, client = app_and_client

    response = client.get("/")

    assert response.status_code == 200
    assert b"Classe 1" in response.data
    assert b"/classes/1" in response.data
    assert len(classes(app)) == 1


def test_missing_seed_photo_uses_neutral_placeholder(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "web_app.PEOPLE",
        [{"name": "Élève témoin", "photo": "missing-photo.jpg"}],
    )
    app = create_app({"TESTING": True, "DATABASE": tmp_path / "trombinoscope.sqlite3"})

    assert person_rows(app)[0]["photo"] == "images/placeholder.svg"
    with app.test_client() as client:
        assert client.get("/static/images/placeholder.svg").status_code == 200


def test_public_visitors_can_view_but_not_change_students_or_classes(app_and_client):
    app, _admin_client = app_and_client
    person = person_rows(app)[0]

    with app.test_client() as client:
        home = client.get("/")
        class_page = client.get("/classes/1")
        profile = client.get(f"/classes/1/people/{person['id']}")

        assert home.status_code == 200
        assert class_page.status_code == 200
        assert profile.status_code == 200
        assert b"Configurer l\xe2\x80\x99administration" not in home.data
        assert b"Ajouter un \xc3\xa9l\xc3\xa8ve" not in class_page.data

        response = client.post(
            "/classes",
            data={"csrf_token": csrf_token(client), "name": "Classe interdite"},
        )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/login")
    assert all(item["name"] != "Classe interdite" for item in classes(app))


def test_initial_admin_setup_is_only_available_from_this_computer(tmp_path):
    app = create_app(
        {"TESTING": True, "DATABASE": tmp_path / "remote-setup.sqlite3"}
    )

    with app.test_client() as client:
        response = client.get(
            "/admin/setup",
            environ_base={"REMOTE_ADDR": "203.0.113.10"},
        )

    assert response.status_code == 403


def test_admin_password_setup_and_login(app_and_client):
    _app, client = app_and_client
    with client.session_transaction() as browser_session:
        browser_session.clear()

    login_page = client.get("/admin/login")
    assert login_page.status_code == 200

    wrong_password = client.post(
        "/admin/login",
        data={
            "csrf_token": csrf_token(client),
            "password": "incorrect-password",
        },
        follow_redirects=True,
    )
    assert b"Mot de passe incorrect" in wrong_password.data

    correct_password = client.post(
        "/admin/login",
        data={
            "csrf_token": csrf_token(client),
            "password": "un-mot-de-passe-solide",
        },
        follow_redirects=True,
    )
    assert correct_password.status_code == 200
    assert b"Classes existantes" in correct_password.data


def test_password_is_stored_as_a_hash_not_plain_text(app_and_client):
    app, _client = app_and_client

    with sqlite3.connect(app.config["DATABASE"]) as db:
        password_hash = db.execute(
            "SELECT value FROM app_settings WHERE key = 'admin_password_hash'"
        ).fetchone()[0]

    assert password_hash != "un-mot-de-passe-solide"
    assert password_hash.startswith("scrypt:")


def test_admin_can_rename_a_class_and_duplicate_names_are_rejected(app_and_client):
    app, client = app_and_client
    client.post(
        "/classes",
        data={"csrf_token": csrf_token(client), "name": "Classe 2"},
    )
    second_class = next(item for item in classes(app) if item["name"] == "Classe 2")

    response = client.post(
        f"/classes/{second_class['id']}/rename",
        data={"csrf_token": csrf_token(client), "name": "Groupe A"},
    )
    assert response.status_code == 302
    assert any(item["name"] == "Groupe A" for item in classes(app))

    response = client.post(
        f"/classes/{second_class['id']}/rename",
        data={"csrf_token": csrf_token(client), "name": "Classe 1"},
        follow_redirects=True,
    )
    assert b"porte d\xc3\xa9j\xc3\xa0 ce nom" in response.data
    assert any(item["name"] == "Groupe A" for item in classes(app))


def test_students_are_sorted_by_last_name(app_and_client):
    _app, client = app_and_client
    for first_name, last_name in (("Zoé", "Alpha"), ("Alice", "Zulu")):
        client.post(
            "/people",
            data={
                "csrf_token": csrf_token(client),
                "class_id": "1",
                "first_name": first_name,
                "last_name": last_name,
            },
        )

    page = client.get("/classes/1").data

    assert page.index("Zoé Alpha".encode()) < page.index("Alice Zulu".encode())


def test_profile_leaves_unprovided_contact_details_blank(app_and_client):
    app, client = app_and_client
    person = person_rows(app)[0]

    response = client.get(
        f"/classes/{person['class_id']}/people/{person['id']}"
    )

    assert response.status_code == 200
    assert person["name"].encode() in response.data
    assert b"Aucune coordonn" in response.data
    assert b"mailto:" not in response.data


def test_add_person_saves_contact_details_and_validated_photo(app_and_client):
    app, client = app_and_client

    response = client.post(
        "/people",
        data={
            "csrf_token": csrf_token(client),
            "class_id": "1",
            "first_name": "Camille",
            "last_name": "Martin",
            "phone": "0612345678",
            "email": "camille@example.fr",
            "photo": (make_png(), "camille.png"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    added = next(row for row in person_rows(app) if row["name"] == "Camille Martin")
    assert added["first_name"] == "Camille"
    assert added["last_name"] == "Martin"
    assert added["phone"] == "0612345678"
    assert added["email"] == "camille@example.fr"
    assert added["photo"].startswith("uploads/")

    photo_response = client.get(f"/static/{added['photo']}")
    profile_response = client.get(
        f"/classes/{added['class_id']}/people/{added['id']}"
    )
    assert photo_response.status_code == 200
    assert photo_response.mimetype == "image/png"
    assert b"0612345678" in profile_response.data
    assert b"camille@example.fr" in profile_response.data


def test_edit_person_updates_details_and_keeps_photo_when_not_replaced(
    app_and_client,
):
    app, client = app_and_client
    person = person_rows(app)[0]

    response = client.post(
        f"/classes/{person['class_id']}/people/{person['id']}/edit",
        data={
            "csrf_token": csrf_token(client),
            "first_name": "Camille",
            "last_name": "Martin",
            "phone": "0612345678",
            "email": "camille@example.fr",
        },
    )

    assert response.status_code == 302
    updated = next(row for row in person_rows(app) if row["id"] == person["id"])
    assert updated["name"] == "Camille Martin"
    assert updated["first_name"] == "Camille"
    assert updated["last_name"] == "Martin"
    assert updated["phone"] == "0612345678"
    assert updated["email"] == "camille@example.fr"
    assert updated["photo"] == person["photo"]


def test_delete_person_persists_without_removing_original_photo(app_and_client):
    app, client = app_and_client
    person = person_rows(app)[0]
    original_photo_url = f"/static/{person['photo']}"

    response = client.post(
        f"/classes/{person['class_id']}/people/{person['id']}/delete",
        data={"csrf_token": csrf_token(client)},
    )

    assert response.status_code == 302
    assert all(row["id"] != person["id"] for row in person_rows(app))
    assert client.get(original_photo_url).status_code == 200

    restarted_app = create_app(
        {"TESTING": True, "DATABASE": app.config["DATABASE"]}
    )
    with restarted_app.test_client() as restarted_client:
        assert restarted_client.get(
            f"/classes/{person['class_id']}/people/{person['id']}"
        ).status_code == 404
    assert len(person_rows(restarted_app)) == len(PEOPLE) - 1


def test_unsupported_photo_format_is_rejected_without_adding_person(app_and_client):
    app, client = app_and_client
    initial_count = len(person_rows(app))

    response = client.post(
        "/people",
        data={
            "csrf_token": csrf_token(client),
            "class_id": "1",
            "first_name": "Camille",
            "last_name": "Martin",
            "photo": (BytesIO(b"not an image"), "fake.gif"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Choisis une photo JPG ou PNG" in response.data
    assert len(person_rows(app)) == initial_count


def test_invalid_email_is_rejected_without_adding_person(app_and_client):
    app, client = app_and_client
    initial_count = len(person_rows(app))

    response = client.post(
        "/people",
        data={
            "csrf_token": csrf_token(client),
            "class_id": "1",
            "first_name": "Camille",
            "email": "invalid-email",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"adresse e-mail valide" in response.data
    assert len(person_rows(app)) == initial_count


def test_post_without_csrf_token_is_rejected(app_and_client):
    app, client = app_and_client

    response = client.post(
        "/people",
        data={"class_id": "1", "first_name": "Camille", "last_name": "Martin"},
    )

    assert response.status_code == 400
    assert all(row["name"] != "Camille Martin" for row in person_rows(app))


def test_create_class_add_students_and_keep_them_separate(app_and_client):
    app, client = app_and_client
    class_response = client.post(
        "/classes",
        data={"csrf_token": csrf_token(client), "name": "Classe 2"},
    )
    second_class = next(item for item in classes(app) if item["name"] == "Classe 2")
    response = client.post(
        "/people",
        data={
            "csrf_token": csrf_token(client),
            "class_id": str(second_class["id"]),
            "first_name": "Noémie",
            "last_name": "Durand",
        },
    )

    assert class_response.status_code == 302
    assert response.status_code == 302
    assert len(person_rows(app)) == len(PEOPLE) + 1
    added = next(row for row in person_rows(app) if row["name"] == "Noémie Durand")
    assert added["class_id"] == second_class["id"]
    page = client.get(f"/classes/{second_class['id']}")
    assert "Noémie Durand".encode() in page.data
    assert b"Classe 1" not in page.data


def test_delete_class_removes_its_students_but_not_other_classes(app_and_client):
    app, client = app_and_client
    client.post(
        "/classes",
        data={"csrf_token": csrf_token(client), "name": "Classe 2"},
    )
    second_class = next(item for item in classes(app) if item["name"] == "Classe 2")
    client.post(
        "/people",
        data={
            "csrf_token": csrf_token(client),
            "class_id": str(second_class["id"]),
            "first_name": "Noémie",
            "last_name": "Durand",
        },
    )

    response = client.post(
        f"/classes/{second_class['id']}/delete",
        data={"csrf_token": csrf_token(client)},
    )

    assert response.status_code == 302
    assert [item["name"] for item in classes(app)] == ["Classe 1"]
    assert len(person_rows(app)) == len(PEOPLE)
    assert all(row["name"] != "Noémie Durand" for row in person_rows(app))


def test_empty_class_list_stays_empty_after_restart_and_can_be_recreated(tmp_path):
    database = tmp_path / "empty-trombinoscope.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": database})
    with app.test_client() as client:
        client.get("/admin/setup")
        client.post(
            "/admin/setup",
            data={
                "csrf_token": csrf_token(client),
                "password": "un-mot-de-passe-solide",
                "confirmation": "un-mot-de-passe-solide",
            },
        )
        client.get("/admin")
        token = csrf_token(client)
        client.post("/classes/1/delete", data={"csrf_token": token})

    restarted_app = create_app({"TESTING": True, "DATABASE": database})
    with restarted_app.test_client() as client:
        response = client.get("/")
        assert b"Aucun trombinoscope" in response.data
        client.get("/admin/login")
        client.post(
            "/admin/login",
            data={
                "csrf_token": csrf_token(client),
                "password": "un-mot-de-passe-solide",
            },
        )
        client.get("/admin")
        token = csrf_token(client)
        client.post(
            "/admin/setup",
            data={
                "csrf_token": token,
                "password": "autre-mot-de-passe-solide",
                "confirmation": "autre-mot-de-passe-solide",
            },
        )
        client.get("/admin")
        token = csrf_token(client)
        response = client.post(
            "/classes",
            data={"csrf_token": token, "name": "Nouvelle classe"},
        )

    assert response.status_code == 302
    assert [item["name"] for item in classes(restarted_app)] == ["Nouvelle classe"]
    assert person_rows(restarted_app) == []


def test_initialization_migrates_existing_people_without_changing_them(tmp_path):
    database = tmp_path / "old-trombinoscope.sqlite3"
    with sqlite3.connect(database) as db:
        db.executescript(
            """
            CREATE TABLE people (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                photo TEXT
            );
            CREATE TABLE app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            INSERT INTO people (id, name, photo)
            VALUES (42, 'Camille Martin', 'images/camille.jpg');
            INSERT INTO app_meta (key, value) VALUES ('seeded', 'yes');
            """
        )

    app = create_app({"TESTING": True, "DATABASE": database})
    person = next(row for row in person_rows(app) if row["id"] == 42)

    assert person["name"] == "Camille Martin"
    assert person["photo"] == "images/camille.jpg"
    assert person["first_name"] == ""
    assert person["last_name"] == ""
    assert person["phone"] == ""
    assert person["email"] == ""
    assert person["class_id"] == 1
    assert [item["name"] for item in classes(app)] == ["Classe 1"]
