import re
import sqlite3
from datetime import datetime
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, url_for
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "lab4.sqlite"

app = Flask(__name__)
app.config["SECRET_KEY"] = "lab4-secret-key"
application = app

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Для доступа к запрашиваемой странице необходимо пройти процедуру аутентификации."


class User(UserMixin):
    def __init__(self, row):
        self.id = str(row["id"])
        self.login = row["login"]
        self.password_hash = row["password_hash"]
        self.last_name = row["last_name"]
        self.first_name = row["first_name"]
        self.middle_name = row["middle_name"]
        self.role_id = row["role_id"]

    @property
    def full_name(self):
        return " ".join(filter(None, [self.last_name, self.first_name, self.middle_name]))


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
        """
    )
    db.execute("INSERT OR IGNORE INTO roles (id, name, description) VALUES (1, 'Администратор', 'Полный доступ')")
    db.execute("INSERT OR IGNORE INTO roles (id, name, description) VALUES (2, 'Пользователь', 'Обычный пользователь')")
    exists = db.execute("SELECT id FROM users WHERE login = 'admin'").fetchone()
    if not exists:
        db.execute(
            """
            INSERT INTO users (login, password_hash, last_name, first_name, middle_name, role_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("admin", generate_password_hash("Admin123"), "Иванов", "Иван", "Иванович", 1, datetime.now().isoformat()),
        )
    db.commit()


@app.before_request
def ensure_db():
    init_db()


@login_manager.user_loader
def load_user(user_id):
    row = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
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
        row = get_db().execute("SELECT * FROM users WHERE login = ?", (request.form.get("login"),)).fetchone()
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
def show_user(user_id):
    user = get_user(user_id)
    return render_template("show.html", user=user, title="Просмотр пользователя")


@app.route("/users/new", methods=["GET", "POST"])
@login_required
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
    return render_template("form.html", roles=get_roles(), errors=errors, data=form_data(), create=True, title="Создание пользователя")


@app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit_user(user_id):
    user = get_user(user_id)
    errors = {}
    if request.method == "POST":
        errors = validate_user_form(request.form, create=False)
        if not errors:
            try:
                get_db().execute(
                    """
                    UPDATE users SET last_name = ?, first_name = ?, middle_name = ?, role_id = ?
                    WHERE id = ?
                    """,
                    (
                        request.form["last_name"].strip(),
                        request.form["first_name"].strip(),
                        request.form.get("middle_name", "").strip(),
                        request.form.get("role_id") or None,
                        user_id,
                    ),
                )
                get_db().commit()
                flash("Пользователь успешно обновлен.", "success")
                return redirect(url_for("index"))
            except sqlite3.Error as error:
                flash(f"Ошибка при обновлении пользователя: {error}", "danger")
    return render_template("form.html", roles=get_roles(), errors=errors, data=form_data(user), create=False, title="Редактирование пользователя")


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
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


if __name__ == "__main__":
    app.run(debug=True)
