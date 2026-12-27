FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ .
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -M app
COPY --chown=10001 app app
COPY --chown=10001 migrations migrations
COPY --chown=10001 alembic.ini .
COPY --from=ui --chown=10001 /ui/dist web/dist
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","3000","--no-access-log"]
