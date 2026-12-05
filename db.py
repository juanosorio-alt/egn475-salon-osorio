import sqlite3

import click
from flask import current_app, g
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")

    return g.db


def close_db(e=None):
    db = g.pop("db", None)

    if db is not None:
        db.close()


def init_db():
    with current_app.open_resource("schema.sql") as schema_file:
        get_db().executescript(schema_file.read().decode("utf-8"))


@click.command("init-db")
@with_appcontext
def init_db_command():
    while True:
        password = click.prompt(
            "Initial staff password",
            hide_input=True,
            confirmation_prompt=True,
        )
        if len(password) >= 8:
            break
        click.echo("Password must be at least 8 characters.", err=True)

    init_db()
    get_db().execute(
        "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
        ("staff", generate_password_hash(password, method="scrypt"), "staff"),
    )
    get_db().commit()
    click.echo("Initialized the database.")


@click.command("create-staff")
@with_appcontext
def create_staff_command():
    while True:
        username = click.prompt("Staff username").strip()
        if username:
            break
        click.echo("Username cannot be empty.", err=True)

    while True:
        password = click.prompt(
            "Staff password",
            hide_input=True,
            confirmation_prompt=True,
        )
        if len(password) >= 8:
            break
        click.echo("Password must be at least 8 characters.", err=True)

    connection = get_db()
    try:
        connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, generate_password_hash(password, method="scrypt"), "staff"),
        )
    except sqlite3.IntegrityError:
        connection.rollback()
        click.echo(
            "That username already exists. No account was changed.",
            err=True,
        )
    else:
        connection.commit()
        click.echo(f"Created staff account '{username}'.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(create_staff_command)
