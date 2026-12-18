# Smart Clock & Advertising System

## Structure
- `app.py` — Flask backend with PostgreSQL (`base64` Data URI image storage, no Cloudinary required).
- `requirements.txt` — Python dependencies.
- `render.yaml` — Render blueprint configuration.
- `templates/index.html` — Smart display with analog clock, digital clock, date, ads carousel, and ticker.
- `templates/admin.html` — Admin dashboard.
- `templates/admin_login.html` — PIN login screen (default `2252`).

## Render Setup
1. Push all files to GitHub.
2. Set `DATABASE_URL` in Render Environment Variables.
3. Deploy and open `/` or `/admin`.
