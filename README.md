# Bella Vista Salon — EGN475 Assignment 8.1

Bella Vista Salon is a Coral Gables salon appointment booker where clients can
browse services and request appointments while staff manage appointment
statuses.

- **Project option:** Option B — Appointment booker
- **Target users:** Salon clients and salon staff
- **Live application:** <https://juanosorio.pythonanywhere.com>

## Implemented features

- Public service catalog with descriptions, prices, durations, and service
  detail pages.
- Client registration, login, and logout.
- Appointment requests for a selected service, date, and time, with an
  optional note. The app rejects past dates, times outside 09:00–17:30, and a
  time slot already occupied by a requested or confirmed appointment.
- A **My Appointments** page for signed-in clients, including cancellation of
  requested or confirmed appointments.
- A staff-only calendar with actions to confirm or cancel a request, and to
  complete or cancel a confirmed appointment.
- Staff-only service administration to add, edit, deactivate, or delete
  services.
- A responsive layout; appointment tables can be scrolled horizontally on
  narrow screens.

## Screenshots

### Services

![Services](screenshots/services.png)

### Booking form — phone screenshot

![Booking form — phone screenshot](screenshots/booking-form.png)

### My Appointments

![My Appointments](screenshots/my-appointments.png)

### Staff Calendar with status buttons

![Staff Calendar with status buttons](screenshots/staff-calendar.png)

## Run locally

From a terminal, clone the repository and install its pinned dependencies:

```bash
git clone https://github.com/juanosorio-alt/egn475-salon-osorio.git
cd egn475-salon-osorio
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Initialize a **fresh** database and start the development server:

```bash
python -m flask --app app init-db
python -m flask --app app run --debug
```

Open <http://127.0.0.1:5000>. The local app uses a development-only fallback
for `SECRET_KEY`; configure a private environment value for deployment.

### Database warning

`init-db` is for a fresh database only. It applies `schema.sql`, which drops
and recreates the `appointments`, `services`, and `users` tables before
inserting sample services and appointments. It also prompts for a password
and creates the initial `staff` account. Running it against an existing
database deletes its data.

There is no separate seed command: the sample catalog and appointments are
inserted by `init-db`.

## Demo accounts

Replace the placeholders below locally with **demo-only** passwords. Do not
use personal or production passwords, and do not commit real credentials.

| Account | Username | Password |
| --- | --- | --- |
| Client | `clientdemo` | `12345678` |
| Staff | `staff` | `12345678` |

`init-db` creates the `staff` account and asks you to choose its password.
It does not create `clientdemo`; register that client account from the
application's **Register** page using your demo-only password.

## How Copilot was used

GitHub Copilot was used as a development assistant to inspect the Flask
application, support debugging and deployment preparation, and review test
results. Suggestions and documented behavior were checked against the
project's code and tests.

## Known limitations and next steps

- Booking currently collects a client name and optional note, but not phone
  or email contact details.
- Scheduling checks the submitted date and time and prevents duplicate
  requested/confirmed start times. It does not enforce a booking window or
  business days, or check overlaps using each service's duration. A next step
  is to implement and test the salon's full availability rules.
- Appointment tables require horizontal scrolling on phones. A future
  improvement could present each appointment as a compact mobile card.
- There are no online payments, automated email/SMS notifications, or
  stylist assignment.
- The requested application screenshots still need to be captured and added.

## PythonAnywhere deployment overview

- Create the PythonAnywhere web app with **Python 3.12** and configure its
  virtualenv to use Python 3.12. Install the packages from
  `requirements.txt` in that environment.
- In the WSGI configuration, add the project directory to Python's import
  path and expose the Flask app as `application` (import `app` from the
  project's `app.py`).
- Set `SECRET_KEY` privately in the server-side WSGI/environment configuration
  before importing the app. Never put the deployment secret in this README or
  commit it to the repository.
- The default SQLite database is an absolute path inside `app.instance_path`
  (`salon.sqlite`); the app creates the instance directory if needed. Ensure
  the PythonAnywhere app can write to it, and initialize it only when the
  server database is fresh. `init-db` deletes existing database data.
- In the PythonAnywhere **Static files** configuration, map URL
  `/static/` to the project's `static/` directory.
- Reload the web app after changing its WSGI configuration or deploying code.
