import pytest
from werkzeug.security import generate_password_hash

import db
from app import app as flask_app


TEST_USERS = {
    "client": {
        "username": "client_test",
        "password": "client-test-password",
        "role": "client",
    },
    "staff": {
        "username": "staff_test",
        "password": "staff-test-password",
        "role": "staff",
    },
}


@pytest.fixture
def app(tmp_path):
    original_config = flask_app.config.copy()
    flask_app.config.update(
        TESTING=True,
        SECRET_KEY="pytest-only-secret-key",
        DATABASE=str(tmp_path / "test.sqlite"),
    )

    try:
        with flask_app.app_context():
            db.init_db()
            connection = db.get_db()
            connection.executemany(
                """
                INSERT INTO users (username, password_hash, role)
                VALUES (?, ?, ?)
                """,
                [
                    (
                        user["username"],
                        generate_password_hash(user["password"], method="scrypt"),
                        user["role"],
                    )
                    for user in TEST_USERS.values()
                ],
            )
            connection.commit()

        yield flask_app
    finally:
        try:
            with flask_app.app_context():
                db.close_db()
        finally:
            flask_app.config.clear()
            flask_app.config.update(original_config)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(client):
    def submit_login(username, password):
        return client.post(
            "/login",
            data={"username": username, "password": password},
        )

    return submit_login
