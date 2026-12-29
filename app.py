"""Local web app to track computers and their maintenance history."""

import secrets
import sqlite3
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, abort, current_app, flash, g, redirect, render_template, request, url_for

BASE_DIR = Path(__file__).resolve().parent

DEVICE_TYPES = {"LT": "Laptop (LT)", "DT": "Desktop (DT)"}
LOCATIONS = {
    "warehouse": "Almacén",
    "office": "Oficinas",
    "production": "Producción",
    "user": "Usuario",
}
STATUSES = {
    "deployed": "Desplegada",
    "stored": "Guardada",
    "maintenance": "Mantenimiento",
    "on_loan": "En préstamo",
}
WARRANTY_WARNING_DAYS = 30

MAINTENANCE_QUERY = """
    SELECT m.*, c.hostname,
           (SELECT group_concat(tag) FROM maintenance_tags WHERE maintenance_id = m.id) AS tags
    FROM maintenance_records m
    JOIN computers c ON c.id = m.computer_id
"""


# --- Database ---------------------------------------------------------------


def fold(text):
    """Lowercase and strip accents, so 'fisica' finds 'Física'."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def connect(database):
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.create_function("fold", 1, fold, deterministic=True)
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def distinct_values(table, column):
    # table and column are always literals from this file, never user input.
    rows = get_db().execute(f"SELECT {column} FROM {table} GROUP BY {column} ORDER BY {column}")
    return [row[0] for row in rows]


def get_or_404(query, record_id):
    row = get_db().execute(query, (record_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def get_computer(computer_id):
    return get_or_404("SELECT * FROM computers WHERE id = ?", computer_id)


def get_maintenance(maintenance_id):
    return get_or_404(f"{MAINTENANCE_QUERY} WHERE m.id = ?", maintenance_id)


# --- Form validation --------------------------------------------------------


def read_form(*fields):
    return {field: request.form.get(field, "").strip() for field in fields}


def require(values, errors, *fields):
    for field in fields:
        if not values[field]:
            errors[field] = "Este campo es obligatorio."


def parse_date(values, errors, field):
    if values[field]:
        try:
            values[field] = date.fromisoformat(values[field]).isoformat()
        except ValueError:
            errors[field] = "Fecha no válida."


def parse_tags(text):
    tags = (" ".join(tag.split()).lower() for tag in text.split(","))
    return sorted({tag for tag in tags if tag})


def read_computer_form():
    values = read_form(
        "hostname", "service_tag", "site", "device_type", "model", "model_number", "location",
        "production_line", "assigned_user", "status", "warranty_end",
    )
    errors = {}
    values["service_tag"] = values["service_tag"].upper()
    if values["location"] != "production":
        values["production_line"] = ""
    if values["location"] != "user":
        values["assigned_user"] = ""

    require(values, errors, "hostname", "service_tag", "model", "model_number", "site")
    if values["location"] == "user":
        require(values, errors, "assigned_user")
    for field, choices in (
        ("device_type", DEVICE_TYPES), ("location", LOCATIONS), ("status", STATUSES),
    ):
        if values[field] not in choices:
            errors[field] = "Selecciona una opción."
    parse_date(values, errors, "warranty_end")
    return values, errors


def read_maintenance_form():
    values = read_form("hostname", "date", "agent", "activity", "tags")
    errors = {}
    require(values, errors, "hostname", "date", "agent", "activity")
    parse_date(values, errors, "date")
    if "date" not in errors and values["date"] > date.today().isoformat():
        errors["date"] = "La fecha no puede ser futura."

    computer_id = None
    if values["hostname"]:
        computer = get_db().execute(
            "SELECT id FROM computers WHERE hostname = ?", (values["hostname"],)
        ).fetchone()
        if computer:
            computer_id = computer["id"]
        else:
            errors["hostname"] = "No existe un equipo con ese hostname."
    return values, errors, computer_id


# --- Saving -----------------------------------------------------------------


def save_computer(values, errors, computer_id=None):
    """Insert or update a computer. Returns its id, or None after adding to errors."""
    params = {key: value or None for key, value in values.items()}
    params["id"] = computer_id
    if computer_id is None:
        query = """
            INSERT INTO computers (hostname, service_tag, site, device_type, model, model_number,
                                   location, production_line, assigned_user, status, warranty_end)
            VALUES (:hostname, :service_tag, :site, :device_type, :model, :model_number,
                    :location, :production_line, :assigned_user, :status, :warranty_end)
        """
    else:
        query = """
            UPDATE computers
            SET hostname = :hostname, service_tag = :service_tag, site = :site,
                device_type = :device_type, model = :model,
                model_number = :model_number, location = :location,
                production_line = :production_line, assigned_user = :assigned_user,
                status = :status, warranty_end = :warranty_end
            WHERE id = :id
        """
    try:
        with get_db() as db:
            cursor = db.execute(query, params)
    except sqlite3.IntegrityError as error:
        for field in ("hostname", "service_tag"):
            if f"computers.{field}" in str(error):
                errors[field] = "Ya existe un equipo con este valor."
                return None
        raise
    return computer_id or cursor.lastrowid


def save_maintenance(values, computer_id, maintenance_id=None):
    params = (computer_id, values["date"], values["agent"], values["activity"])
    with get_db() as db:
        if maintenance_id is None:
            maintenance_id = db.execute(
                "INSERT INTO maintenance_records (computer_id, date, agent, activity)"
                " VALUES (?, ?, ?, ?)",
                params,
            ).lastrowid
        else:
            db.execute(
                "UPDATE maintenance_records"
                " SET computer_id = ?, date = ?, agent = ?, activity = ? WHERE id = ?",
                (*params, maintenance_id),
            )
            db.execute("DELETE FROM maintenance_tags WHERE maintenance_id = ?", (maintenance_id,))
        db.executemany(
            "INSERT INTO maintenance_tags (maintenance_id, tag) VALUES (?, ?)",
            [(maintenance_id, tag) for tag in parse_tags(values["tags"])],
        )


# --- App --------------------------------------------------------------------


def create_app(database=BASE_DIR / "inventory.db"):
    app = Flask(__name__)
    # The session only carries one-time notices, so a key per run is enough.
    app.config.update(DATABASE=str(database), SECRET_KEY=secrets.token_hex())

    conn = connect(app.config["DATABASE"])
    conn.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
    conn.close()

    @app.teardown_appcontext
    def close_db(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.before_request
    def block_cross_site_writes():
        # The app has no login, so stop other websites from posting to localhost.
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403)

    @app.context_processor
    def template_globals():
        return {
            "DEVICE_TYPES": DEVICE_TYPES,
            "LOCATIONS": LOCATIONS,
            "STATUSES": STATUSES,
            "today": date.today().isoformat(),
        }

    @app.template_filter("display_date")
    def display_date(value):
        return date.fromisoformat(value).strftime("%d/%m/%Y") if value else "—"

    @app.template_filter("warranty_state")
    def warranty_state(value):
        if not value:
            return "unknown"
        end = date.fromisoformat(value)
        if end < date.today():
            return "expired"
        if end <= date.today() + timedelta(days=WARRANTY_WARNING_DAYS):
            return "expiring"
        return "active"

    # Computers

    @app.get("/")
    def computer_list():
        filters = {
            key: request.args.get(key, "").strip()
            for key in ("q", "site", "device_type", "location", "status")
        }
        conditions, params = [], []
        if filters["q"]:
            conditions.append(
                "instr(fold(hostname || char(10) || service_tag || char(10) ||"
                " model || char(10) || model_number || char(10) ||"
                " ifnull(production_line, '') || char(10) || ifnull(assigned_user, '')), ?)"
            )
            params.append(fold(filters["q"]))
        for column in ("site", "device_type", "location", "status"):
            if filters[column]:
                conditions.append(f"{column} = ?")
                params.append(filters[column])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        db = get_db()
        computers = db.execute(
            f"""
            SELECT computers.*,
                   (SELECT max(date) FROM maintenance_records
                    WHERE computer_id = computers.id) AS last_maintenance
            FROM computers {where} ORDER BY hostname
            """,
            params,
        ).fetchall()
        counts = dict(
            db.execute("SELECT status, count(*) FROM computers GROUP BY status").fetchall()
        )
        return render_template(
            "computer_list.html", computers=computers, counts=counts, filters=filters,
            sites=distinct_values("computers", "site"),
        )

    @app.route("/computers/new", methods=["GET", "POST"])
    def computer_new():
        values, errors = {}, {}
        if request.method == "POST":
            values, errors = read_computer_form()
            computer_id = None if errors else save_computer(values, errors)
            if computer_id:
                flash("Equipo registrado.")
                return redirect(url_for("computer_detail", computer_id=computer_id))
        return render_template(
            "computer_form.html", computer=None, values=values, errors=errors,
            sites=distinct_values("computers", "site"),
        ), 400 if errors else 200

    @app.get("/computers/<int:computer_id>")
    def computer_detail(computer_id):
        computer = get_computer(computer_id)
        records = get_db().execute(
            f"{MAINTENANCE_QUERY} WHERE m.computer_id = ? ORDER BY m.date DESC, m.id DESC",
            (computer_id,),
        ).fetchall()
        return render_template("computer_detail.html", computer=computer, records=records)

    @app.route("/computers/<int:computer_id>/edit", methods=["GET", "POST"])
    def computer_edit(computer_id):
        computer = get_computer(computer_id)
        values, errors = dict(computer), {}
        if request.method == "POST":
            values, errors = read_computer_form()
            if not errors and save_computer(values, errors, computer_id):
                flash("Cambios guardados.")
                return redirect(url_for("computer_detail", computer_id=computer_id))
        return render_template(
            "computer_form.html", computer=computer, values=values, errors=errors,
            sites=distinct_values("computers", "site"),
        ), 400 if errors else 200

    @app.post("/computers/<int:computer_id>/delete")
    def computer_delete(computer_id):
        computer = get_computer(computer_id)
        try:
            with get_db() as db:
                db.execute("DELETE FROM computers WHERE id = ?", (computer_id,))
        except sqlite3.IntegrityError:
            flash("No se puede eliminar: el equipo tiene mantenimientos registrados.", "error")
            return redirect(url_for("computer_detail", computer_id=computer_id))
        flash(f"Equipo {computer['hostname']} eliminado.")
        return redirect(url_for("computer_list"))

    # Maintenance

    @app.get("/maintenance")
    def maintenance_list():
        filters = {
            key: request.args.get(key, "").strip()
            for key in ("q", "agent", "tag", "date_from", "date_to")
        }
        conditions, params = [], []
        if filters["q"]:
            conditions.append("instr(fold(c.hostname || char(10) || m.activity), ?)")
            params.append(fold(filters["q"]))
        for key, condition in (
            ("agent", "m.agent = ?"),
            ("tag", "m.id IN (SELECT maintenance_id FROM maintenance_tags WHERE tag = ?)"),
            ("date_from", "m.date >= ?"),
            ("date_to", "m.date <= ?"),
        ):
            if filters[key]:
                conditions.append(condition)
                params.append(filters[key])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        records = get_db().execute(
            f"{MAINTENANCE_QUERY} {where} ORDER BY m.date DESC, m.id DESC", params
        ).fetchall()
        return render_template(
            "maintenance_list.html", records=records, filters=filters,
            agents=distinct_values("maintenance_records", "agent"),
            tags=distinct_values("maintenance_tags", "tag"),
        )

    def render_maintenance_form(record, values, errors):
        return render_template(
            "maintenance_form.html", record=record, values=values, errors=errors,
            hostnames=distinct_values("computers", "hostname"),
            agents=distinct_values("maintenance_records", "agent"),
            tags=distinct_values("maintenance_tags", "tag"),
        ), 400 if errors else 200

    @app.route("/maintenance/new", methods=["GET", "POST"])
    def maintenance_new():
        values = {
            "hostname": request.args.get("hostname", ""),
            "date": date.today().isoformat(),
        }
        errors = {}
        if request.method == "POST":
            values, errors, computer_id = read_maintenance_form()
            if not errors:
                save_maintenance(values, computer_id)
                flash("Mantenimiento registrado.")
                return redirect(url_for("computer_detail", computer_id=computer_id))
        return render_maintenance_form(None, values, errors)

    @app.route("/maintenance/<int:maintenance_id>/edit", methods=["GET", "POST"])
    def maintenance_edit(maintenance_id):
        record = get_maintenance(maintenance_id)
        values = {**record, "tags": ", ".join(parse_tags(record["tags"] or ""))}
        errors = {}
        if request.method == "POST":
            values, errors, computer_id = read_maintenance_form()
            if not errors:
                save_maintenance(values, computer_id, maintenance_id)
                flash("Cambios guardados.")
                return redirect(url_for("computer_detail", computer_id=computer_id))
        return render_maintenance_form(record, values, errors)

    @app.post("/maintenance/<int:maintenance_id>/delete")
    def maintenance_delete(maintenance_id):
        record = get_maintenance(maintenance_id)
        with get_db() as db:
            db.execute("DELETE FROM maintenance_records WHERE id = ?", (maintenance_id,))
        flash("Mantenimiento eliminado.")
        return redirect(url_for("computer_detail", computer_id=record["computer_id"]))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000)
