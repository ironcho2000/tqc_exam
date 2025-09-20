from flask import Flask, render_template, request, redirect, url_for, session
import json, random, time

app = Flask(__name__)
app.secret_key = "replace-with-a-secure-random-key"

# 載入題庫（來源：All_questions.json）
with open("All_questions.json", "r", encoding="utf-8") as f:
    all_questions = json.load(f)

# 取得可選的 subject 列表（去重、排序）
subjects = sorted({q["subject"] for q in all_questions})

def get_questions_by_subject(subject):
    return [q for q in all_questions if q.get("subject") == subject]

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        subject = request.form.get("subject")
        num = request.form.get("num")
        timer_enabled = request.form.get("timer_enabled") == "on"
        timer_minutes = request.form.get("timer_minutes")

        if not subject or subject not in subjects:
            return render_template("index.html", subjects=subjects, error="請選擇科目")
        if not num or not num.isdigit() or int(num) < 1:
            return render_template("index.html", subjects=subjects, error="請輸入有效題數")
        num = int(num)

        pool = get_questions_by_subject(subject)
        if num > len(pool):
            return render_template("index.html", subjects=subjects,
                                   error=f"題庫中 {subject} 的題數只有 {len(pool)} 題，請減小題數或改選科目")

        selected = random.sample(pool, num)
        ids = ",".join(str(q["id"]) for q in selected)

        # 初始化 session
        session["answers"] = {}
        session["ids"] = ids
        session["subject"] = subject

        # 一律記錄開始時間（不論是否計時）
        session["time_start"] = int(time.time())

        # 如果有設定限時，才存 time_limit
        session["timer_enabled"] = timer_enabled
        if timer_enabled and timer_minutes and timer_minutes.isdigit():
            session["time_limit"] = int(timer_minutes) * 60

        return redirect(url_for("exam", ids=ids, index=0))

    return render_template("index.html", subjects=subjects)

@app.route("/exam/<ids>/<int:index>", methods=["GET", "POST"])
def exam(ids, index):
#    q_ids = [int(x) for x in ids.split(",") if x.strip()]
#    selected = [q for q in all_questions if q["id"] in q_ids]
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    selected = [next(q for q in all_questions if q["id"] == qid) for qid in q_ids]

    # 保持原抽題順序
    selected = sorted(selected, key=lambda q: q_ids.index(q["id"]))
    total = len(selected)
    if index < 0 or index >= total:
        return redirect(url_for("exam", ids=ids, index=0))

    # POST -> 存當前作答並處理按鈕行為
    if request.method == "POST":
        qid = str(selected[index]["id"])
        user_answer = request.form.getlist("answer")
        answers = session.get("answers", {})
        answers[qid] = user_answer
        session["answers"] = answers
        session.modified = True

        if "prev" in request.form:
            return redirect(url_for("exam", ids=ids, index=max(0, index-1)))
        elif "next" in request.form:
            return redirect(url_for("exam", ids=ids, index=min(total-1, index+1)))
        elif "submit" in request.form:
            return redirect(url_for("result", ids=ids))

    question = selected[index]
    user_answer = session.get("answers", {}).get(str(question["id"]), [])
    subject = session.get("subject", "")

    # 計算剩餘時間（僅限時才有）
    remaining = None
    if session.get("timer_enabled"):
        start = session.get("time_start")
        limit = session.get("time_limit", 0)
        if start and limit:
            elapsed = int(time.time()) - start
            remaining = max(0, limit - elapsed)
            if remaining == 0:
                return redirect(url_for("result", ids=ids))

    return render_template("exam.html",
                           subject=subject,
                           question=question,
                           index=index,
                           total=total,
                           user_answer=user_answer,
                           ids=ids,
                           remaining=remaining,
                           timer_enabled=session.get("timer_enabled", False))

@app.route("/result/<ids>")
def result(ids):
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    selected = [q for q in all_questions if q["id"] in q_ids]
    selected = sorted(selected, key=lambda q: q_ids.index(q["id"]))
    answers = session.get("answers", {})

    score = correct = wrong = 0
    for q in selected:
        qid = str(q["id"])
        user_answer = answers.get(qid, [])
        correct_answer = [str(a) for a in q["answer"]]
        if set(user_answer) == set(correct_answer):
            score += 1
            correct += 1
        else:
            wrong += 1

    percent = round(score / len(selected) * 100, 2) if selected else 0

    # 花費時間（無論是否限時都會有）
    elapsed = None
    if session.get("time_start"):
        elapsed = int(time.time()) - session["time_start"]

    return render_template("result.html",
                           correct=correct, wrong=wrong, score=score, total=len(selected),
                           percent=percent, ids=ids, elapsed=elapsed)

@app.route("/review/<ids>")
def review(ids):
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    selected = [q for q in all_questions if q["id"] in q_ids]
    selected = sorted(selected, key=lambda q: q_ids.index(q["id"]))
    answers = session.get("answers", {})
    review_data = []
    for q in selected:
        qid = str(q["id"])
        user_answer = answers.get(qid, [])
        correct_answer = [str(a) for a in q["answer"]]
        is_correct = set(user_answer) == set(correct_answer)
        review_data.append({
            "id": q["id"],
            "question": q["question"],
            "image": q.get("image"),
            "options": q["options"],
            "user_answer": user_answer,
            "correct_answer": correct_answer,
            "is_correct": is_correct,
            "type": "單選" if len(correct_answer) == 1 else "複選"
        })
    return render_template("review.html", review_data=review_data)
