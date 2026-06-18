# KanMind Backend

A Django REST Framework backend for the KanMind frontend.

## Features

- Token-based authentication
- Board CRUD with membership management
- Task CRUD with assignee/reviewer support
- Task comments
- Email lookup endpoint for inviting board members
- CORS enabled for the frontend

## Tech stack

- Python 3.11+
- Django 5.1
- Django REST Framework
- SQLite for local development

## Setup

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

## Authentication

The API uses DRF token authentication.
Send the header:

```http
Authorization: Token <your-token>
```

## API overview

### Auth
- `POST /api/registration/`
- `POST /api/login/`
- `GET /api/email-check/?email=...`

### Boards
- `GET /api/boards/`
- `POST /api/boards/`
- `GET /api/boards/<id>/`
- `PATCH /api/boards/<id>/`
- `DELETE /api/boards/<id>/`

### Tasks
- `GET /api/tasks/assigned-to-me/`
- `GET /api/tasks/reviewing/`
- `POST /api/tasks/`
- `PATCH /api/tasks/<id>/`
- `DELETE /api/tasks/<id>/`
- `GET /api/tasks/<id>/comments/`
- `POST /api/tasks/<id>/comments/`
- `DELETE /api/tasks/<id>/comments/<comment_id>/`

## Notes

- `db.sqlite3` is intentionally not committed.
- The project name is `core` as required by the checklist.
- The app is split into `kanmind_app/api/` for serializers, views, URLs, and permissions.
