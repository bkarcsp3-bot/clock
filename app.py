import base64
import os
import uuid
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, request, redirect, url_for, render_template, jsonify, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")
ADMIN_PIN = os.environ.get("ADMIN_PIN", "2252")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

ALLOWED_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}

def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

def init_db():
    if not DATABASE_URL:
        return
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY DEFAULT 1,
                    clock_duration INTEGER DEFAULT 60,
                    ad_duration INTEGER DEFAULT 20,
                    ticker_text TEXT DEFAULT '',
                    ticker_speed INTEGER DEFAULT 22,
                    ticker_enabled BOOLEAN DEFAULT TRUE
                )
            """)
            cur.execute("""
                INSERT INTO settings (id) VALUES (1)
                ON CONFLICT (id) DO NOTHING
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS ads (
                    id SERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    start_date TEXT,
                    end_date TEXT,
                    image_url TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
        conn.commit()
        try:
            with conn.cursor() as cur:
                cur.execute("ALTER TABLE ads ALTER COLUMN public_id DROP NOT NULL")
            conn.commit()
        except Exception:
            conn.rollback()
    finally:
        conn.close()

try:
    init_db()
except Exception as e:
    print(f"init_db error: {e}")

def file_to_data_uri(file_storage):
    if not file_storage or not file_storage.filename:
        return None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower()
    mime = ALLOWED_MIME.get(ext)
    if not mime:
        return None
    raw = file_storage.read()
    if not raw:
        return None
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{encoded}"

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/data")
def api_data():
    try:
        conn = get_db()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM settings WHERE id = 1")
                settings = cur.fetchone() or {}
                cur.execute("""
                    SELECT id, title, start_date, end_date, image_url
                    FROM ads
                    WHERE (start_date IS NULL OR start_date = '' OR start_date <= CURRENT_DATE::text)
                      AND (end_date IS NULL OR end_date = '' OR end_date >= CURRENT_DATE::text)
                    ORDER BY id DESC
                """)
                ads = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"settings": settings, "ads": ads, "db_error": None})
    except Exception as e:
        return jsonify({"settings": {}, "ads": [], "db_error": str(e)})

@app.route("/admin", methods=["GET", "POST"])
def admin():
    db_error = None
    if request.method == "POST" and "pin" in request.form:
        if request.form.get("pin", "").strip() == ADMIN_PIN:
            session["is_admin"] = True
            return redirect(url_for("admin"))
        return render_template("admin_login.html", error="رمز الدخول غير صحيح")

    if not session.get("is_admin"):
        return render_template("admin_login.html", error=None)

    ads, settings = [], {}
    try:
        conn = get_db()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM settings WHERE id = 1")
                settings = cur.fetchone() or {}
                cur.execute("SELECT id, title, start_date, end_date, image_url FROM ads ORDER BY id DESC")
                ads = cur.fetchall()
        finally:
            conn.close()
    except Exception as e:
        db_error = str(e)

    return render_template("admin.html", settings=settings, ads=ads, db_error=db_error)

@app.route("/admin/settings", methods=["POST"])
def save_settings():
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    clock_duration = int(request.form.get("clock_duration", 60))
    ad_duration = int(request.form.get("ad_duration", 20))
    ticker_text = request.form.get("ticker_text", "").strip()
    ticker_speed = int(request.form.get("ticker_speed", 22))
    ticker_enabled = "ticker_enabled" in request.form
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE settings
                SET clock_duration=%s, ad_duration=%s, ticker_text=%s, ticker_speed=%s, ticker_enabled=%s
                WHERE id=1
            """, (clock_duration, ad_duration, ticker_text, ticker_speed, ticker_enabled))
        conn.commit()
    finally:
        conn.close()
    return redirect(url_for("admin"))

@app.route("/admin/upload", methods=["POST"])
def upload_ad():
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    title = request.form.get("title", "").strip() or "إعلان"
    start_date = request.form.get("start_date", "").strip()
    end_date = request.form.get("end_date", "").strip()
    file = request.files.get("image") or request.files.get("file")
    try:
        image_data_uri = file_to_data_uri(file)
        if not image_data_uri:
            return redirect(url_for("admin"))
        conn = get_db()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO ads (title, start_date, end_date, image_url, public_id)
                    VALUES (%s, %s, %s, %s, %s)
                """, (title, start_date, end_date, image_data_uri, f"local_{uuid.uuid4().hex}"))
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        print(f"upload_ad error: {e}")
    return redirect(url_for("admin"))

@app.route("/admin/delete/<int:ad_id>", methods=["POST"])
def delete_ad(ad_id):
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ads WHERE id=%s", (ad_id,))
        conn.commit()
    finally:
        conn.close()
    return redirect(url_for("admin"))

@app.route("/logout")
def logout():
    session.pop("is_admin", None)
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
