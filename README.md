# Smart Clock (Render + PostgreSQL + Cloudinary)

## محتويات المجلد
- `app.py`
- `requirements.txt`
- `templates/display.html`
- `templates/admin.html`

## النشر على Render
1. ارفع محتوى مجلد `smart-clock` إلى جذر المستودع على GitHub (وليس ملف ZIP).
2. تأكد من أن `templates/` مجلد حقيقي بداخله `display.html` و`admin.html`.
3. في Render:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
4. متغيرات البيئة:
   - `DATABASE_URL`
   - `CLOUDINARY_CLOUD_NAME`
   - `CLOUDINARY_API_KEY`
   - `CLOUDINARY_API_SECRET`
   - `ADMIN_PIN` (الافتراضي: `2252`)
   - `SECRET_KEY`
