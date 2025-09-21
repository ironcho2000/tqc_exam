from flask import Flask, render_template, request, redirect, url_for, session
import json, random, time

app = Flask(__name__)
app.secret_key = "replace-with-a-secure-random-key"

# 載入題庫
with open("All_questions.json", "r", encoding="utf-8") as f:
    all_questions = json.load(f)

# { ... } 如果不是 dict 的寫法，就代表 集合 (set)
subjects = sorted({q["subject"] for q in all_questions})
# subjects = {q["subject"] for q in all_questions}
   
# 取得所選科目(subjuect)的題目
def get_questions_by_subject(subject):
    return [q for q in all_questions if q.get("subject") == subject]

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
   
        # form.get('xxx')拿取form中叫做xxx的值，
        # form.['xxx']也可以，但是使用get可以避免字典型態form找不到key時發生錯誤。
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
        
        # 使用.join將所有要出題的題號用','串起來
        selected = random.sample(pool, num)
        ids = ",".join(str(q["id"]) for q in selected)

        # 初始化 session
        session["answers"] = {}
        session["ids"] = ids
        session["subject"] = subject
        session["time_start"] = int(time.time())

        # 儲存最後一次設定，用於再測一次
        session["last_subject"] = subject
        session["last_num"] = num
        session["last_timer_enabled"] = timer_enabled
        session["last_timer_minutes"] = int(timer_minutes) if (timer_enabled and timer_minutes and timer_minutes.isdigit()) else None 
        # 上面一行採用一行写法通常指三元表达式（条件表达式），其语法为 值1 if 条件 else 值2

        session["timer_enabled"] = timer_enabled
        if timer_enabled and session["last_timer_minutes"]:
            session["time_limit"] = session["last_timer_minutes"] * 60

        return redirect(url_for("exam", ids=ids, index=0))

    return render_template("index.html", subjects=subjects)

@app.route("/retry")
def retry():
    subject = session.get("last_subject")
    num = session.get("last_num")
    if not subject or not num:
        return redirect(url_for("index"))

    pool = get_questions_by_subject(subject)
    selected = random.sample(pool, num)
    ids = ",".join(str(q["id"]) for q in selected)

    session["answers"] = {}
    session["ids"] = ids
    session["subject"] = subject
    session["time_start"] = int(time.time())

    if session.get("last_timer_enabled"):
        session["timer_enabled"] = True
        if session.get("last_timer_minutes"):
            session["time_limit"] = session["last_timer_minutes"] * 60
    else:
        session["timer_enabled"] = False

    return redirect(url_for("exam", ids=ids, index=0))

@app.route("/exam/<ids>/<int:index>", methods=["GET", "POST"])
def exam(ids, index):
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    selected = [next(q for q in all_questions if q["id"] == qid) for qid in q_ids]
    total = len(selected)
    if index < 0 or index >= total:
        return redirect(url_for("exam", ids=ids, index=0))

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

    # 計算剩餘時間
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
    selected = [next(q for q in all_questions if q["id"] == qid) for qid in q_ids]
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
    elapsed = None
    if session.get("time_start"):
        elapsed = int(time.time()) - session["time_start"]

    return render_template("result.html",
                           correct=correct, wrong=wrong, score=score, total=len(selected),
                           percent=percent, ids=ids, elapsed=elapsed)

@app.route("/review/<ids>")
def review(ids):
    q_ids = [int(x) for x in ids.split(",") if x.strip()]
    selected = [next(q for q in all_questions if q["id"] == qid) for qid in q_ids]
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

if __name__ == "__main__":
     app.run(debug=False)
