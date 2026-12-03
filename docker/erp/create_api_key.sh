#!/usr/bin/env bash
# Create an Odoo API key for the admin user and store it in .env as ODOO_API_KEY.
# Import scripts use it for Odoo's JSON-2 API. The key is never printed.
# Run on the dev VM, in docker/erp:   bash create_api_key.sh
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a

if grep -q '^ODOO_API_KEY=' .env; then
  echo "ODOO_API_KEY already in .env; delete that line to create a new key."
  exit 0
fi

line=$(docker compose run --rm -T odoo odoo shell -d "$ODOO_DB" --no-http 2>/dev/null <<'PY' | grep '^KEY=' || true
from datetime import timedelta
from odoo import fields
admin = env.ref("base.user_admin")
key = env["res.users.apikeys"].with_user(admin)._generate(
    None, "import script", fields.Datetime.now() + timedelta(days=90))
env.cr.commit()
print("KEY=" + key)
PY
)

if [ -z "$line" ]; then
  echo "Could not create the API key (see: docker compose logs odoo)" >&2
  exit 1
fi
umask 077
echo "ODOO_API_KEY=${line#KEY=}" >> .env
echo "ODOO_API_KEY added to .env (valid 90 days)"
