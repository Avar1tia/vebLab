import csv
import io
import re
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import Blueprint, Flask, Response, flash, g, redirect, render_template, request, url_for
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "lab5.sqlite"
PER_PAGE = 10

app = Flask(__name__)
app.config["SECRET_KEY"] = "lab5-secret-key"
application = app

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Для доступа к запрашиваемой странице необходимо пройти процедуру аутентификации."

visits_bp = Blueprint("visits", __name__, url_prefix="/visits")


class User(UserMixin):
    def __init__(self, row):
        self.id = str(row["id"])
        self.login = row["login"]
        self.password_hash = row["password_hash"]
        self.last_name = row["last_name"]
        self.first_name = row["first_name"]
        self.middle_name = row["middle_name"]
        self.role_id = row["role_id"]
        self.role_name = row["role_name"] if "role_name" in row.keys() else None

    @property
    def full_name(self):
        return " ".join(filter(None, [self.last_name, self.first_name, self.middle_name]))

    @property
    def is_admin(self):
        return self.role_name == "Администратор" or self.role_id == 1


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            login TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            last_name TEXT,
            first_name TEXT NOT NULL,
            middle_name TEXT,
            role_id INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (role_id) REFERENCES roles(id)
        );
        CREATE TABLE IF NOT EXISTS visit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT NOT NULL,
            user_id INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        """
    )
    db.execute("INSERT OR IGNORE INTO roles (id, name, description) VALUES (1, 'Администратор', 'Полный доступ')")
    db.execute("INSERT OR IGNORE INTO roles (id, name, description) VALUES (2, 'Пользователь', 'Обычный пользователь')")
    seeds = [
        ("admin", "Admin123", "Иванов", "Иван", "Иванович", 1),
        ("user1", "User1234", "Петров", "Петр", "Петрович", 2),
    ]
    for login, password, last_name, first_name, middle_name, role_id in seeds:
        exists = db.execute("SELECT id FROM users WHERE login = ?", (login,)).fetchone()
        if not exists:
            db.execute(
                """
                INSERT INTO users (login, password_hash, last_name, first_name, middle_name, role_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (login, generate_password_hash(password), last_name, first_name, middle_name, role_id, datetime.now().isoformat()),
            )
    db.commit()


@app.before_request
def before_request():
    init_db()
    if request.endpoint and request.endpoint != "static":
        get_db().execute(
            "INSERT INTO visit_logs (path, user_id, created_at) VALUES (?, ?, ?)",
            (request.path[:100], int(current_user.id) if current_user.is_authenticated else None, datetime.now().isoformat()),
        )
        get_db().commit()


@login_manager.user_loader
def load_user(user_id):
    row = get_db().execute(
        "SELECT users.*, roles.name AS role_name FROM users LEFT JOIN roles ON roles.id = users.role_id WHERE users.id = ?",
        (user_id,),
    ).fetchone()
    return User(row) if row else None


def get_roles():
    return get_db().execute("SELECT * FROM roles ORDER BY name").fetchall()


def get_user(user_id):
    return get_db().execute(
        """
        SELECT users.*, roles.name AS role_name
        FROM users LEFT JOIN roles ON roles.id = users.role_id
        WHERE users.id = ?
        """,
        (user_id,),
    ).fetchone()


def has_right(action, user_id=None):
    if not current_user.is_authenticated:
        return False
    if current_user.is_admin:
        return True
    own_record = user_id is not None and str(user_id) == current_user.id
    return action in {"show", "edit", "visits"} and own_record or action == "visits"


def check_rights(action):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user_id = kwargs.get("user_id")
            if not has_right(action, user_id):
                flash("У вас недостаточно прав для доступа к данной странице.", "danger")
                return redirect(url_for("index"))
            return view(*args, **kwargs)
        return wrapper
    return decorator


@app.context_processor
def inject_rights():
    return {"has_right": has_right}


def validate_login(value):
    if not value:
        return "Поле не может быть пустым."
    if len(value) < 5:
        return "Логин должен содержать не менее 5 символов."
    if not re.fullmatch(r"[A-Za-z0-9]+", value):
        return "Логин должен состоять только из латинских букв и цифр."
    return None


def validate_password(value):
    allowed = r"^[A-Za-zА-Яа-яЁё0-9~!?@#$%^&*_\-+()\[\]{}><\\/|\"'.,:;]+$"
    if not value:
        return "Поле не может быть пустым."
    if len(value) < 8:
        return "Пароль должен содержать не менее 8 символов."
    if len(value) > 128:
        return "Пароль должен содержать не более 128 символов."
    if " " in value:
        return "Пароль не должен содержать пробелы."
    if not re.search(r"[A-ZА-ЯЁ]", value) or not re.search(r"[a-zа-яё]", value):
        return "Пароль должен содержать заглавную и строчную букву."
    if not re.search(r"\d", value):
        return "Пароль должен содержать хотя бы одну цифру."
    if not re.fullmatch(allowed, value):
        return "Пароль содержит недопустимые символы."
    return None


def validate_user_form(form, create=True):
    errors = {}
    if create:
        login_error = validate_login(form.get("login", "").strip())
        if login_error:
            errors["login"] = login_error
        password_error = validate_password(form.get("password", ""))
        if password_error:
            errors["password"] = password_error
    if not form.get("first_name", "").strip():
        errors["first_name"] = "Поле не может быть пустым."
    if not form.get("last_name", "").strip():
        errors["last_name"] = "Поле не может быть пустым."
    return errors


def form_data(row=None):
    if request.method == "POST":
        return request.form
    return row or {}


@app.route("/")
def index():
    users = get_db().execute(
        """
        SELECT users.*, roles.name AS role_name
        FROM users LEFT JOIN roles ON roles.id = users.role_id
        ORDER BY users.id
        """
    ).fetchall()
    return render_template("index.html", users=users, title="Пользователи")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        row = get_db().execute(
            "SELECT users.*, roles.name AS role_name FROM users LEFT JOIN roles ON roles.id = users.role_id WHERE login = ?",
            (request.form.get("login"),),
        ).fetchone()
        if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
            login_user(User(row), remember=bool(request.form.get("remember")))
            flash("Вы успешно вошли в систему.", "success")
            return redirect(url_for("index"))
        flash("Неверно введен логин или пароль.", "danger")
    return render_template("login.html", title="Вход")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("index"))


@app.route("/users/<int:user_id>")
@login_required
@check_rights("show")
def show_user(user_id):
    return render_template("show.html", user=get_user(user_id), title="Просмотр пользователя")


@app.route("/users/new", methods=["GET", "POST"])
@login_required
@check_rights("create")
def new_user():
    errors = {}
    if request.method == "POST":
        errors = validate_user_form(request.form, create=True)
        if not errors:
            try:
                get_db().execute(
                    """
                    INSERT INTO users (login, password_hash, last_name, first_name, middle_name, role_id, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        request.form["login"].strip(),
                        generate_password_hash(request.form["password"]),
                        request.form["last_name"].strip(),
                        request.form["first_name"].strip(),
                        request.form.get("middle_name", "").strip(),
                        request.form.get("role_id") or None,
                        datetime.now().isoformat(),
                    ),
                )
                get_db().commit()
                flash("Пользователь успешно создан.", "success")
                return redirect(url_for("index"))
            except sqlite3.Error as error:
                flash(f"Ошибка при сохранении пользователя: {error}", "danger")
    return render_template("form.html", roles=get_roles(), errors=errors, data=form_data(), create=True, role_disabled=False, title="Создание пользователя")


@app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
@check_rights("edit")
def edit_user(user_id):
    user = get_user(user_id)
    errors = {}
    role_disabled = not current_user.is_admin
    if request.method == "POST":
        errors = validate_user_form(request.form, create=False)
        if not errors:
            try:
                role_id = user["role_id"] if role_disabled else (request.form.get("role_id") or None)
                get_db().execute(
                    "UPDATE users SET last_name = ?, first_name = ?, middle_name = ?, role_id = ? WHERE id = ?",
                    (request.form["last_name"].strip(), request.form["first_name"].strip(), request.form.get("middle_name", "").strip(), role_id, user_id),
                )
                get_db().commit()
                flash("Пользователь успешно обновлен.", "success")
                return redirect(url_for("index"))
            except sqlite3.Error as error:
                flash(f"Ошибка при обновлении пользователя: {error}", "danger")
    return render_template("form.html", roles=get_roles(), errors=errors, data=form_data(user), create=False, role_disabled=role_disabled, title="Редактирование пользователя")


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
@check_rights("delete")
def delete_user(user_id):
    try:
        get_db().execute("DELETE FROM users WHERE id = ?", (user_id,))
        get_db().commit()
        flash("Пользователь успешно удален.", "success")
    except sqlite3.Error as error:
        flash(f"Ошибка при удалении пользователя: {error}", "danger")
    return redirect(url_for("index"))


@app.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    errors = {}
    if request.method == "POST":
        if not check_password_hash(current_user.password_hash, request.form.get("old_password", "")):
            errors["old_password"] = "Старый пароль введен неверно."
        password_error = validate_password(request.form.get("new_password", ""))
        if password_error:
            errors["new_password"] = password_error
        if request.form.get("new_password") != request.form.get("repeat_password"):
            errors["repeat_password"] = "Пароли не совпадают."
        if not errors:
            get_db().execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(request.form["new_password"]), current_user.id))
            get_db().commit()
            flash("Пароль успешно изменен.", "success")
            return redirect(url_for("index"))
        flash("Проверьте правильность заполнения формы.", "danger")
    return render_template("password.html", errors=errors, title="Изменить пароль")


def paginate(total):
    page = max(request.args.get("page", 1, type=int), 1)
    pages = max((total + PER_PAGE - 1) // PER_PAGE, 1)
    return page, pages, (page - 1) * PER_PAGE


@visits_bp.route("/")
@login_required
@check_rights("visits")
def index_visits():
    db = get_db()
    if current_user.is_admin:
        total = db.execute("SELECT COUNT(*) AS c FROM visit_logs").fetchone()["c"]
        page, pages, offset = paginate(total)
        rows = db.execute(
            """
            SELECT visit_logs.*, users.last_name, users.first_name, users.middle_name
            FROM visit_logs LEFT JOIN users ON users.id = visit_logs.user_id
            ORDER BY visit_logs.created_at DESC LIMIT ? OFFSET ?
            """,
            (PER_PAGE, offset),
        ).fetchall()
    else:
        total = db.execute("SELECT COUNT(*) AS c FROM visit_logs WHERE user_id = ?", (current_user.id,)).fetchone()["c"]
        page, pages, offset = paginate(total)
        rows = db.execute(
            """
            SELECT visit_logs.*, users.last_name, users.first_name, users.middle_name
            FROM visit_logs LEFT JOIN users ON users.id = visit_logs.user_id
            WHERE visit_logs.user_id = ?
            ORDER BY visit_logs.created_at DESC LIMIT ? OFFSET ?
            """,
            (current_user.id, PER_PAGE, offset),
        ).fetchall()
    return render_template("visits/index.html", rows=rows, page=page, pages=pages, title="Журнал посещений")


def page_report_rows():
    return get_db().execute(
        "SELECT path, COUNT(*) AS count FROM visit_logs GROUP BY path ORDER BY count DESC"
    ).fetchall()


def user_report_rows():
    return get_db().execute(
        """
        SELECT users.last_name, users.first_name, users.middle_name, visit_logs.user_id, COUNT(*) AS count
        FROM visit_logs LEFT JOIN users ON users.id = visit_logs.user_id
        GROUP BY visit_logs.user_id
        ORDER BY count DESC
        """
    ).fetchall()


@visits_bp.route("/pages")
@login_required
@check_rights("visits")
def pages_report():
    return render_template("visits/pages.html", rows=page_report_rows(), title="Отчет по страницам")


@visits_bp.route("/users")
@login_required
@check_rights("visits")
def users_report():
    return render_template("visits/users.html", rows=user_report_rows(), title="Отчет по пользователям")


def csv_response(filename, headers, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(headers)
    writer.writerows(rows)
    return Response(buffer.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={filename}"})


@visits_bp.route("/pages.csv")
@login_required
@check_rights("visits")
def pages_csv():
    return csv_response("pages.csv", ["Страница", "Количество посещений"], [(r["path"], r["count"]) for r in page_report_rows()])


@visits_bp.route("/users.csv")
@login_required
@check_rights("visits")
def users_csv():
    rows = [(" ".join(filter(None, [r["last_name"], r["first_name"], r["middle_name"]])) or "Неаутентифицированный пользователь", r["count"]) for r in user_report_rows()]
    return csv_response("users.csv", ["Пользователь", "Количество посещений"], rows)


app.register_blueprint(visits_bp)


if __name__ == "__main__":
    app.run(debug=True)
