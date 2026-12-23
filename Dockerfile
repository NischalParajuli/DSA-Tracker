FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

WORKDIR /app
# Keep the virtualenv outside /app so the bind mount can't hide it
# (or swap in the Windows .venv from the host).
ENV UV_PROJECT_ENVIRONMENT=/venv PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY . .
ENV PATH="/venv/bin:$PATH"

EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate && python manage.py runserver 0.0.0.0:8000"]
