import csv
import io
import os
import re
import sqlite3
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "instance", "expenses.db"))
USD_TO_INR = Decimal(os.environ.get("USD_TO_INR", "83"))
MONEY = Decimal("0.01")

CANONICAL_PEOPLE = {
    "aisha": "Aisha",
    "rohan": "Rohan",
    "priya": "Priya",
    "priya s": "Priya",
    "meera": "Meera",
    "dev": "Dev",
    "sam": "Sam",
    "dev's friend kabir": "Kabir",
    "kabir": "Kabir",
}

INITIAL_MEMBERSHIPS = {
    "Aisha": ("2026-02-01", None),
    "Rohan": ("2026-02-01", None),
    "Priya": ("2026-02-01", None),
    "Meera": ("2026-02-01", "2026-03-29"),
    "Sam": ("2026-04-10", None),
    "Dev": ("2026-02-08", "2026-03-14"),
    "Kabir": ("2026-03-11", "2026-03-11"),
}


app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")


def money(value):
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def money_str(value):
    return f"{money(value):,.2f}"


app.jinja_env.filters["money"] = money_str


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                base_currency TEXT NOT NULL DEFAULT 'INR'
            );
            CREATE TABLE IF NOT EXISTS people (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memberships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                person_id INTEGER NOT NULL REFERENCES people(id) ON DELETE CASCADE,
                joined_on TEXT NOT NULL,
                left_on TEXT,
                UNIQUE(group_id, person_id, joined_on)
            );
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                expense_date TEXT NOT NULL,
                description TEXT NOT NULL,
                payer_id INTEGER NOT NULL REFERENCES people(id),
                amount_original TEXT NOT NULL,
                currency TEXT NOT NULL,
                amount_inr TEXT NOT NULL,
                split_type TEXT NOT NULL,
                source_row INTEGER,
                status TEXT NOT NULL DEFAULT 'accepted',
                notes TEXT
            );
            CREATE TABLE IF NOT EXISTS expense_splits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
                person_id INTEGER NOT NULL REFERENCES people(id),
                share_amount_inr TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                paid_on TEXT NOT NULL,
                from_person_id INTEGER NOT NULL REFERENCES people(id),
                to_person_id INTEGER NOT NULL REFERENCES people(id),
                amount_inr TEXT NOT NULL,
                source_row INTEGER,
                notes TEXT
            );
            CREATE TABLE IF NOT EXISTS import_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                filename TEXT NOT NULL,
                rows_seen INTEGER NOT NULL,
                expenses_created INTEGER NOT NULL,
                payments_created INTEGER NOT NULL,
                anomalies_count INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS import_anomalies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id INTEGER NOT NULL REFERENCES import_reports(id) ON DELETE CASCADE,
                row_number INTEGER,
                severity TEXT NOT NULL,
                code TEXT NOT NULL,
                message TEXT NOT NULL,
                action TEXT NOT NULL
            );
            """
        )
        if not conn.execute("SELECT 1 FROM users").fetchone():
            conn.execute(
                "INSERT INTO users(email, password_hash) VALUES (?, ?)",
                ("demo@example.com", generate_password_hash("password")),
            )
        if not conn.execute("SELECT 1 FROM groups").fetchone():
            gid = conn.execute(
                "INSERT INTO groups(name, base_currency) VALUES (?, ?)",
                ("Flatmates", "INR"),
            ).lastrowid
            for name, (joined, left) in INITIAL_MEMBERSHIPS.items():
                pid = get_or_create_person(conn, name)
                conn.execute(
                    "INSERT INTO memberships(group_id, person_id, joined_on, left_on) VALUES (?, ?, ?, ?)",
                    (gid, pid, joined, left),
                )


def get_or_create_person(conn, name):
    row = conn.execute("SELECT id FROM people WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    return conn.execute("INSERT INTO people(name) VALUES (?)", (name,)).lastrowid


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)

    return wrapped


def canonical_name(raw):
    cleaned = " ".join((raw or "").strip().split())
    key = cleaned.lower()
    return CANONICAL_PEOPLE.get(key, cleaned), cleaned != CANONICAL_PEOPLE.get(key, cleaned)


def parse_date(raw):
    value = (raw or "").strip()
    slash_match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", value)
    if slash_match:
        first, second, year = map(int, slash_match.groups())
        parsed = date(year, second, first)
        return parsed, first <= 12 and second <= 12
    formats = [
        ("%Y-%m-%d", False),
        ("%b %d", False),
    ]
    for fmt, ambiguous in formats:
        try:
            parsed = datetime.strptime(value, fmt)
            if fmt == "%b %d":
                parsed = parsed.replace(year=2026)
            return parsed.date(), ambiguous
        except ValueError:
            continue
    raise ValueError(f"Unsupported date format: {value}")


def parse_amount(raw):
    cleaned = (raw or "").strip().replace(",", "")
    if not cleaned:
        raise ValueError("Missing amount")
    amount = Decimal(cleaned)
    rounded = money(amount)
    return amount, rounded, amount != rounded


def split_people(raw):
    return [canonical_name(part)[0] for part in (raw or "").split(";") if part.strip()]


def parse_split_details(raw):
    details = {}
    for item in (raw or "").split(";"):
        item = item.strip()
        if not item:
            continue
        match = re.match(r"(.+?)\s+(-?\d+(?:\.\d+)?)%?$", item)
        if match:
            details[canonical_name(match.group(1))[0]] = Decimal(match.group(2))
    return details


def is_active(conn, group_id, person, on_date):
    row = conn.execute(
        """
        SELECT 1 FROM memberships m
        JOIN people p ON p.id = m.person_id
        WHERE m.group_id = ? AND p.name = ?
          AND date(m.joined_on) <= date(?)
          AND (m.left_on IS NULL OR date(m.left_on) >= date(?))
        """,
        (group_id, person, on_date.isoformat(), on_date.isoformat()),
    ).fetchone()
    return row is not None


def add_anomaly(anomalies, row_number, severity, code, message, action):
    anomalies.append(
        {
            "row_number": row_number,
            "severity": severity,
            "code": code,
            "message": message,
            "action": action,
        }
    )


def normalized_description(description):
    words = re.sub(r"[^a-z0-9 ]", " ", (description or "").lower()).split()
    stopwords = {"at", "the", "a", "an", "order"}
    aliases = {"thalassa": "dinner", "marina": "dinner", "bites": "dinner"}
    normalized = [aliases.get(w, w) for w in words if w not in stopwords]
    return " ".join(sorted(set(normalized)))


def calculate_splits(split_type, participants, details, amount_inr):
    if not participants:
        raise ValueError("No participants in split")
    if split_type == "equal":
        base = money(amount_inr / Decimal(len(participants)))
        shares = {name: base for name in participants}
    elif split_type == "share":
        total_units = sum(details.get(name, Decimal("0")) for name in participants)
        if total_units <= 0:
            raise ValueError("Share split needs positive units")
        shares = {
            name: money(amount_inr * details.get(name, Decimal("0")) / total_units)
            for name in participants
        }
    elif split_type == "percentage":
        total_pct = sum(details.get(name, Decimal("0")) for name in participants)
        if total_pct <= 0:
            raise ValueError("Percentage split needs positive percentages")
        shares = {
            name: money(amount_inr * details.get(name, Decimal("0")) / total_pct)
            for name in participants
        }
    elif split_type == "unequal":
        total = sum(details.get(name, Decimal("0")) for name in participants)
        if total <= 0:
            raise ValueError("Unequal split needs positive detail amounts")
        scale = amount_inr / total
        shares = {name: money(details.get(name, Decimal("0")) * scale) for name in participants}
    else:
        raise ValueError(f"Unsupported split type {split_type}")

    drift = money(amount_inr - sum(shares.values()))
    if drift:
        first = participants[0]
        shares[first] = money(shares[first] + drift)
    return shares


def insert_expense(conn, group_id, row_number, row, parsed_date, payer, amount_original, currency, amount_inr, split_type, participants, shares):
    payer_id = get_or_create_person(conn, payer)
    eid = conn.execute(
        """
        INSERT INTO expenses(group_id, expense_date, description, payer_id, amount_original, currency,
                             amount_inr, split_type, source_row, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            group_id,
            parsed_date.isoformat(),
            row["description"].strip(),
            payer_id,
            str(amount_original),
            currency,
            str(amount_inr),
            split_type,
            row_number,
            row.get("notes", ""),
        ),
    ).lastrowid
    for person, share in shares.items():
        pid = get_or_create_person(conn, person)
        conn.execute(
            "INSERT INTO expense_splits(expense_id, person_id, share_amount_inr) VALUES (?, ?, ?)",
            (eid, pid, str(share)),
        )


def insert_payment(conn, group_id, row_number, paid_on, from_person, to_person, amount, notes):
    from_id = get_or_create_person(conn, from_person)
    to_id = get_or_create_person(conn, to_person)
    conn.execute(
        """
        INSERT INTO payments(group_id, paid_on, from_person_id, to_person_id, amount_inr, source_row, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (group_id, paid_on.isoformat(), from_id, to_id, str(amount), row_number, notes),
    )


def import_csv(file_storage, group_id=1):
    text = file_storage.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    anomalies = []
    created_expenses = 0
    created_payments = 0
    seen = {}
    seen_signatures = {}

    with db() as conn:
        conn.execute("DELETE FROM expense_splits")
        conn.execute("DELETE FROM expenses")
        conn.execute("DELETE FROM payments")
        for index, row in enumerate(rows, start=2):
            try:
                parsed_date, ambiguous_date = parse_date(row.get("date"))
            except ValueError as exc:
                add_anomaly(anomalies, index, "error", "bad_date", str(exc), "Skipped row")
                continue
            if ambiguous_date:
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "ambiguous_date",
                    f"Date {row.get('date')} can be read more than one way.",
                    f"Parsed as {parsed_date.isoformat()} by policy.",
                )

            try:
                amount_original, amount_rounded, rounded = parse_amount(row.get("amount"))
            except ValueError as exc:
                add_anomaly(anomalies, index, "error", "bad_amount", str(exc), "Skipped row")
                continue
            if rounded:
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "rounded_amount",
                    f"Amount {row.get('amount')} has more than two decimals.",
                    f"Rounded half-up to {amount_rounded}.",
                )

            currency = (row.get("currency") or "").strip().upper()
            if not currency:
                currency = "INR"
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "missing_currency",
                    "Currency is blank.",
                    "Defaulted to INR.",
                )
            if currency == "USD":
                amount_inr = money(amount_rounded * USD_TO_INR)
                add_anomaly(
                    anomalies,
                    index,
                    "info",
                    "currency_conversion",
                    f"USD expense {amount_rounded} found.",
                    f"Converted using 1 USD = ₹{USD_TO_INR}.",
                )
            elif currency == "INR":
                amount_inr = amount_rounded
            else:
                add_anomaly(anomalies, index, "error", "unsupported_currency", currency, "Skipped row")
                continue

            payer_raw = row.get("paid_by")
            payer, payer_changed = canonical_name(payer_raw)
            if not payer:
                add_anomaly(
                    anomalies,
                    index,
                    "error",
                    "missing_payer",
                    "Paid by is blank.",
                    "Skipped row; user must choose payer manually.",
                )
                continue
            if payer_changed:
                add_anomaly(anomalies, index, "info", "payer_normalized", f"Payer {payer_raw!r}.", f"Normalized to {payer}.")

            split_type = (row.get("split_type") or "").strip().lower()
            participants = split_people(row.get("split_with"))
            details = parse_split_details(row.get("split_details"))
            notes = (row.get("notes") or "").lower()

            looks_like_payment = not split_type or "settlement" in notes or "paid" in row.get("description", "").lower()
            if looks_like_payment:
                if participants:
                    insert_payment(conn, group_id, index, parsed_date, payer, participants[0], abs(amount_inr), row.get("notes", ""))
                    created_payments += 1
                    add_anomaly(
                        anomalies,
                        index,
                        "warning",
                        "settlement_as_expense",
                        "Row appears to be a settlement/payment, not a shared expense.",
                        "Recorded in payments table and excluded from expense splitting.",
                    )
                else:
                    add_anomaly(anomalies, index, "error", "payment_missing_target", "Payment row has no receiver.", "Skipped row")
                continue

            if amount_rounded == 0:
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "zero_amount",
                    "Expense amount is zero.",
                    "Skipped row because it does not affect balances.",
                )
                continue
            if amount_rounded < 0:
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "negative_amount",
                    "Negative amount detected.",
                    "Handled as a refund that reduces the same participants' balances.",
                )

            for person in list(participants):
                if not is_active(conn, group_id, person, parsed_date):
                    add_anomaly(
                        anomalies,
                        index,
                        "warning",
                        "inactive_member_in_split",
                        f"{person} is not active on {parsed_date.isoformat()}.",
                        "Kept in split if named; imported data remains auditable.",
                    )

            if split_type == "equal" and details:
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "split_type_detail_conflict",
                    "split_type is equal but split_details were supplied.",
                    "Trusted split_type and ignored split_details.",
                )
            if split_type == "percentage":
                total_pct = sum(details.get(name, Decimal("0")) for name in participants)
                if total_pct != Decimal("100"):
                    add_anomaly(
                        anomalies,
                        index,
                        "warning",
                        "percentage_total_not_100",
                        f"Percentages total {total_pct} instead of 100.",
                        "Normalized percentages proportionally.",
                    )

            duplicate_key = (parsed_date.isoformat(), normalized_description(row.get("description")), tuple(sorted(participants)))
            exact_signature = (parsed_date.isoformat(), tuple(sorted(participants)), payer, amount_inr)
            if exact_signature in seen_signatures:
                previous = seen_signatures[exact_signature]
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "duplicate_exact",
                    f"Looks like duplicate of row {previous['row']}.",
                    "Skipped later duplicate.",
                )
                continue
            if duplicate_key in seen:
                previous = seen[duplicate_key]
                if previous["amount"] == amount_inr and previous["payer"] == payer:
                    add_anomaly(
                        anomalies,
                        index,
                        "warning",
                        "duplicate_exact",
                        f"Looks like duplicate of row {previous['row']}.",
                        "Skipped later duplicate.",
                    )
                    continue
                add_anomaly(
                    anomalies,
                    index,
                    "warning",
                    "possible_duplicate_conflict",
                    f"Similar to row {previous['row']} but amount or payer differs.",
                    "Imported both and flagged for user review.",
                )
            else:
                seen[duplicate_key] = {"row": index, "amount": amount_inr, "payer": payer}
                seen_signatures[exact_signature] = {"row": index, "amount": amount_inr, "payer": payer}

            try:
                shares = calculate_splits(split_type, participants, details, amount_inr)
            except ValueError as exc:
                add_anomaly(anomalies, index, "error", "bad_split", str(exc), "Skipped row")
                continue

            insert_expense(
                conn,
                group_id,
                index,
                row,
                parsed_date,
                payer,
                amount_original,
                currency,
                amount_inr,
                split_type,
                participants,
                shares,
            )
            created_expenses += 1

        report_id = conn.execute(
            """
            INSERT INTO import_reports(created_at, filename, rows_seen, expenses_created, payments_created, anomalies_count)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.utcnow().isoformat(timespec="seconds"),
                file_storage.filename,
                len(rows),
                created_expenses,
                created_payments,
                len(anomalies),
            ),
        ).lastrowid
        for item in anomalies:
            conn.execute(
                """
                INSERT INTO import_anomalies(report_id, row_number, severity, code, message, action)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (report_id, item["row_number"], item["severity"], item["code"], item["message"], item["action"]),
            )
    return report_id


def balance_rows(group_id=1):
    with db() as conn:
        people = [row["name"] for row in conn.execute("SELECT name FROM people ORDER BY name")]
        balances = defaultdict(Decimal)
        trace = defaultdict(list)
        for row in conn.execute(
            """
            SELECT e.id, e.expense_date, e.description, payer.name AS payer, e.amount_inr,
                   person.name AS participant, s.share_amount_inr
            FROM expenses e
            JOIN people payer ON payer.id = e.payer_id
            JOIN expense_splits s ON s.expense_id = e.id
            JOIN people person ON person.id = s.person_id
            WHERE e.group_id = ?
            ORDER BY e.expense_date, e.id
            """,
            (group_id,),
        ):
            share = Decimal(row["share_amount_inr"])
            if row["participant"] == row["payer"]:
                continue
            balances[row["participant"]] -= share
            balances[row["payer"]] += share
            trace[row["participant"]].append(dict(row))

        for row in conn.execute(
            """
            SELECT fp.name AS from_name, tp.name AS to_name, amount_inr, paid_on, notes
            FROM payments p
            JOIN people fp ON fp.id = p.from_person_id
            JOIN people tp ON tp.id = p.to_person_id
            WHERE p.group_id = ?
            """,
            (group_id,),
        ):
            amount = Decimal(row["amount_inr"])
            balances[row["from_name"]] += amount
            balances[row["to_name"]] -= amount

    return [{"name": name, "balance": money(balances[name])} for name in people], trace


def settlements(group_id=1):
    rows, _ = balance_rows(group_id)
    debtors = [[r["name"], -r["balance"]] for r in rows if r["balance"] < 0]
    creditors = [[r["name"], r["balance"]] for r in rows if r["balance"] > 0]
    debtors.sort(key=lambda x: x[1], reverse=True)
    creditors.sort(key=lambda x: x[1], reverse=True)
    plan = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        amount = money(min(debtors[i][1], creditors[j][1]))
        if amount:
            plan.append({"from": debtors[i][0], "to": creditors[j][0], "amount": amount})
        debtors[i][1] = money(debtors[i][1] - amount)
        creditors[j][1] = money(creditors[j][1] - amount)
        if debtors[i][1] == 0:
            i += 1
        if creditors[j][1] == 0:
            j += 1
    return plan


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        with db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    balances, _ = balance_rows()
    plan = settlements()
    with db() as conn:
        latest_report = conn.execute("SELECT * FROM import_reports ORDER BY id DESC LIMIT 1").fetchone()
        expenses = conn.execute(
            """
            SELECT e.*, p.name AS payer FROM expenses e
            JOIN people p ON p.id = e.payer_id
            ORDER BY e.expense_date DESC, e.id DESC LIMIT 12
            """
        ).fetchall()
    return render_template("dashboard.html", balances=balances, plan=plan, latest_report=latest_report, expenses=expenses)


@app.route("/import", methods=["GET", "POST"])
@login_required
def import_view():
    if request.method == "POST":
        uploaded = request.files.get("csv_file")
        if not uploaded or not uploaded.filename:
            flash("Choose a CSV file first.")
            return redirect(url_for("import_view"))
        report_id = import_csv(uploaded)
        return redirect(url_for("report", report_id=report_id))
    return render_template("import.html")


@app.route("/reports/<int:report_id>")
@login_required
def report(report_id):
    with db() as conn:
        report_row = conn.execute("SELECT * FROM import_reports WHERE id = ?", (report_id,)).fetchone()
        anomalies = conn.execute(
            "SELECT * FROM import_anomalies WHERE report_id = ? ORDER BY row_number, id", (report_id,)
        ).fetchall()
    return render_template("report.html", report=report_row, anomalies=anomalies)


@app.route("/trace/<name>")
@login_required
def trace(name):
    _, traces = balance_rows()
    return render_template("trace.html", name=name, rows=traces.get(name, []))


@app.route("/expenses", methods=["GET", "POST"])
@login_required
def expenses_view():
    with db() as conn:
        people = conn.execute("SELECT name FROM people ORDER BY name").fetchall()
        if request.method == "POST":
            paid_on = datetime.strptime(request.form["date"], "%Y-%m-%d").date()
            payer = request.form["payer"]
            participants = request.form.getlist("participants")
            amount = money(request.form["amount"])
            shares = calculate_splits("equal", participants, {}, amount)
            row = {
                "description": request.form["description"],
                "notes": "Manual entry",
            }
            insert_expense(conn, 1, None, row, paid_on, payer, amount, "INR", amount, "equal", participants, shares)
            flash("Expense added.")
            return redirect(url_for("expenses_view"))
        expenses = conn.execute(
            """
            SELECT e.*, p.name AS payer FROM expenses e
            JOIN people p ON p.id = e.payer_id
            ORDER BY e.expense_date DESC, e.id DESC
            """
        ).fetchall()
    return render_template("expenses.html", people=people, expenses=expenses, today=date.today().isoformat())


@app.route("/memberships", methods=["GET", "POST"])
@login_required
def memberships_view():
    with db() as conn:
        if request.method == "POST":
            name = request.form["name"].strip()
            joined = request.form["joined_on"]
            left = request.form.get("left_on") or None
            pid = get_or_create_person(conn, name)
            conn.execute(
                "INSERT INTO memberships(group_id, person_id, joined_on, left_on) VALUES (?, ?, ?, ?)",
                (1, pid, joined, left),
            )
            flash("Membership saved.")
            return redirect(url_for("memberships_view"))
        memberships_data = conn.execute(
            """
            SELECT m.*, p.name FROM memberships m
            JOIN people p ON p.id = m.person_id
            ORDER BY m.joined_on, p.name
            """
        ).fetchall()
        people = conn.execute("SELECT name FROM people ORDER BY name").fetchall()
    return render_template("memberships.html", memberships=memberships_data, people=people, today=date.today().isoformat())


@app.route("/payments", methods=["GET", "POST"])
@login_required
def payments_view():
    with db() as conn:
        if request.method == "POST":
            insert_payment(
                conn,
                1,
                None,
                datetime.strptime(request.form["paid_on"], "%Y-%m-%d").date(),
                request.form["from_person"],
                request.form["to_person"],
                money(request.form["amount"]),
                request.form.get("notes", "Manual settlement"),
            )
            flash("Payment recorded.")
            return redirect(url_for("payments_view"))
        people = conn.execute("SELECT name FROM people ORDER BY name").fetchall()
        payments = conn.execute(
            """
            SELECT p.*, fp.name AS from_name, tp.name AS to_name
            FROM payments p
            JOIN people fp ON fp.id = p.from_person_id
            JOIN people tp ON tp.id = p.to_person_id
            ORDER BY paid_on DESC, p.id DESC
            """
        ).fetchall()
    return render_template("payments.html", people=people, payments=payments, today=date.today().isoformat())


init_db()


if __name__ == "__main__":
    app.run(debug=True)
