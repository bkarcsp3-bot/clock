import base64
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, request, redirect, url_for, render_template_string, jsonify, session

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

INDEX_HTML = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>شاشة العرض الذكية</title>
<style>
  body { margin:0; background:#0b1320; color:#fff; font-family:Tahoma,Arial,sans-serif; display:flex; flex-direction:column; height:100vh; overflow:hidden; }
  .top { display:flex; justify-content:space-between; align-items:center; padding:14px 24px; background:#111d30; }
  .clock { font-size:42px; font-weight:bold; letter-spacing:2px; }
  .btn { color:#fff; background:#1f4e78; padding:8px 14px; border-radius:8px; text-decoration:none; font-size:14px; }
  .stage { flex:1; display:flex; align-items:center; justify-content:center; padding:16px; position:relative; }
  .stage img { max-width:100%; max-height:100%; border-radius:12px; object-fit:contain; box-shadow:0 10px 30px rgba(0,0,0,.45); }
  .empty { font-size:28px; color:#9fb3c8; }
  .ticker { background:#0f2537; padding:12px 0; overflow:hidden; white-space:nowrap; border-top:2px solid #234968; }
  .ticker span { display:inline-block; padding-right:100%; font-size:24px; animation:move linear infinite; }
  @keyframes move { 0%{transform:translateX(-100%)} 100%{transform:translateX(100%)} }
</style>
</head>
<body>
  <div class="top">
    <div class="clock" id="clock">--:--:--</div>
    <a class="btn" href="/admin">لوحة الأدمن</a>
  </div>
  <div class="stage" id="stage"><div class="empty">لا توجد إعلانات نشطة حالياً</div></div>
  <div class="ticker" id="tickerWrap" style="display:none"><span id="tickerText"></span></div>
<script>
let ads = [], idx = 0, adTimer = null;
function tickClock(){
  const d = new Date();
  document.getElementById('clock').textContent = d.toLocaleTimeString('ar-DZ',{hour12:false});
}
setInterval(tickClock,1000); tickClock();

function renderAd(){
  const stage = document.getElementById('stage');
  if(!ads.length){ stage.innerHTML = '<div class="empty">لا توجد إعلانات نشطة حالياً</div>'; return; }
  const ad = ads[idx % ads.length];
  stage.innerHTML = `<img src="${ad.image_url}" alt="">`;
  idx++;
}

async function loadData(){
  try{
    const r = await fetch('/api/data?_=' + Date.now());
    const data = await r.json();
    ads = data.ads || [];
    const s = data.settings || {};
    const tw = document.getElementById('tickerWrap');
    const tt = document.getElementById('tickerText');
    if(s.ticker_enabled && s.ticker_text){
      tw.style.display = 'block';
      tt.textContent = s.ticker_text;
      tt.style.animationDuration = (s.ticker_speed || 22) + 's';
    } else {
      tw.style.display = 'none';
    }
    renderAd();
    clearInterval(adTimer);
    adTimer = setInterval(renderAd, (s.ad_duration || 20) * 1000);
  }catch(e){}
}
loadData();
setInterval(loadData, 30000);
</script>
</body>
</html>"""

LOGIN_HTML = """<!doctype html>
<html lang="ar" dir="rtl">
<head><meta charset="utf-8"><title>دخول الأدمن</title>
<style>
  body{background:#0b1320;color:#fff;font-family:Tahoma,Arial,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
  form{background:#15243b;padding:28px;border-radius:12px;width:320px;display:flex;flex-direction:column;gap:12px}
  input,button{padding:10px;border-radius:8px;border:0;font-size:16px}
  button{background:#2b7a78;color:#fff;cursor:pointer}
  .err{color:#ff8a80;font-size:14px}
</style></head>
<body>
  <form method="post">
    <h3>دخول لوحة التحكم</h3>
    {% if error %}<div class="err">{{ error }}</div>{% endif %}
    <input type="password" name="pin" placeholder="أدخل الرمز" autofocus required>
    <button type="submit">دخول</button>
  </form>
</body></html>"""

ADMIN_HTML = """<!doctype html>
<html lang="ar" dir="rtl">
<head><meta charset="utf-8"><title>لوحة الأدمن</title>
<style>
  body{background:#0b1320;color:#fff;font-family:Tahoma,Arial,sans-serif;margin:0;padding:24px}
  .wrap{max-width:900px;margin:auto;display:flex;flex-direction:column;gap:20px}
  .card{background:#15243b;padding:20px;border-radius:12px}
  .row{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
  input,button,a.btn{padding:10px;border-radius:8px;border:0;font-size:15px;text-decoration:none}
  input{background:#0d1829;color:#fff;width:100%;box-sizing:border-box;margin:6px 0 12px}
  button{background:#2b7a78;color:#fff;cursor:pointer}
  .del{background:#a93226}
  .btn{background:#2e6f95;color:#fff}
  .err{background:#5c1d24;padding:12px;border-radius:8px;color:#ffd2d6}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}
  .ad{background:#0d1829;padding:10px;border-radius:10px}
  .ad img{width:100%;height:140px;object-fit:cover;border-radius:8px}
</style></head>
<body>
<div class="wrap">
  <div class="card row">
    <h2>لوحة تحكم شاشة العرض</h2>
    <div class="row">
      <a class="btn" href="/">عرض الشاشة</a>
      <a class="btn" href="/logout">خروج</a>
    </div>
  </div>
  {% if db_error %}<div class="err">{{ db_error }}</div>{% endif %}

  <form class="card" method="post" action="/admin/settings">
    <h3>الإعدادات وشريط الأخبار</h3>
    <label>مدة تبديل الإعلان (ثوانٍ)</label>
    <input type="number" name="ad_duration" value="{{ settings.get('ad_duration', 20) }}">
    <label>نص شريط الأخبار</label>
    <input type="text" name="ticker_text" value="{{ settings.get('ticker_text', '') }}">
    <label>سرعة الشريط (ثوانٍ)</label>
    <input type="number" name="ticker_speed" value="{{ settings.get('ticker_speed', 22) }}">
    <label><input type="checkbox" style="width:auto" name="ticker_enabled" {% if settings.get('ticker_enabled', True) %}checked{% endif %}> تفعيل شريط الأخبار</label><br>
    <button type="submit">حفظ الإعدادات</button>
  </form>

  <form class="card" method="post" action="/admin/upload" enctype="multipart/form-data">
    <h3>رفع إعلان جديد</h3>
    <label>العنوان</label>
    <input type="text" name="title" placeholder="إعلان">
    <label>تاريخ البداية</label>
    <input type="date" name="start_date">
    <label>تاريخ النهاية</label>
    <input type="date" name="end_date">
    <label>الصورة</label>
    <input type="file" name="image" accept="image/*" required>
    <button type="submit">رفع</button>
  </form>

  <div class="card">
    <h3>الإعلانات ({{ ads|length }})</h3>
    <div class="grid">
      {% for ad in ads %}
      <div class="ad">
        <img src="{{ ad.image_url }}" alt="">
        <div>{{ ad.title }}</div>
        <form method="post" action="/admin/delete/{{ ad.id }}">
          <button class="del" type="submit">حذف</button>
        </form>
      </div>
      {% endfor %}
    </div>
  </div>
</div>
</body></html>"""

@app.route("/")
def index():
    return render_template_string(INDEX_HTML)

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
        return render_template_string(LOGIN_HTML, error="رمز الدخول غير صحيح")

    if not session.get("is_admin"):
        return render_template_string(LOGIN_HTML, error=None)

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

    return render_template_string(ADMIN_HTML, settings=settings, ads=ads, db_error=db_error)

@app.route("/admin/settings", methods=["POST"])
def save_settings():
    if not session.get("is_admin"):
        return redirect(url_for("admin"))
    ad_duration = int(request.form.get("ad_duration", 20))
    ticker_text = request.form.get("ticker_text", "").strip()
    ticker_speed = int(request.form.get("ticker_speed", 22))
    ticker_enabled = "ticker_enabled" in request.form
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE settings
                SET ad_duration=%s, ticker_text=%s, ticker_speed=%s, ticker_enabled=%s
                WHERE id=1
            """, (ad_duration, ticker_text, ticker_speed, ticker_enabled))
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
                    INSERT INTO ads (title, start_date, end_date, image_url)
                    VALUES (%s, %s, %s, %s)
                """, (title, start_date, end_date, image_data_uri))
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