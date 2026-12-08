import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bson import ObjectId
from bson.errors import InvalidId
from bson.decimal128 import Decimal128
from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import login_required

main = Blueprint("main", __name__)

MODULES = {
    "transactions": {
        "title": "Transactions",
        "eyebrow": "Every credit and debit",
        "description": "Record money coming in and going out, then make the full picture visible.",
        "collection": "transactions",
        "fields": [
            ("title", "Description", "text", True),
            ("kind", "Movement", "select", True, ["Credit", "Debit"]),
            ("amount", "Amount", "money", True),
            ("category", "Category", "text", True),
            ("subcategory", "Subcategory", "text", False),
            ("date", "Date", "date", True),
            ("account", "Account / wallet", "text", False),
            ("note", "Note", "textarea", False),
        ],
        "columns": [("title", "Description"), ("kind", "Movement"), ("amount", "Amount"), ("category", "Category"), ("date", "Date")],
        "filter": ("kind", "Movement", ["Credit", "Debit"]),
    },
    "budgets": {
        "title": "Budgets",
        "eyebrow": "Give every dollar a direction",
        "description": "Set monthly category limits and keep an eye on your plan.",
        "collection": "budgets",
        "fields": [
            ("category", "Category", "text", True),
            ("limit", "Monthly limit", "money", True),
            ("month", "Month (YYYY-MM)", "month", True),
            ("note", "Note", "textarea", False),
        ],
        "columns": [("category", "Category"), ("limit", "Monthly limit"), ("month", "Month")],
    },
    "goals": {
        "title": "Savings goals",
        "eyebrow": "Build toward something good",
        "description": "Track a target, a deadline, and the progress you make.",
        "collection": "goals",
        "fields": [
            ("title", "Goal", "text", True),
            ("target", "Target amount", "money", True),
            ("saved", "Amount saved", "money", True),
            ("deadline", "Target date", "date", False),
            ("status", "Status", "select", True, ["In progress", "Achieved", "Paused"]),
        ],
        "columns": [("title", "Goal"), ("target", "Target"), ("saved", "Saved"), ("deadline", "Target date"), ("status", "Status")],
    },
    "accounts": {
        "title": "Accounts & wallets",
        "eyebrow": "One clear view of your money",
        "description": "Keep account names and balances together for your own reference.",
        "collection": "accounts",
        "fields": [
            ("name", "Account name", "text", True),
            ("kind", "Type", "select", True, ["Bank", "Cash", "Credit", "Savings", "Other"]),
            ("balance", "Current balance", "money", True),
            ("note", "Note", "textarea", False),
        ],
        "columns": [("name", "Account"), ("kind", "Type"), ("balance", "Balance"), ("note", "Note")],
    },
    "calendar": {
        "title": "Calendar",
        "eyebrow": "Make time for the important things",
        "description": "A clear agenda for work, personal plans, and the dates you keep.",
        "collection": "events",
        "fields": [
            ("title", "Event", "text", True),
            ("start", "Starts", "datetime-local", True),
            ("end", "Ends", "datetime-local", False),
            ("category", "Category", "select", True, ["Personal", "Work", "Health", "Family", "Other"]),
            ("location", "Location", "text", False),
            ("note", "Note", "textarea", False),
        ],
        "columns": [("title", "Event"), ("start", "Starts"), ("end", "Ends"), ("category", "Category"), ("location", "Location")],
        "filter": ("category", "Category", ["Personal", "Work", "Health", "Family", "Other"]),
    },
    "notes": {
        "title": "Notes",
        "eyebrow": "Catch the thought before it disappears",
        "description": "Searchable notes with pinning and archiving built in.",
        "collection": "notes",
        "fields": [
            ("title", "Title", "text", True),
            ("content", "Note", "textarea", True),
            ("category", "Category", "text", False),
            ("pinned", "Pin this note", "checkbox", False),
            ("archived", "Archive this note", "checkbox", False),
        ],
        "columns": [("title", "Title"), ("category", "Category"), ("pinned", "Pinned"), ("updated_at", "Updated")],
        "filter": ("archived", "Show", ["Active", "Archived"]),
    },
}


def database():
    return current_app.extensions["mongodb"]


def module_config(module):
    config = MODULES.get(module)
    if config is None:
        abort(404)
    return config


def prepare_record(record, config):
    result = dict(record)
    for name, _, field_type, *_ in config["fields"]:
        value = result.get(name)
        if isinstance(value, Decimal128):
            result[name] = str(value.to_decimal())
    return result


def parse_fields(config):
    result = {}
    for field in config["fields"]:
        name, label, field_type, required, *options = field
        raw = request.form.get(name, "").strip()
        if field_type == "checkbox":
            result[name] = request.form.get(name) == "on"
        elif not raw:
            if required:
                raise ValueError(f"{label} is required.")
            result[name] = ""
        elif field_type == "money":
            try:
                amount = Decimal(raw).quantize(Decimal("0.01"))
            except InvalidOperation as error:
                raise ValueError(f"{label} must be a valid amount.") from error
            if not amount.is_finite() or len(amount.as_tuple().digits) > 34:
                raise ValueError(
                    f"{label} must be finite and within MongoDB's supported precision."
                )
            if amount < 0 and not (
                config["collection"] == "accounts" and name == "balance"
            ):
                raise ValueError(f"{label} cannot be negative.")
            try:
                result[name] = Decimal128(amount)
            except InvalidOperation as error:
                raise ValueError(f"{label} is outside the supported amount range.") from error
        elif field_type == "number":
            try:
                number = int(raw)
            except ValueError as error:
                raise ValueError(f"{label} must be a whole number.") from error
            if not 0 <= number <= 100:
                raise ValueError(f"{label} must be between 0 and 100.")
            result[name] = number
        elif field_type == "date":
            try:
                datetime.strptime(raw, "%Y-%m-%d")
            except ValueError as error:
                raise ValueError(f"{label} must be a valid date.") from error
            result[name] = raw
        elif field_type == "datetime-local":
            try:
                datetime.strptime(raw, "%Y-%m-%dT%H:%M")
            except ValueError as error:
                raise ValueError(f"{label} must be a valid date and time.") from error
            result[name] = raw
        elif field_type == "month":
            try:
                datetime.strptime(raw, "%Y-%m")
            except ValueError as error:
                raise ValueError(f"{label} must use YYYY-MM.") from error
            result[name] = raw
        elif field_type == "select" and raw not in options[0]:
            raise ValueError(f"Choose a valid {label.lower()}.")
        elif name == "links":
            if len(raw) > 10000:
                raise ValueError(f"{label} is too long.")
            result[name] = [line.strip() for line in raw.splitlines() if line.strip()]
        else:
            if len(raw) > (10000 if field_type == "textarea" else 500):
                raise ValueError(f"{label} is too long.")
            result[name] = raw
    now = datetime.now(timezone.utc)
    result["updated_at"] = now
    result.setdefault("created_at", now)
    if config["collection"] == "events" and result.get("end"):
        if result["end"] <= result["start"]:
            raise ValueError("End time must be after the start time.")
    return result


def search_query(config, query, selected_filter):
    conditions = []
    if query:
        searchable = [field[0] for field in config["fields"] if field[2] in ("text", "textarea")]
        if searchable:
            conditions.append(
                {"$or": [{name: {"$regex": re.escape(query), "$options": "i"}} for name in searchable]}
            )
    filter_config = config.get("filter")
    if filter_config and selected_filter:
        name = filter_config[0]
        if config["collection"] == "notes":
            if selected_filter in ("Active", "Archived"):
                conditions.append({"archived": selected_filter == "Archived"})
        elif selected_filter in filter_config[2]:
            conditions.append({name: selected_filter})
    return {"$and": conditions} if conditions else {}


def display_rows(records, config, currency):
    rows = []
    for record in records:
        row = dict(record)
        for field in config["fields"]:
            name, _, field_type = field[:3]
            value = row.get(name, "")
            if isinstance(value, Decimal128):
                row[name] = f"{currency} {value.to_decimal():,.2f}"
            elif field_type == "money" and value:
                row[name] = f"{currency} {value}"
            elif isinstance(value, list):
                row[name] = ", ".join(value)
            elif isinstance(value, bool):
                row[name] = "Yes" if value else "No"
            elif name in ("due_date", "date", "deadline", "start", "end", "remind_at", "updated_at"):
                if isinstance(value, datetime):
                    row[name] = value.strftime("%b %d, %Y")
                elif value:
                    try:
                        parsed = datetime.fromisoformat(str(value))
                        row[name] = parsed.strftime("%b %d, %Y · %I:%M %p") if "T" in str(value) else parsed.strftime("%b %d, %Y")
                    except ValueError:
                        row[name] = str(value)
                else:
                    row[name] = "—"
        rows.append(row)
    return rows


def period_bounds(view, selected_date):
    if view == "day":
        start = selected_date
        end = start + timedelta(days=1)
    elif view == "week":
        start = selected_date - timedelta(days=selected_date.weekday())
        end = start + timedelta(days=7)
    else:
        start = selected_date.replace(day=1)
        end = date(start.year + (start.month == 12), 1 if start.month == 12 else start.month + 1, 1)
    return start.isoformat(), end.isoformat()


@main.get("/")
@login_required
def dashboard():
    db = database()
    preferences = db.settings.find_one({"_id": "owner"}) or {}
    currency = preferences.get("currency", "USD")
    local_now = datetime.now(ZoneInfo(preferences.get("timezone", "UTC")))
    now_key = local_now.replace(tzinfo=None).isoformat(timespec="minutes")
    events = list(db.events.find({"start": {"$gte": now_key}}).sort("start", 1).limit(4))
    transactions = list(db.transactions.find().sort("date", -1).limit(5))
    now_month = local_now.strftime("%Y-%m")
    monthly_total = Decimal("0")
    monthly_income = Decimal("0")
    category_totals = {}
    for item in db.transactions.find({"date": {"$regex": f"^{now_month}"}}):
        amount = item["amount"].to_decimal() if isinstance(item.get("amount"), Decimal128) else Decimal("0")
        kind = item.get("kind")
        if kind in ("Credit", "Income"):
            monthly_income += amount
        else:
            monthly_total += amount
            category = item.get("category") or "Uncategorised"
            category_totals[category] = category_totals.get(category, Decimal("0")) + amount
    largest_category = max(category_totals.values(), default=Decimal("0"))
    expense_breakdown = [
        {
            "category": category,
            "amount": amount,
            "percent": int(amount / largest_category * 100) if largest_category else 0,
        }
        for category, amount in sorted(category_totals.items(), key=lambda item: item[1], reverse=True)[:5]
    ]
    return render_template(
        "dashboard.html",
        events=events,
        transactions=display_rows(transactions, MODULES["transactions"], currency),
        monthly_spending=monthly_total,
        monthly_income=monthly_income,
        expense_breakdown=expense_breakdown,
        currency=currency,
        today=local_now,
    )


@main.route("/<module>", methods=["GET", "POST"])
@login_required
def collection_page(module):
    config = module_config(module)
    collection = database()[config["collection"]]
    if request.method == "POST":
        try:
            record = parse_fields(config)
            collection.insert_one(record)
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("main.collection_page", module=module))
        flash(f"{config['title'].rstrip('s')} saved.", "success")
        return redirect(url_for("main.collection_page", module=module))

    query = request.args.get("q", "").strip()[:100]
    selected_filter = request.args.get("filter", "").strip()
    view_mode = ""
    selected_date = ""
    query_filter = search_query(config, query, selected_filter)
    sort_field = "updated_at"
    sort_direction = -1
    view_options = ()
    if module == "calendar":
        view_options = ("day", "week", "month")
        view_mode = request.args.get("view", "month")
        if view_mode not in view_options:
            view_mode = "month"
        selected_date = request.args.get("date", "")
        try:
            preferences = database().settings.find_one({"_id": "owner"}) or {}
            local_today = datetime.now(ZoneInfo(preferences.get("timezone", "UTC"))).date()
            anchor = date.fromisoformat(selected_date) if selected_date else local_today
        except ValueError:
            anchor = local_today
        selected_date = anchor.isoformat()
        if view_mode != "all":
            start, end = period_bounds(view_mode, anchor)
            date_field = "start"
            start, end = f"{start}T00:00", f"{end}T00:00"
            date_condition = {date_field: {"$gte": start, "$lt": end}}
            query_filter = {"$and": [query_filter, date_condition]} if query_filter else date_condition
            sort_field = date_field
            sort_direction = 1
    records = list(
        collection.find(query_filter).sort(sort_field, sort_direction).limit(100)
    )
    settings = database().settings.find_one({"_id": "owner"}) or {}
    rows = display_rows(records, config, settings.get("currency", "USD"))
    totals = None
    if module == "transactions":
        totals = {"credit": Decimal("0"), "debit": Decimal("0")}
        for row in records:
            amount = row.get("amount")
            if isinstance(amount, Decimal128):
                key = "credit" if row.get("kind") in ("Credit", "Income") else "debit"
                totals[key] += amount.to_decimal()
    return render_template(
        "collection.html",
        module=module,
        config=config,
        records=rows,
        query=query,
        selected_filter=selected_filter,
        view_mode=view_mode,
        view_options=view_options,
        selected_date=selected_date,
        record={},
        form_action=url_for("main.collection_page", module=module),
        currency=settings.get("currency", "USD"),
        totals=totals,
    )


@main.route("/<module>/<record_id>/edit", methods=["GET", "POST"])
@login_required
def edit_record(module, record_id):
    config = module_config(module)
    collection = database()[config["collection"]]
    try:
        object_id = ObjectId(record_id)
    except InvalidId:
        abort(404)
    original = collection.find_one({"_id": object_id})
    if original is None:
        abort(404)

    if request.method == "POST":
        try:
            updated = parse_fields(config)
            updated["created_at"] = original.get("created_at", datetime.now(timezone.utc))
            collection.update_one({"_id": object_id}, {"$set": updated})
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("main.edit_record", module=module, record_id=record_id))
        flash(f"{config['title'].rstrip('s')} updated.", "success")
        return redirect(url_for("main.collection_page", module=module))

    return render_template(
        "collection.html",
        module=module,
        config=config,
        records=[],
        query="",
        selected_filter="",
        record=prepare_record(original, config),
        form_action=url_for("main.edit_record", module=module, record_id=record_id),
        currency=(database().settings.find_one({"_id": "owner"}) or {}).get("currency", "USD"),
        totals=None,
    )


@main.post("/<module>/<record_id>/delete")
@login_required
def delete_record(module, record_id):
    config = module_config(module)
    try:
        object_id = ObjectId(record_id)
    except InvalidId:
        abort(404)
    result = database()[config["collection"]].delete_one({"_id": object_id})
    if result.deleted_count == 0:
        abort(404)
    flash("Item deleted.", "success")
    return redirect(url_for("main.collection_page", module=module))


@main.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    settings_collection = database().settings
    if request.method == "POST":
        currency = request.form.get("currency", "").strip().upper()
        timezone = request.form.get("timezone", "").strip()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            flash("Enter a three-letter currency code, such as USD or EUR.", "error")
        elif not timezone or len(timezone) > 80:
            flash("Enter a valid timezone name.", "error")
        else:
            try:
                ZoneInfo(timezone)
            except (ZoneInfoNotFoundError, ValueError):
                flash("Enter a valid IANA timezone, such as Europe/London.", "error")
            else:
                settings_collection.update_one(
                    {"_id": "owner"},
                    {"$set": {"currency": currency, "timezone": timezone}},
                    upsert=True,
                )
                flash("Preferences saved.", "success")
        return redirect(url_for("main.settings"))
    preferences = settings_collection.find_one({"_id": "owner"}) or {}
    return render_template("settings.html", preferences=preferences)


@main.get("/backup.json")
@login_required
def export_backup():
    db = database()
    collections = ("transactions", "budgets", "goals", "accounts", "events", "notes", "settings")
    backup = {"format": "nextask-backup-v1", "exported_at": datetime.now(timezone.utc).isoformat(), "data": {}}
    for name in collections:
        backup["data"][name] = [
            {key: str(value.to_decimal()) if isinstance(value, Decimal128) else str(value) if isinstance(value, ObjectId) else value
             for key, value in item.items() if key != "_id"}
            for item in db[name].find()
        ]
    return Response(
        json.dumps(backup, indent=2, default=str),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=nextask-backup.json"},
    )
