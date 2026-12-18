import os
from datetime import datetime
from zoneinfo import ZoneInfo
import psycopg2
from psycopg2.extras import RealDictCursor
import cloudinary
import cloudinary.uploader
from flask import Flask, render_template, request, jsonify, session, redirect, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "smart-clock-secret-2026")
ADMIN_PIN = os.environ.get("ADMIN_PIN", "2252")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
TZ = ZoneInfo("Africa/Algiers")

cloudinary.config(
    cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
    api_key=os.environ.get("CLOUDINARY_API_KEY"),
    api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
    secure=True,
)


def db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured in Render Environment.")
    url = DATABASE_URL
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg2.connect(url, sslmode="require")


def parse_date(v):
    v = (v or "").strip()
    if not v:
        return None
    try:
        return datetime.strptime(v, "%Y-%m-%d").date()
    except ValueError:
        return None


def safe_int(v, default, min_v=None, max_v=None):
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = default
    if min_v is not None:
        n = max(min_v, n)
    if max_v is not None:
        n = min(max_v, n)
    return n


def init_db():
    if not DATABASE_URL:
        return
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS settings("
                "id INT PRIMARY KEY CHECK(id=1),"
                "clock_duration INT NOT NULL DEFAULT 60,"
                "ad_duration INT NOT NULL DEFAULT 20,"
                "ticker_text TEXT NOT NULL DEFAULT '',"
                "ticker_enabled BOOLEAN NOT NULL DEFAULT TRUE,"
                "ticker_speed INT NOT NULL DEFAULT 22)"
            )
            cur.execute(
                "CREATE TABLE IF NOT EXISTS ads("
                "id SERIAL PRIMARY KEY,"
                "title TEXT NOT NULL DEFAULT '',"
                "image_url TEXT NOT NULL,"
                "public_id TEXT NOT NULL,"
                "start_date DATE,"
                "end_date DATE,"
                "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
            )
            cur.execute(
                "ALTER TABLE settings ADD COLUMN IF NOT EXISTS ticker_text TEXT NOT NULL DEFAULT ''"
            )
            cur.execute(
                "ALTER TABLE settings ADD COLUMN IF NOT EXISTS ticker_enabled BOOLEAN NOT NULL DEFAULT TRUE"
            )
            cur.execute(
                "ALTER TABLE settings ADD COLUMN IF NOT EXISTS ticker_speed INT NOT NULL DEFAULT 22"
            )
            cur.execute(
                "ALTER TABLE ads ADD COLUMN IF NOT EXISTS start_date DATE"
            )
            cur.execute(
                "ALTER TABLE ads ADD COLUMN IF NOT EXISTS end_date DATE"
            )
            cur.execute(
                "INSERT INTO settings(id,clock_duration,ad_duration,ticker_text,ticker_enabled,ticker_speed)"
                " VALUES(1,60,20,'',TRUE,22) ON CONFLICT(id) DO NOTHING"
            )
    except Exception as e:
        print("init_db error:", e)


init_db()


@app.route("/")
def display():
    return render_template("display.html")


@app.route("/api/data")
def api_data():
    default_resp = {
        "clock_duration": 60,
        "ad_duration": 20,
        "ticker_text": "",
        "ticker_enabled": True,
        "ticker_speed": 22,
        "ads": [],
    }
    if not DATABASE_URL:
        return jsonify(default_resp)
    try:
        today = datetime.now(TZ).date()
        with db() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT clock_duration, ad_duration, ticker_text, ticker_enabled, ticker_speed"
                " FROM settings WHERE id=1"
            )
            s = cur.fetchone() or default_resp
            cur.execute(
                "SELECT id, title, image_url, start_date, end_date FROM ads"
                " WHERE (start_date IS NULL OR start_date<=%s)"
                " AND (end_date IS NULL OR end_date>=%s)"
                " ORDER BY id DESC",
                (today, today),
            )
            ads = cur.fetchall()
        for a in ads:
            a["start_date"] = a["start_date"].isoformat() if a["start_date"] else None
            a["end_date"] = a["end_date"].isoformat() if a["end_date"] else None
        return jsonify({
            "clock_duration": s["clock_duration"],
            "ad_duration": s["ad_duration"],
            "ticker_text": s.get("ticker_text") or "",
            "ticker_enabled": bool(s.get("ticker_enabled", True)),
            "ticker_speed": s.get("ticker_speed") or 22,
            "ads": ads,
        })
    except Exception as e:
        print("api_data error:", e)
        return jsonify(default_resp)


@app.route("/admin", methods=["GET", "POST"])
def admin():
    err = None
    if request.method == "POST" and "pin" in request.form:
        if request.form.get("pin", "").strip() == ADMIN_PIN:
            session["is_admin"] = True
            return redirect(url_for("admin"))
        err = "رمز المرور غير صحيح"
    if not session.get("is_admin"):
        return render_template("admin.html", logged_in=False, error=err)

    s = {
        "clock_duration": 60,
        "ad_duration": 20,
        "ticker_text": "",
        "ticker_enabled": True,
        "ticker_speed": 22,
    }
    ads = []
    db_error = None
    try:
        init_db()
        with db() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT clock_duration, ad_duration, ticker_text, ticker_enabled, ticker_speed"
                " FROM settings WHERE id=1"
            )
            row = cur.fetchone()
            if row:
                s = row
            cur.execute(
                "SELECT id, title, image_url, start_date, end_date FROM ads ORDER BY id DESC"
            )
            ads = cur.fetchall()
    except Exception as e:
        db_error = f"خطأ في الاتصال بقاعدة البيانات: {e}"
        print("admin error:", e)

    return render_template("admin.html", logged_in=True, settings=s, ads=ads, db_error=db_error)


@app.route("/admin/logout")
def logout():
    session.pop("is_admin", None)
    return redirect(url_for("display"))


@app.route("/admin/settings", methods=["POST"])
def save_settings():
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    c = safe_int(request.form.get("clock_duration"), 60, 5)
    a = safe_int(request.form.get("ad_duration"), 20, 5)
    ticker_text = (request.form.get("ticker_text") or "").strip()
    ticker_enabled = request.form.get("ticker_enabled") == "on"
    ticker_speed = safe_int(request.form.get("ticker_speed"), 22, 8, 90)
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE settings SET clock_duration=%s, ad_duration=%s,"
                " ticker_text=%s, ticker_enabled=%s, ticker_speed=%s WHERE id=1",
                (c, a, ticker_text, ticker_enabled, ticker_speed),
            )
    except Exception as e:
        print("save_settings error:", e)
    return redirect(url_for("admin"))


@app.route("/admin/upload", methods=["POST"])
def upload_ad():
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    f = request.files.get("image")
    title = request.form.get("title", "").strip()
    sd, ed = parse_date(request.form.get("start_date")), parse_date(request.form.get("end_date"))
    if sd and ed and ed < sd:
        sd, ed = ed, sd
    if f and f.filename:
        try:
            up = cloudinary.uploader.upload(
                f, folder="smart-clock-ads", quality="auto", fetch_format="auto"
            )
            with db() as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO ads(title,image_url,public_id,start_date,end_date)"
                    " VALUES(%s,%s,%s,%s,%s)",
                    (title, up["secure_url"], up["public_id"], sd, ed),
                )
        except Exception as e:
            print("upload_ad error:", e)
    return redirect(url_for("admin"))


@app.route("/admin/delete/<int:ad_id>", methods=["POST"])
def delete_ad(ad_id):
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    try:
        with db() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT public_id FROM ads WHERE id=%s", (ad_id,))
            row = cur.fetchone()
            if row and row["public_id"]:
                cloudinary.uploader.destroy(row["public_id"])
            cur.execute("DELETE FROM ads WHERE id=%s", (ad_id,))
    except Exception as e:
        print("delete_ad error:", e)
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
