# Database connection handoff

Supabase documents direct connections for IPv6 networks and the shared session
pooler on port 5432 for IPv4. Render documents its outbound IPv6 limitation.
Copy the exact session host from the dashboard Connect panel. This application
accepts the Mumbai session host only. Do not use port 6543.

Official references
- https://supabase.com/docs/guides/database/connecting-to-postgres
- https://render.com/articles/how-to-connect-a-render-service-to-supabase-postgres

Set these values privately in the service environment. Never put passwords or
connection strings in Git, chat, logs or screenshots.

- CB_DB_PROVIDER=supabase
- CB_DB_MODE=session
- CB_PROJECT_REF=the dedicated project reference
- CB_DB_POOLER_HOST=aws-0-ap-south-1.pooler.supabase.com
- CB_DB_HOST=the same verified session host
- CB_DB_PORT=5432 and CB_DB_NAME=postgres
- CB_DB_RUNTIME_ROLE=the restricted runtime role name
- CB_DB_USER=runtime role followed by a dot and the project reference
- CB_DB_PASSWORD=the runtime role password, entered privately
- CB_DB_SCHEMA=the approved private application schema
- CB_DB_SSLMODE=verify-full
- CB_DB_SSLROOTCERT=path to the trusted CA file mounted privately

For direct mode set CB_DB_MODE=direct, CB_DB_HOST to db.<project-ref>.supabase.co
and CB_DB_USER to the runtime role alone. This requires working IPv6 or an
appropriate provider connection option. No transaction pooler is accepted.

For an owner-operated read-only inspection, set the non-password environment
values above locally and run python -m scripts.read_only_pg_probe. Enter the
password at the masked prompt. The probe reports read-only status, schema
existence and elevated role flags. A missing schema is a stop condition.
These checks do not prove project ownership, effective grants or RLS safety.

Before bootstrap, verify the dashboard project and backup/restore procedure.
Have an authorized DBA create distinct migration-owner and runtime roles.
Review the private schema and role SQL templates in the development project
with the DBA. Runtime must not own tables, inherit elevated roles or bypass
RLS. Rehearse schema creation, migrations and grants on disposable PostgreSQL
first. Review grants, default privileges, policies and role memberships.
Apply production changes only in a separately approved migration window.
Startup runs migrate --check only. Verify readiness and retain a compatible
previous application revision for rollback. Stop if any check fails.
