#!/bin/sh
# Creates the isolated database used by integration tests. The API never
# connects to it at runtime; tests refuse to run against the development DB.
set -eu

createdb \
  --username="$POSTGRES_USER" \
  --owner="$POSTGRES_USER" \
  --encoding=UTF8 \
  --locale=C.UTF-8 \
  --template=template0 \
  "${POSTGRES_DB}_test"
