# Power BI Integration Guide

Power BI never talks to Zoho, and never sees an OAuth token, client secret,
or refresh token. It only calls this service's JSON REST API with a static
API key.

`/api/reports/*` reads exclusively from a local PostgreSQL warehouse that a
background sync engine keeps up to date (see `docs/sync_engine_guide.md`) —
Power BI's refresh no longer depends on Zoho being reachable, rate-limit
headroom, or API latency. Nothing about this Power BI-facing contract (URLs,
headers, response shape below) changed when that warehouse was introduced.

## 1. Get an API key

An administrator adds a key to `REPORTING_API_KEYS` in the service's `.env`
(comma-separated list) and restarts the service. Generate a strong key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## 2. Add a Web data source in Power BI Desktop

1. **Get Data** → **Web**.
2. URL: `https://<your-reporting-service-host>/api/reports/leads`
   (swap `leads` for `contacts`, `deals`, `accounts`, `users`, `products`,
   `tasks`, `invoices`, `dashboard/sales`, or `dashboard/crm`).
3. Choose **Advanced**, and add a header:
   - Name: `X-API-Key`
   - Value: `<the key from step 1>`
4. Power BI will show the JSON response. Expand `data` into a table — each
   element is one normalized record (e.g. a Lead with `id`, `name`, `email`,
   `phone`, `company`, `owner`, `status`, `created_at`, `updated_at`).
5. Repeat for each module you want as a separate query, or combine multiple
   endpoints into one Power BI dataset with relationships (e.g. join Deals to
   Accounts on `account_name`).

## 3. Refresh behavior

- Each endpoint response includes `meta.cached` and `meta.generated_at` — use
  these to understand data freshness.
- Records are cached server-side for `CACHE_TTL_RECORDS` seconds (default
  300s / 5 minutes); metadata/users use longer TTLs. Power BI's own scheduled
  refresh interval should be set no more frequently than this TTL to avoid
  redundant load.
- The `dashboard/sales` and `dashboard/crm` endpoints return pre-aggregated
  summary objects (not arrays) — ideal for KPI cards.

## 4. Power BI Service (cloud) scheduled refresh

If publishing to the Power BI Service and using scheduled refresh:

1. Publish the report/dataset as usual.
2. In the dataset's **Settings → Data source credentials**, set the
   credential type to **Web** → **Anonymous**, and add the `X-API-Key` header
   the same way as in Desktop (via **Edit credentials** → **Advanced**).
3. Ensure the Reporting Service is reachable from the Power BI Service (public
   HTTPS endpoint, or an On-premises Data Gateway if internal-only).

## 5. Error handling

If the service returns a non-200 response, the body has the shape:

```json
{ "error": { "code": "zoho_reauth_required", "message": "..." } }
```

A `502` with `zoho_reauth_required` means Zoho authorization needs to be
re-established by an administrator (see `docs/zoho_oauth_guide.md`) — this is
never something to fix from the Power BI side.
