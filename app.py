from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import (
    LoginManager, UserMixin, login_user,
    login_required, logout_user, current_user
)
from datetime import datetime
import json, random, time, os

# === Flask 初始化 ===
app = Flask(__name__)
app.secret_key = os.urandom(24)#"replace-with-a-secure-random-key"

# SQLite 資料庫
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///exam.db"
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

# === Flask-Login ===
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

# === 資料表 ===
class Account(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)

class LoginLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), nullable=False)
    time = db.Column(db.DateTime, server_default=db.func.now())
    status = db.Column(db.String(10))  # success / fail

class Record(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), nullable=False)
    subject = db.Column(db.String(50), nullable=False)
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)
    question_id = db.Column(db.Integer)
    user_answer = db.Column(db.String(50))

@login_manager.user_loader
def load_user(user_id):
    return Account.query.get(int(user_id))

# === 題庫載入 ===
with open("All_questions.json", "r", encoding="utf-8") as f:
    all_questions = json.load(f)

subjects = sorted({q["subject"] for q in all_questions})

# === 工具函數 ===
def get_questions_by_subject(subject: str):
    return [q for q in all_questions if q.get("subject") == subject]

def select_questions(subject: str, num: int):
    pool = get_questions_by_subject(subject)
    return random.sample(pool, num)

def build_selected(ids: str):
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    return [next(q for q in all_questions if q["id"] == qid) for qid in q_ids]

def calculate_result(selected, answers):
    correct = wrong = 0
    for q in selected:
        qid = str(q["id"])
        user_answer = answers.get(qid, [])
        correct_answer = [str(a) for a in q["answer"]]
        if set(user_answer) == set(correct_answer):
            correct += 1
        else:
            wrong += 1
    total = len(selected)
    score = correct
    percent = round((score / total) * 100, 2) if total else 0
    return correct, wrong, score, total, percent

# === 註冊 ===
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        confirm = request.form["confirm"]

        if not email or not password:
            flash("Email 與密碼不能為空")
            return redirect(url_for("register"))

        if password != confirm:
            flash("兩次輸入的密碼不一致")
            return redirect(url_for("register"))

        # 檢查帳號是否已存在
        if Account.query.filter_by(email=email).first():
            flash("該 Email 已經註冊過了")
            return redirect(url_for("register"))

        # 建立新帳號
        hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")
        new_user = Account(email=email, password=hashed_pw)
        db.session.add(new_user)
        db.session.commit()

        flash("註冊成功，請登入")
        return redirect(url_for("login"))

    return render_template("register.html")

# === 登入/登出 ===
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        user = Account.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            db.session.add(LoginLog(email=email, status="success"))
            db.session.commit()
            return redirect(url_for("index"))
        else:
            db.session.add(LoginLog(email=email, status="fail"))
            db.session.commit()
            flash("登入失敗，帳號或密碼錯誤")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

# === 首頁 ===
@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        subject = request.form.get("subject")
        num = request.form.get("num")
        timer_enabled = request.form.get("timer_enabled") == "on"
        timer_minutes = request.form.get("timer_minutes")

        if not subject or subject not in subjects:
            return render_template("index.html", subjects=subjects, error="請選擇科目" )
        if not num.isdigit() or int(num) < 1:
            return render_template("index.html", subjects=subjects, error="請輸入有效題數")
        num = int(num)

        pool = get_questions_by_subject(subject)
        if num > len(pool):
            return render_template("index.html", subjects=subjects,
                                   error=f"題庫中 {subject} 的題數只有 {len(pool)} 題")

        selected = select_questions(subject, num)
        ids = ",".join(str(q["id"]) for q in selected)

        # session.clear()
        # ⚠️ 這裡修正：不再用 session.clear()
        for key in ["answers", "ids", "subject", "time_start", "timer_enabled",
                    "last_subject", "last_num", "last_timer_enabled", "last_timer_minutes", "time_limit"]:
            session.pop(key, None)
    
        session.update({
            "answers": {},
            "ids": ids,
            "subject": subject,
            "time_start": int(time.time()),
            "last_subject": subject,
            "last_num": num,
            "last_timer_enabled": timer_enabled,
            "last_timer_minutes": int(timer_minutes) if (timer_enabled and timer_minutes and timer_minutes.isdigit()) else None,
            "timer_enabled": timer_enabled
        })
        if timer_enabled and session["last_timer_minutes"]:
            session["time_limit"] = session["last_timer_minutes"] * 60

        return redirect(url_for("exam", ids=ids, index=0))

    return render_template("index.html", subjects=subjects, get_questions_by_subject=get_questions_by_subject)

# === 再測一次 ===
@app.route("/retry")
@login_required
def retry():
    subject = session.get("last_subject")
    num = session.get("last_num")
    if not subject or not num:
        return redirect(url_for("index"))

    selected = select_questions(subject, num)
    ids = ",".join(str(q["id"]) for q in selected)

    session.update({
        "answers": {},
        "ids": ids,
        "subject": subject,
        "time_start": int(time.time()),
        "timer_enabled": session.get("last_timer_enabled", False)
    })
    if session["timer_enabled"] and session.get("last_timer_minutes"):
        session["time_limit"] = session["last_timer_minutes"] * 60

    return redirect(url_for("exam", ids=ids, index=0))

# === 考試頁 ===
@app.route("/exam/<ids>/<int:index>", methods=["GET", "POST"])
@login_required
def exam(ids, index):
    """考試作答頁"""
    selected = build_selected(ids)
    total = len(selected)
    if index < 0 or index >= total:
        return redirect(url_for("exam", ids=ids, index=0))

    if request.method == "POST":
        qid = str(selected[index]["id"])
        session["answers"][qid] = request.form.getlist("answer")
        session.modified = True

        if "prev" in request.form:
            return redirect(url_for("exam", ids=ids, index=max(0, index-1)))
        elif "next" in request.form:
            return redirect(url_for("exam", ids=ids, index=min(total-1, index+1)))
        elif "done" in request.form:
            return redirect(url_for("result", ids=ids))
        # # 補上 auto_submit 的檢查
        # elif "submit_" in request.form or request.form.get("auto_submit") == "1":
            # return redirect(url_for("result", ids=ids))


    # 剩餘時間計算
    remaining = None
    if session.get("timer_enabled") and session.get("time_limit"):
        elapsed = int(time.time()) - session["time_start"]
        remaining = max(0, session["time_limit"] - elapsed)
        if remaining == 0:
            return redirect(url_for("result", ids=ids))

    return render_template("exam.html",
                           subject=session.get("subject", ""),
                           question=selected[index],
                           index=index,
                           total=total,
                           user_answer=session["answers"].get(str(selected[index]["id"]), []),
                           ids=ids,
                           remaining=remaining,
                           timer_enabled=session.get("timer_enabled", False))

# === 結果頁 ===
@app.route("/result/<ids>")
@login_required
def result(ids):
    selected = build_selected(ids)
    answers = session.get("answers", {})
    subject = session.get("subject")

    correct, wrong, score, total, percent = calculate_result(selected, answers)

    start_time = session.get("time_start")
    end_time = int(time.time())
    elapsed = end_time - start_time if start_time else None

    # 寫入紀錄
    for q in selected:
        qid = str(q["id"])
        user_answer = ",".join(answers.get(qid, [])) if answers.get(qid) else ""
        record = Record(
            email=current_user.email,
            subject=subject,
            start_time=datetime.fromtimestamp(start_time) if start_time else None,
            end_time=datetime.fromtimestamp(end_time),
            question_id=q["id"],
            user_answer=user_answer
        )
        db.session.add(record)
    db.session.commit()

    return render_template("result.html",
                           correct=correct, wrong=wrong, score=score, total=total,
                           percent=percent, ids=ids, elapsed=elapsed)

# === 詳解頁 ===
@app.route("/review/<ids>")
@login_required
def review(ids):
    selected = build_selected(ids)
    answers = session.get("answers", {})

    review_data = []
    for q in selected:
        qid = str(q["id"])
        user_answer = answers.get(qid, [])
        correct_answer = [str(a) for a in q["answer"]]
        review_data.append({
            "id": q["id"],
            "question": q["question"],
            "image": q.get("image"),
            "options": q["options"],
            "user_answer": user_answer,
            "correct_answer": correct_answer,
            "is_correct": set(user_answer) == set(correct_answer),
            "type": "單選" if len(correct_answer) == 1 else "複選"
        })

    return render_template("review.html", review_data=review_data)

# === 啟動程式 ===
if __name__ == "__main__":
   app.run(debug=True)
