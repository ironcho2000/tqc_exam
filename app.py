from flask import Flask, render_template, request, redirect, url_for, session
import json, random, time

app = Flask(__name__)
app.secret_key = "replace-with-a-secure-random-key"

# === 載入題庫 ===
with open("All_questions.json", "r", encoding="utf-8") as f:
    all_questions = json.load(f)

# 取得所有科目 (去重 + 排序)
subjects = sorted({q["subject"] for q in all_questions})

# === 共用工具函數 ===
def get_questions_by_subject(subject: str):
    """依科目過濾題目"""
    return [q for q in all_questions if q.get("subject") == subject]

def select_questions(subject: str, num: int):
    """隨機選題並回傳題目 ID 清單"""
    pool = get_questions_by_subject(subject)
    return random.sample(pool, num)

def build_selected(ids: str):
    """依 ids 字串還原題目清單，保持原順序"""
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    return [next(q for q in all_questions if q["id"] == qid) for qid in q_ids]

def calculate_result(selected, answers):
    """計算成績統計"""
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

# === Routes ===
@app.route("/", methods=["GET", "POST"])
def index():
    """首頁：選科目 + 題數 + 是否計時"""
    if request.method == "POST":
        subject = request.form.get("subject")
        num = request.form.get("num")
        timer_enabled = request.form.get("timer_enabled") == "on"
        timer_minutes = request.form.get("timer_minutes")

        # 驗證輸入
        if not subject or subject not in subjects:
            return render_template("index.html", subjects=subjects, error="請選擇科目")
        if not num.isdigit() or int(num) < 1:
            return render_template("index.html", subjects=subjects, error="請輸入有效題數")
        num = int(num)

        pool = get_questions_by_subject(subject)
        if num > len(pool):
            return render_template("index.html", subjects=subjects,
                                   error=f"題庫中 {subject} 的題數只有 {len(pool)} 題")

        # 抽題
        selected = select_questions(subject, num)
        ids = ",".join(str(q["id"]) for q in selected)

        # 初始化 session
        session.clear()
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

    return render_template("index.html", subjects=subjects)

@app.route("/retry")
def retry():
    """再測一次：沿用最後設定"""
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

@app.route("/exam/<ids>/<int:index>", methods=["GET", "POST"])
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
        if "next" in request.form:
            return redirect(url_for("exam", ids=ids, index=min(total-1, index+1)))
        if "submit" in request.form:
            return redirect(url_for("result", ids=ids))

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

@app.route("/result/<ids>")
def result(ids):
    """顯示測驗結果"""
    selected = build_selected(ids)
    correct, wrong, score, total, percent = calculate_result(selected, session.get("answers", {}))
    elapsed = int(time.time()) - session["time_start"] if session.get("time_start") else None

    return render_template("result.html",
                           correct=correct, wrong=wrong, score=score, total=total,
                           percent=percent, ids=ids, elapsed=elapsed)

@app.route("/review/<ids>")
def review(ids):
    """顯示詳解"""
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

if __name__ == "__main__":
    app.run(debug=False)