from datetime import datetime
import os
import re
import sqlite3

import click
from flask import current_app, g
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash


ROLE_CHECK = re.compile(
    r"CHECK\s*\(\s*role\s+IN\s*\(\s*'client'\s*,\s*'staff'\s*\)\s*\)",
    re.IGNORECASE,
)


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


def _create_database_backup(connection, database_path):
    timestamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    backup_path = f"{database_path}.backup-{timestamp}"
    descriptor = os.open(
        backup_path,
        os.O_CREAT | os.O_EXCL | os.O_RDWR,
        0o600,
    )
    os.close(descriptor)

    try:
        backup_connection = sqlite3.connect(backup_path)
        try:
            connection.backup(backup_connection)
        finally:
            backup_connection.close()
    except BaseException:
        os.remove(backup_path)
        raise

    return backup_path


@click.command("migrate-user-role-check")
@with_appcontext
def migrate_user_role_check_command():
    connection = get_db()
    if connection.in_transaction:
        raise click.ClickException(
            "Cannot migrate users while a database transaction is active."
        )

    user_table = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if user_table is None:
        raise click.ClickException("The users table does not exist.")

    invalid_users = connection.execute(
        """
        SELECT id FROM users
        WHERE role IS NULL OR role NOT IN ('client', 'staff')
        ORDER BY id
        """
    ).fetchall()
    if invalid_users:
        invalid_ids = ", ".join(str(row["id"]) for row in invalid_users)
        raise click.ClickException(
            "Unsupported roles exist for users.id: "
            f"{invalid_ids}. No migration was performed."
        )

    if ROLE_CHECK.search(user_table["sql"]):
        click.echo("The users.role CHECK constraint is already present; no migration was needed.")
        return

    migration_table = "users__role_check_migration"
    if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE name = ?",
        (migration_table,),
    ).fetchone():
        raise click.ClickException(
            f"The temporary table '{migration_table}' already exists."
        )

    data_version = connection.execute("PRAGMA data_version").fetchone()[0]
    database_path = current_app.config["DATABASE"]
    try:
        backup_path = _create_database_backup(connection, database_path)
    except (OSError, sqlite3.Error) as error:
        raise click.ClickException(f"Could not create a database backup: {error}") from error

    foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("PRAGMA data_version").fetchone()[0] != data_version:
            raise click.ClickException(
                "The database changed while the backup was being created. "
                f"No migration was applied; backup retained at {backup_path}. "
                "Run the command again."
            )

        invalid_users = connection.execute(
            """
            SELECT id FROM users
            WHERE role IS NULL OR role NOT IN ('client', 'staff')
            ORDER BY id
            """
        ).fetchall()
        if invalid_users:
            invalid_ids = ", ".join(str(row["id"]) for row in invalid_users)
            raise click.ClickException(
                "Unsupported roles appeared during migration for users.id: "
                f"{invalid_ids}. No migration was performed; "
                f"backup retained at {backup_path}."
            )

        old_sequence = connection.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'users'"
        ).fetchone()
        connection.execute(
            """
            CREATE TABLE users__role_check_migration (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'client'
                    CHECK (role IN ('client', 'staff'))
            )
            """
        )
        connection.execute(
            """
            INSERT INTO users__role_check_migration
                (id, username, password_hash, role)
            SELECT id, username, password_hash, role
            FROM users
            """
        )
        connection.execute("DROP TABLE users")
        connection.execute(
            "ALTER TABLE users__role_check_migration RENAME TO users"
        )

        if old_sequence is not None:
            current_sequence = connection.execute(
                "SELECT seq FROM sqlite_sequence WHERE name = 'users'"
            ).fetchone()
            sequence_value = max(
                old_sequence["seq"],
                current_sequence["seq"] if current_sequence is not None else 0,
            )
            if current_sequence is None:
                connection.execute(
                    "INSERT INTO sqlite_sequence (name, seq) VALUES ('users', ?)",
                    (sequence_value,),
                )
            else:
                connection.execute(
                    "UPDATE sqlite_sequence SET seq = ? WHERE name = 'users'",
                    (sequence_value,),
                )

        foreign_key_violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
        if foreign_key_violations:
            raise sqlite3.IntegrityError(
                f"foreign_key_check failed: {foreign_key_violations!r}"
            )

        integrity_results = connection.execute(
            "PRAGMA integrity_check"
        ).fetchall()
        if (
            len(integrity_results) != 1
            or integrity_results[0][0] != "ok"
        ):
            raise sqlite3.DatabaseError(
                f"integrity_check failed: {integrity_results!r}"
            )
        connection.commit()
    except BaseException as error:
        if connection.in_transaction:
            connection.rollback()
        if isinstance(error, sqlite3.Error):
            raise click.ClickException(
                "Migration failed and was rolled back. "
                f"Backup retained at {backup_path}. Details: {error}"
            ) from error
        raise
    finally:
        connection.execute(f"PRAGMA foreign_keys = {foreign_keys}")

    click.echo(f"Migration complete. Backup created at {backup_path}")
    click.echo("foreign_key_check: ok; integrity_check: ok.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(create_staff_command)
    app.cli.add_command(migrate_user_role_check_command)
