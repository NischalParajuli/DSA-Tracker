# DSA-Tracker

A Django app for studying data structures and algorithms: read topic material like a book, log the questions you solve, write down your answers and come back to them on a schedule.

## Features

- **Topics:** a shared list with study material, read page by page with a contents list, arrow-key navigation and a saved reading position.
- **Questions:** title, link, difficulty, notes and your answer, with several topics and tags per question.
- **Search and filters:** by text, topic, difficulty, tag, status and importance.
- **Revision:** mark a topic or question, and it appears on the **Today** page. Each review pushes it further out (1, 3, 7, then every 21 days). You can also pick a date yourself.
- **Progress:** completion by difficulty and topic, the last seven days, and recent solves.
- **Markdown** with highlighted code in notes, answers and topic material.
- **Bulk adding:** a set of common topics, or questions from a CSV file.
- **REST API** with Swagger documentation.

## Who can do what

| | Normal user | Staff / admin |
|---|---|---|
| Read topics | Yes | Yes |
| Add, edit and delete topics and their material | No | Yes |
| Add and manage their own questions | Yes | Yes |
| Tick off and mark topics for themselves | Yes | Yes |

Questions, answers, ticks and revision dates are private to each user. Topics are visible to everyone who is signed in.

## Tech stack

Python 3.14, Django 6.1, PostgreSQL 17, Django REST Framework, drf-spectacular, plain HTML, CSS and JavaScript, Docker Compose, [uv](https://docs.astral.sh/uv/).

## Getting started

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose.

1. Clone the repository.

   ```bash
   git clone https://github.com/NischalParajuli/DSA-Tracker.git
   cd DSA-Tracker
   ```

2. Copy the example environment file.

   ```bash
   cp .env.example .env
   ```

3. Fill in `.env`:

   ```ini
   POSTGRES_DB=dsa_tracker
   POSTGRES_USER=dsa_user
   POSTGRES_PASSWORD=choose-a-password
   POSTGRES_HOST=localhost
   POSTGRES_PORT=5433
   SECRET_KEY=a-long-random-string
   ```

   To generate a secret key:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```

4. Start the app. Database migrations run automatically.

   ```bash
   docker compose up -d --build
   ```

5. Create an admin account, so that someone can add topics.

   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

Open <http://localhost:8000>. Other people can register at `/signup/`.

To stop the app, run `docker compose down`. Your data is kept.

### Running Django outside Docker

With [uv](https://docs.astral.sh/uv/) installed, you can run only the database in Docker:

```bash
docker compose up -d db
uv run python manage.py migrate
uv run python manage.py runserver
```

## Writing topic material

Sign in as an admin, open a topic and choose **Add material**. It is written in Markdown.

- Each `#` or `##` heading starts a new page.
- A `---` line with a blank line above it forces a page break.
- Long sections are split automatically.
- Put code between ```` ```python ```` and ```` ``` ```` lines to highlight it.

## Importing questions

Open **Import** and upload a UTF-8 CSV file. Only `title` is required. Separate several topics or tags with semicolons.

```csv
title,difficulty,topics,tags,url,notes
Two Sum,easy,Arrays;Hashing,blind75,https://leetcode.com/problems/two-sum/,Use a dictionary
```

Questions whose titles you already have are skipped. A normal user can only refer to topics that already exist; an admin's import creates missing ones.

## API

Sign in on the website, then open <http://localhost:8000/api/docs/>. The API uses your browser session.

| Endpoint | Purpose |
|---|---|
| `/api/topics/` | Read topics (admins can also change them) |
| `/api/topics/{id}/progress/` | Tick or mark a topic for yourself |
| `/api/topics/{id}/reviewed/` | Record a revision of a topic |
| `/api/questions/` | List, search and add your questions |
| `/api/questions/{id}/` | View, update or delete a question |
| `/api/questions/{id}/reviewed/` | Record a revision of a question |
| `/api/schema/` | OpenAPI schema |

## Tests

```bash
docker compose exec web python manage.py test problems
```

## Project layout

```text
config/              Django settings and URLs
problems/            Models, views, forms, API, importer, book reader and tests
templates/           HTML templates
static/              CSS and JavaScript
docker-compose.yml   PostgreSQL and the web app
```

## Before deploying

This setup is for local development. It runs Django's development server with `DEBUG` on, and the web port is only reachable from your own machine. A public deployment needs `DEBUG` off, `ALLOWED_HOSTS` set, a production server, HTTPS and database backups.
