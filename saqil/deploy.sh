#!/usr/bin/env bash
# First run and updates on the server:  bash saqil/deploy.sh
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  password=$(python3 -c 'import secrets;print(secrets.token_urlsafe(18))')
  (umask 077; printf 'SAQIL_PASSWORD=%s\nSAQIL_MAX_MB=500\n' "$password" > .env)
  echo "==> كلمة المرور (احفظها): $password"
fi
sudo docker compose up -d --build
echo "✔ صَقْل شغال"
