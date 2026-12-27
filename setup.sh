#!/bin/sh
set -eu
umask 077
if [ ! -e .env ]; then
  command -v openssl >/dev/null
  db=$(openssl rand -hex 24)
  key=$(openssl rand -base64 32 | tr '+/' '-_')
  cat .env.example > .env
  printf 'POSTGRES_PASSWORD=%s\nDATA_KEY=%s\n' "$db" "$key" >> .env
fi
mkdir -p .local
if [ ! -s .local/db-root ]; then openssl rand -hex 32 > .local/db-root; fi
docker compose build init
docker compose up -d --no-build
