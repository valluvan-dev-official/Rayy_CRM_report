# Zoho OAuth Setup Guide

This service uses a **Self Client** (server-to-server) Zoho OAuth application,
since there's no interactive end-user login — the Reporting Service itself is
the sole caller of the Zoho CRM API.

Data center for this deployment: **India (.in)** — `accounts.zoho.in` /
`www.zohoapis.in`. If your Zoho org is on a different DC, set `ZOHO_DC` in
`.env` accordingly (see `integrations/zoho/config.py` for supported regions).

## 1. Register a Self Client

1. Go to the [Zoho API Console](https://api-console.zoho.in) for your DC
   (`.in` here).
2. Create a new **Self Client**.
3. Note the **Client ID** and **Client Secret** — these go into `.env` as
   `ZOHO_CLIENT_ID` / are used to seed `OAuthCredential.client_secret`.

## 2. Generate a grant token

1. In the Self Client screen, under **Generate Code**, select the scopes this
   service needs, at minimum:
   - `ZohoCRM.modules.ALL` (or the specific modules: Leads, Contacts, Deals,
     Accounts, Products, Tasks, Invoices)
   - `ZohoCRM.settings.modules.READ`
   - `ZohoCRM.settings.fields.READ`
   - `ZohoCRM.users.READ`
2. Set a time duration (e.g. 10 minutes) and generate the code.
3. Copy the grant/authorization code — it is single-use and expires quickly.

## 3. Exchange the grant token for a refresh token (one-time, manual)

Run this once, from a machine with network access, **not** committed
anywhere:

```bash
curl -X POST https://accounts.zoho.in/oauth/v2/token \
  -d "grant_type=authorization_code" \
  -d "client_id=<ZOHO_CLIENT_ID>" \
  -d "client_secret=<ZOHO_CLIENT_SECRET>" \
  -d "code=<GRANT_TOKEN_FROM_STEP_2>"
```

The response contains an `access_token` (short-lived, ignore it) and a
`refresh_token` (long-lived — this is what the service will use going
forward).

## 4. Seed the encrypted credential in the database

Never put the client secret or refresh token in `.env` in plaintext long-term
beyond the initial bootstrap — they belong in the encrypted
`OAuthCredential` table. After running migrations:

```bash
python manage.py shell
```

```python
from accounts_app.models import OAuthCredential

OAuthCredential.objects.update_or_create(
    provider="zoho",
    defaults={
        "client_id": "<ZOHO_CLIENT_ID>",
        "client_secret": "<ZOHO_CLIENT_SECRET>",
        "refresh_token": "<REFRESH_TOKEN_FROM_STEP_3>",
        "dc_region": "IN",
        "is_active": True,
    },
)
```

`client_secret` and `refresh_token` are transparently encrypted at rest via
`accounts_app.fields.EncryptedTextField` (Fernet, keyed by
`FIELD_ENCRYPTION_KEY` in `.env`). Generate that key once with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 5. Verify

```bash
python manage.py shell -c "from integrations.zoho.oauth import ZohoOAuthEngine; print(ZohoOAuthEngine().force_refresh())"
```

A successful run prints a fresh access token and logs
`zoho_oauth_token_refreshed`.

## Re-authorization

If Zoho revokes the refresh token (org admin revokes access, password
policy change, etc.), every request will fail with the
`zoho_reauth_required` error code (HTTP 502). Repeat steps 1–4 with a new
grant token to restore service — no code changes are required.
