from app import app, db, Account, bcrypt

with app.app_context():
    # 建立資料庫
    db.create_all()

    # 預設一個測試帳號
    email = "test@example.com"
    password = "123456"

    # 密碼存 hash
    hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")

    # 如果帳號不存在才新增
    if not Account.query.filter_by(email=email).first():
        user = Account(email=email, password=hashed_pw)
        db.session.add(user)
        db.session.commit()
        print(f"帳號建立成功：{email} / {password}")
    else:
        print("帳號已存在")
