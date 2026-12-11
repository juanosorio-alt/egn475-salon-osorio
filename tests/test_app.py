from datetime import date, timedelta

import db


def test_home_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200


def test_services_page_shows_heading_and_seeded_service(client):
    response = client.get("/services")

    assert response.status_code == 200
    assert b"<h1>Services</h1>" in response.data
    assert b"Haircut" in response.data


def test_client_booking_is_saved_for_authenticated_client(app, client, login):
    login("client_test", "client-test-password")
    appointment_date = (date.today() + timedelta(days=30)).isoformat()
    client.post(
        "/book",
        data={
            "client_name": "Taylor Example",
            "service_id": "1",
            "date": appointment_date,
            "time": "10:30",
            "notes": "Fictional test appointment",
        },
    )

    with app.app_context():
        appointment = db.get_db().execute(
            """
            SELECT user_id, service_id, client_name, date, time, notes, status
            FROM appointments
            WHERE client_name = ?
            """,
            ("Taylor Example",),
        ).fetchone()
        client_user = db.get_db().execute(
            "SELECT id FROM users WHERE username = ?",
            ("client_test",),
        ).fetchone()

    assert appointment is not None
    assert appointment["user_id"] == client_user["id"]
    assert appointment["service_id"] == 1
    assert appointment["client_name"] == "Taylor Example"
    assert appointment["date"] == appointment_date
    assert appointment["time"] == "10:30"
    assert appointment["notes"] == "Fictional test appointment"
    assert appointment["status"] == "requested"


def test_successful_booking_redirects_to_appointments(client, login):
    login("client_test", "client-test-password")
    response = client.post(
        "/book",
        data={
            "client_name": "Jordan Sample",
            "service_id": "1",
            "date": (date.today() + timedelta(days=31)).isoformat(),
            "time": "11:00",
            "notes": "Redirect test appointment",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/appointments"


def test_staff_calendar_shows_heading(client, login):
    login("staff_test", "staff-test-password")
    response = client.get("/calendar")

    assert response.status_code == 200
    assert b"<h1>Staff Calendar</h1>" in response.data

# EDGE CASE (mine): a client must not access the staff calendar.
def test_client_cannot_open_staff_calendar(client, login):
    login("client_test", "client-test-password")
    response = client.get("/calendar")

    assert response.status_code == 403

# EDGE CASE (mine): whitespace-only names must not create appointments.
def test_booking_rejects_whitespace_name(app, client, login):
    login("client_test", "client-test-password")

    with app.app_context():
        connection = db.get_db()
        user_id = connection.execute(
            "SELECT id FROM users WHERE username = ?",
            ("client_test",),
        ).fetchone()["id"]
        count_before = connection.execute(
            "SELECT COUNT(*) FROM appointments WHERE user_id = ?",
            (user_id,),
        ).fetchone()[0]

    response = client.post(
        "/book",
        data={
            "client_name": "   ",
            "service_id": "1",
            "date": (date.today() + timedelta(days=30)).isoformat(),
            "time": "10:30",
            "notes": "Whitespace name test",
        },
    )

    assert response.status_code == 200
    assert b"Client name is required." in response.data

    with app.app_context():
        count_after = db.get_db().execute(
            "SELECT COUNT(*) FROM appointments WHERE user_id = ?",
            (user_id,),
        ).fetchone()[0]

    assert count_after == count_before

# EDGE CASE (mine): past dates must not create appointments.
def test_booking_rejects_past_date(app, client, login):
    login("client_test", "client-test-password")

    with app.app_context():
        count_before = db.get_db().execute(
            "SELECT COUNT(*) FROM appointments"
        ).fetchone()[0]

    response = client.post(
        "/book",
        data={
            "client_name": "Past Date Example",
            "service_id": "1",
            "date": (date.today() - timedelta(days=1)).isoformat(),
            "time": "10:30",
            "notes": "Past date test",
        },
    )

    assert response.status_code == 200
    assert b"Appointment date cannot be in the past." in response.data

    with app.app_context():
        count_after = db.get_db().execute(
            "SELECT COUNT(*) FROM appointments"
        ).fetchone()[0]

    assert count_after == count_before


# EDGE CASE (mine): logged-out visitors must not create appointments.
def test_logged_out_user_cannot_book(app, client):
    with app.app_context():
        count_before = db.get_db().execute(
            "SELECT COUNT(*) FROM appointments"
        ).fetchone()[0]

    response = client.post(
        "/book",
        data={
            "client_name": "Logged Out Example",
            "service_id": "1",
            "date": (date.today() + timedelta(days=30)).isoformat(),
            "time": "10:30",
            "notes": "Logged-out booking test",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].split("?")[0] == "/login"

    with app.app_context():
        count_after = db.get_db().execute(
            "SELECT COUNT(*) FROM appointments"
        ).fetchone()[0]

    assert count_after == count_before