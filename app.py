import os
from datetime import datetime, timedelta, date
import csv
import io
from flask import Flask, request, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import jwt

# --- Config ---
SECRET_KEY = os.getenv("SECRET_KEY", "change-me-secret")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///payroll_api.db")

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
CORS(app)

# --- Models ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=True)
    def set_password(self, pw): self.password_hash = generate_password_hash(pw)
    def check_password(self, pw): return check_password_hash(self.password_hash, pw)

class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    hourly_rate = db.Column(db.Float, default=0.0)
    salary_monthly = db.Column(db.Float, default=0.0)
    is_hourly = db.Column(db.Boolean, default=True)
    active = db.Column(db.Boolean, default=True)

class Check(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    check_number = db.Column(db.String(40), nullable=False)
    pay_date = db.Column(db.Date, nullable=False, default=date.today)
    gross_pay = db.Column(db.Float, nullable=False)
    employee = db.relationship('Employee')

# --- Init DB ---
with app.app_context():
    db.create_all()
    if not User.query.first():
        admin = User(username='admin')
        admin.set_password('admin123')
        db.session.add(admin); db.session.commit()

# --- Auth helpers ---
def create_token(user_id):
    payload = {"uid": user_id, "exp": datetime.utcnow() + timedelta(hours=12)}
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

def require_auth(f):
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error":"missing token"}), 401
        token = auth.split(" ",1)[1]
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            request.user_id = payload["uid"]
        except Exception:
            return jsonify({"error":"invalid token"}), 401
        return f(*args, **kwargs)
    return wrapper

# --- Routes ---
@app.post("/api/login")
def login():
    data = request.get_json(force=True)
    u = User.query.filter_by(username=data.get("username","").strip()).first()
    if not u or not u.check_password(data.get("password","")):
        return jsonify({"ok": False}), 401
    token = create_token(u.id)
    return jsonify({"ok": True, "token": token})

@app.get("/api/employees")
@require_auth
def list_employees():
    emps = Employee.query.order_by(Employee.last_name, Employee.first_name).all()
    return jsonify([{"id":e.id,"first_name":e.first_name,"last_name":e.last_name,
                     "is_hourly":e.is_hourly,"hourly_rate":e.hourly_rate,
                     "salary_monthly":e.salary_monthly,"active":e.active} for e in emps])

@app.post("/api/employees")
@require_auth
def add_employee():
    d = request.get_json(force=True)
    e = Employee(first_name=d["first_name"].strip(), last_name=d["last_name"].strip(),
                 is_hourly=bool(d.get("is_hourly", True)),
                 hourly_rate=float(d.get("hourly_rate",0)),
                 salary_monthly=float(d.get("salary_monthly",0)))
    db.session.add(e); db.session.commit()
    return jsonify({"ok":True, "id": e.id})

@app.post("/api/checks")
@require_auth
def record_check():
    d = request.get_json(force=True)
    chk = Check(employee_id=int(d["employee_id"]),
                check_number=str(d["check_number"]).strip(),
                pay_date=datetime.strptime(d["pay_date"], "%Y-%m-%d").date(),
                gross_pay=float(d["gross_pay"]))
    db.session.add(chk); db.session.commit()
    return jsonify({"ok":True})

@app.get("/api/export")
@require_auth
def export_monthly():
    month = request.args.get("month","")
    try:
        month_dt = datetime.strptime(month, "%Y-%m")
    except ValueError:
        return jsonify({"error":"Invalid month"}), 400
    start = date(month_dt.year, month_dt.month, 1)
    end = date(month_dt.year + (month_dt.month==12), (month_dt.month%12)+1, 1)

    rows = (db.session.query(Check, Employee)
            .join(Employee, Check.employee_id==Employee.id)
            .filter(Check.pay_date>=start, Check.pay_date<end)
            .order_by(Check.pay_date, Employee.last_name, Employee.first_name)).all()

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Pay Date","Employee","Check Number","Gross Pay"])
    for chk, emp in rows:
        name = f"{emp.last_name}, {emp.first_name}"
        w.writerow([chk.pay_date.isoformat(), name, chk.check_number, f"{chk.gross_pay:.2f}"])
    out.seek(0)
    return send_file(io.BytesIO(out.getvalue().encode("utf-8")),
                     mimetype="text/csv", as_attachment=True,
                     download_name=f"payroll_{month}.csv")

@app.get("/api/health")
def health():
    return {"ok": True, "time": datetime.utcnow().isoformat()+"Z"}

if __name__ == "__main__":
    import sys
    # Railway sets PORT env; default 5000 locally
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
