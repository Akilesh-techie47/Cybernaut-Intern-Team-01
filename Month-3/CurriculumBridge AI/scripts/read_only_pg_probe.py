"""Interactive read-only connection inspection. Never prints credentials."""
import getpass
import os
import sys
from config.db_guard import validate_database


def main():
    env = dict(os.environ)
    try:
        validate_database(env)
        if not os.path.isfile(env['CB_DB_SSLROOTCERT']):
            raise ValueError
    except (ValueError, KeyError):
        raise SystemExit('Invalid connection configuration; check local settings.')
    import psycopg
    password = getpass.getpass('Runtime database password (hidden): ')
    try:
        with psycopg.connect(host=env['CB_DB_HOST'], port=5432, dbname='postgres',
            user=env['CB_DB_USER'], password=password, sslmode='verify-full',
            sslrootcert=env['CB_DB_SSLROOTCERT'], connect_timeout=8,
            options='-c default_transaction_read_only=on -c statement_timeout=5000') as conn:
            with conn.cursor() as cur:
                cur.execute('SHOW transaction_read_only')
                print('Read only:', cur.fetchone()[0] == 'on')
                cur.execute('SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname=%s)', (env['CB_DB_SCHEMA'],))
                print('Private schema exists:', cur.fetchone()[0])
                cur.execute('SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname=current_user')
                print('Runtime elevated privileges:', tuple(cur.fetchone()))
    except Exception:
        print('Connection or inspection failed. Check settings locally.', file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
