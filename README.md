# Smart Clock (Render + PostgreSQL + Cloudinary)

## محتويات المجلد
- `app.py`
- `requirements.txt`
- `templates/display.html`
- `templates/admin.html`

## النشر على Render
1. ارفع محتوى المجلد إلى GitHub.
2. أنشئ Web Service على Render:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
3. أضف متغيرات البيئة:
   - `DATABASE_URL`
   - `CLOUDINARY_CLOUD_NAME`
   - `CLOUDINARY_API_KEY`
   - `CLOUDINARY_API_SECRET`
   - `ADMIN_PIN` (الافتراضي: `2252`)
   - `SECRET_KEY`
