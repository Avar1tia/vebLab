import random

from faker import Faker
from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)

fake = Faker()

app = Flask(__name__)
app.config["SECRET_KEY"] = "lab3-secret-key"
application = app

login_manager = LoginManager(app)
login_manager.login_view = "login"


class User(UserMixin):
    def __init__(self, user_id, login, password):
        self.id = user_id
        self.login = login
        self.password = password


users = {
    "user": User("1", "user", "qwerty"),
}

users_by_id = {user.id: user for user in users.values()}


@login_manager.user_loader
def load_user(user_id):
    return users_by_id.get(user_id)


@login_manager.unauthorized_handler
def unauthorized():
    flash("Для доступа к запрашиваемой странице необходимо пройти процедуру аутентификации.", "warning")
    return redirect(url_for("login", next=request.url))


images_ids = [
    "7d4e9175-95ea-4c5f-8be5-92a6b708bb3c",
    "2d2ab7df-cdbc-48a8-a936-35bba702def5",
    "6e12f3de-d5fd-4ebb-855b-8cbc485278b7",
    "afc2cfe7-5cac-4b80-9b9a-d5c65ef0c728",
    "cab5b7f2-774e-4884-a200-0c0180fa777f",
]


def generate_comments(replies=True):
    comments = []
    for _ in range(random.randint(1, 3)):
        comment = {"author": fake.name(), "text": fake.text()}
        if replies:
            comment["replies"] = generate_comments(replies=False)
        comments.append(comment)
    return comments


def generate_post(i):
    return {
        "title": "Заголовок поста",
        "text": fake.paragraph(nb_sentences=100),
        "author": fake.name(),
        "date": fake.date_time_between(start_date="-2y", end_date="now"),
        "image_id": f"{images_ids[i]}.jpg",
        "comments": generate_comments(),
    }


posts_list = sorted([generate_post(i) for i in range(5)], key=lambda p: p["date"], reverse=True)


@app.route("/")
def index():
    return render_template("index.html", title="Задание")


@app.route("/posts")
def posts():
    return render_template("posts.html", title="Посты", posts=posts_list)


@app.route("/posts/<int:index>")
def post(index):
    p = posts_list[index]
    return render_template("post.html", title=p["title"], post=p)


@app.route("/visits")
def visits():
    session["visits"] = session.get("visits", 0) + 1
    return render_template("visits.html", title="Счетчик посещений", visits=session["visits"])


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        login_value = request.form.get("login", "")
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        user = users.get(login_value)

        if user and user.password == password:
            login_user(user, remember=remember)
            flash("Вы успешно вошли в систему.", "success")
            return redirect(request.args.get("next") or url_for("index"))

        flash("Неверно введен логин или пароль.", "danger")

    return render_template("login.html", title="Вход")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("index"))


@app.route("/secret")
@login_required
def secret():
    return render_template("secret.html", title="Секретная страница")


@app.route("/about")
def about():
    return render_template("about.html", title="Об авторе")
