from datetime import date, timedelta

import db


def _insert_appointment(app, appointment_date, status, username="client_test"):
    with app.app_context():
        connection = db.get_db()
        client_user_id = connection.execute(
            "SELECT id FROM users WHERE username = ?",
            (username,),
        ).fetchone()["id"]
        connection.execute(
            """
            INSERT INTO appointments
                (client_name, service_id, date, time, notes, status, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Booked Example",
                1,
                appointment_date,
                "10:00",
                "Existing fictional appointment",
                status,
                client_user_id,
            ),
        )
        connection.commit()


def test_client_cannot_book_same_date_and_time_twice(app, client, login):
    login("client_test", "client-test-password")
    appointment_date = (date.today() + timedelta(days=30)).isoformat()
    first_booking = {
        "client_name": "Avery Example",
        "service_id": "1",
        "date": appointment_date,
        "time": "10:00",
        "notes": "First fictional booking",
    }

    first_response = client.post("/book", data=first_booking)
    assert first_response.status_code == 302

    with app.app_context():
        first_appointment = db.get_db().execute(
            """
            SELECT service_id, status
            FROM appointments
            WHERE date = ? AND time = ?
            """,
            (appointment_date, "10:00"),
        ).fetchone()

    assert first_appointment is not None
    assert first_appointment["service_id"] == 1
    assert first_appointment["status"] == "requested"

    second_response = client.post(
        "/book",
        data={
            "client_name": "Casey Sample",
            "service_id": "2",
            "date": appointment_date,
            "time": "10:00",
            "notes": "Second fictional booking",
        },
        follow_redirects=False,
    )

    with app.app_context():
        appointments_at_slot = db.get_db().execute(
            """
            SELECT id
            FROM appointments
            WHERE date = ? AND time = ?
            """,
            (appointment_date, "10:00"),
        ).fetchall()

    assert len(appointments_at_slot) == 1
    assert second_response.status_code == 200
    assert b"already booked" in second_response.data.lower()
    assert b'value="Casey Sample"' in second_response.data
    assert b'value="2"' in second_response.data
    assert f'value="{appointment_date}"'.encode() in second_response.data
    assert b'value="10:00"' in second_response.data
    assert b">Second fictional booking</textarea>" in second_response.data


def test_confirmed_appointment_blocks_slot(app, client, login):
    login("client_test", "client-test-password")
    appointment_date = (date.today() + timedelta(days=30)).isoformat()
    _insert_appointment(app, appointment_date, "confirmed")

    response = client.post(
        "/book",
        data={
            "client_name": "Second Client",
            "service_id": "2",
            "date": appointment_date,
            "time": "10:00",
            "notes": "Attempted booking",
        },
    )

    with app.app_context():
        appointments_at_slot = db.get_db().execute(
            """
            SELECT status
            FROM appointments
            WHERE date = ? AND time = ?
            """,
            (appointment_date, "10:00"),
        ).fetchall()

    assert response.status_code == 200
    assert b"already booked" in response.data.lower()
    assert [appointment["status"] for appointment in appointments_at_slot] == [
        "confirmed"
    ]


def test_canceled_appointment_does_not_block_slot(app, client, login):
    login("client_test", "client-test-password")
    appointment_date = (date.today() + timedelta(days=30)).isoformat()
    _insert_appointment(app, appointment_date, "canceled")

    response = client.post(
        "/book",
        data={
            "client_name": "New Client",
            "service_id": "2",
            "date": appointment_date,
            "time": "10:00",
            "notes": "Replacement fictional booking",
        },
        follow_redirects=False,
    )

    with app.app_context():
        appointments_at_slot = db.get_db().execute(
            """
            SELECT status, service_id
            FROM appointments
            WHERE date = ? AND time = ?
            ORDER BY id
            """,
            (appointment_date, "10:00"),
        ).fetchall()

    assert response.status_code == 302
    assert response.headers["Location"] == "/appointments"
    assert [appointment["status"] for appointment in appointments_at_slot] == [
        "canceled",
        "requested",
    ]
    assert [appointment["service_id"] for appointment in appointments_at_slot] == [
        1,
        2,
    ]


def test_client_can_cancel_own_appointment(app, client, login):
    login("client_test", "client-test-password")
    appointment_date = (date.today() + timedelta(days=45)).isoformat()

    booking_response = client.post(
        "/book",
        data={
            "client_name": "Morgan Fiction",
            "service_id": "3",
            "date": appointment_date,
            "time": "11:15",
            "notes": "Cancellation regression appointment",
        },
        follow_redirects=False,
    )
    assert booking_response.status_code == 302
    assert booking_response.headers["Location"] == "/appointments"

    with app.app_context():
        connection = db.get_db()
        appointment = connection.execute(
            """
            SELECT id, user_id, status
            FROM appointments
            WHERE client_name = ? AND date = ? AND time = ?
            """,
            ("Morgan Fiction", appointment_date, "11:15"),
        ).fetchone()
        client_user = connection.execute(
            "SELECT id FROM users WHERE username = ?",
            ("client_test",),
        ).fetchone()

    assert appointment is not None
    assert appointment["user_id"] == client_user["id"]
    assert appointment["status"] == "requested"

    appointments_response = client.get("/appointments")
    assert appointments_response.status_code == 200
    assert b"Morgan Fiction" in appointments_response.data
    assert (
        f'action="/appointments/{appointment["id"]}/cancel"'.encode()
        in appointments_response.data
    )
    assert b"Cancel" in appointments_response.data

    cancellation_response = client.post(
        f"/appointments/{appointment['id']}/cancel",
        follow_redirects=False,
    )
    assert cancellation_response.status_code == 302
    assert cancellation_response.headers["Location"] == "/appointments"

    with app.app_context():
        canceled_appointment = db.get_db().execute(
            "SELECT status FROM appointments WHERE id = ?",
            (appointment["id"],),
        ).fetchone()

    assert canceled_appointment["status"] == "canceled"


def test_client_cannot_cancel_another_clients_appointment(app, client, login):
    appointment_date = (date.today() + timedelta(days=45)).isoformat()
    _insert_appointment(
        app,
        appointment_date,
        "requested",
        username="staff_test",
    )
    login("client_test", "client-test-password")

    with app.app_context():
        appointment = db.get_db().execute(
            """
            SELECT id, status
            FROM appointments
            WHERE client_name = ? AND date = ? AND time = ?
            """,
            ("Booked Example", appointment_date, "10:00"),
        ).fetchone()

    response = client.post(
        f"/appointments/{appointment['id']}/cancel",
        follow_redirects=False,
    )

    with app.app_context():
        unchanged_appointment = db.get_db().execute(
            "SELECT status FROM appointments WHERE id = ?",
            (appointment["id"],),
        ).fetchone()

    assert response.status_code == 404
    assert unchanged_appointment["status"] == "requested"


def test_completed_appointment_cannot_be_canceled(app, client, login):
    login("client_test", "client-test-password")
    appointment_date = (date.today() + timedelta(days=45)).isoformat()
    _insert_appointment(app, appointment_date, "completed")

    with app.app_context():
        appointment = db.get_db().execute(
            """
            SELECT id, status
            FROM appointments
            WHERE client_name = ? AND date = ? AND time = ?
            """,
            ("Booked Example", appointment_date, "10:00"),
        ).fetchone()

    appointments_response = client.get("/appointments")
    assert appointments_response.status_code == 200
    assert (
        f'action="/appointments/{appointment["id"]}/cancel"'.encode()
        not in appointments_response.data
    )

    response = client.post(
        f"/appointments/{appointment['id']}/cancel",
        follow_redirects=True,
    )

    with app.app_context():
        unchanged_appointment = db.get_db().execute(
            "SELECT status FROM appointments WHERE id = ?",
            (appointment["id"],),
        ).fetchone()

    assert response.status_code == 200
    assert b"can no longer be canceled" in response.data
    assert unchanged_appointment["status"] == "completed"


def test_logged_out_user_cannot_cancel_appointment(app, client):
    appointment_date = (date.today() + timedelta(days=45)).isoformat()
    _insert_appointment(app, appointment_date, "requested")

    with app.app_context():
        appointment = db.get_db().execute(
            """
            SELECT id, status
            FROM appointments
            WHERE client_name = ? AND date = ? AND time = ?
            """,
            ("Booked Example", appointment_date, "10:00"),
        ).fetchone()

    response = client.post(
        f"/appointments/{appointment['id']}/cancel",
        follow_redirects=False,
    )

    with app.app_context():
        unchanged_appointment = db.get_db().execute(
            "SELECT status FROM appointments WHERE id = ?",
            (appointment["id"],),
        ).fetchone()

    assert response.status_code == 302
    assert response.headers["Location"] == "/login"
    assert unchanged_appointment["status"] == "requested"


def test_registration_rejects_whitespace_only_password(app, client):
    response = client.post(
        "/register",
        data={"username": "spaces_only_test", "password": "        "},
        follow_redirects=False,
    )

    with app.app_context():
        registered_user = db.get_db().execute(
            "SELECT id FROM users WHERE username = ?",
            ("spaces_only_test",),
        ).fetchone()

    assert response.status_code == 200
    assert b"Password cannot consist only of whitespace." in response.data
    assert registered_user is None


def test_registration_preserves_spaces_in_nonblank_password(app, client, login):
    password = "  valid-password  "
    response = client.post(
        "/register",
        data={"username": "spaced_password_test", "password": password},
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/services"

    login_response = login("spaced_password_test", password)

    assert login_response.status_code == 302
    assert login_response.headers["Location"] == "/"
