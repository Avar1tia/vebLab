import re

from flask import Flask, make_response, render_template, request

app = Flask(__name__)
application = app


@app.route("/")
def index():
    return render_template("index.html", title="Лабораторная работа № 2")


@app.route("/args")
def args():
    return render_template("request_data.html", title="Параметры URL", heading="Параметры URL", data=request.args)


@app.route("/headers")
def headers():
    return render_template("request_data.html", title="Заголовки запроса", heading="Заголовки запроса", data=request.headers)


@app.route("/cookies")
def cookies():
    response = make_response(
        render_template("request_data.html", title="Cookie", heading="Cookie", data=request.cookies)
    )
    if "lab2" not in request.cookies:
        response.set_cookie("lab2", "flask")
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    submitted = None
    if request.method == "POST":
        submitted = {
            "Логин": request.form.get("login", ""),
            "Пароль": request.form.get("password", ""),
        }
    return render_template("login.html", title="Форма авторизации", submitted=submitted)


def validate_phone(value):
    allowed = re.fullmatch(r"[0-9\s().+\-.]*", value)
    if not allowed:
        return "Недопустимый ввод. В номере телефона встречаются недопустимые символы."

    digits = re.sub(r"\D", "", value)
    required_length = 11 if value.strip().startswith("+7") or value.strip().startswith("8") else 10
    if len(digits) != required_length:
        return "Недопустимый ввод. Неверное количество цифр."
    return None


def format_phone(value):
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        digits = "8" + digits
    else:
        digits = "8" + digits[-10:]
    return f"{digits[0]}-{digits[1:4]}-{digits[4:7]}-{digits[7:9]}-{digits[9:11]}"


@app.route("/phone", methods=["GET", "POST"])
def phone():
    value = ""
    error = None
    formatted = None
    if request.method == "POST":
        value = request.form.get("phone", "")
        error = validate_phone(value)
        if error is None:
            formatted = format_phone(value)
    return render_template("phone.html", title="Проверка телефона", value=value, error=error, formatted=formatted)


if __name__ == "__main__":
    app.run(debug=True)
