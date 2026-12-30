"""Validate explicit Supabase connection scope without resolving or logging secrets."""
import re


def validate_database(env):
    schema = env.get('CB_DB_SCHEMA', '')
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,62}', schema) or schema in ('public', 'information_schema') or schema.startswith('pg_'):
        raise ValueError('Private schema required')
    ref = env.get('CB_PROJECT_REF', '')
    role = env.get('CB_DB_RUNTIME_ROLE', '')
    mode = env.get('CB_DB_MODE', '')
    if not re.fullmatch(r'[a-z0-9]{20}', ref):
        raise ValueError('Project reference required')
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,62}', role) or role in ('postgres', 'anon', 'authenticated', 'service_role') or role.startswith(('pg_', 'supabase_')):
        raise ValueError('Restricted runtime role required')
    if env.get('CB_DB_PORT', '5432') != '5432' or env.get('CB_DB_NAME') != 'postgres':
        raise ValueError('Only database session port 5432 is supported')
    if mode == 'direct':
        host, user = 'db.' + ref + '.supabase.co', role
    elif mode == 'session':
        host = 'aws-0-ap-south-1.pooler.supabase.com'
        if env.get('CB_DB_POOLER_HOST') != host:
            raise ValueError('Confirm the regional session host')
        user = role + '.' + ref
    else:
        raise ValueError('Select direct or session mode')
    if env.get('CB_DB_HOST') != host or env.get('CB_DB_USER') != user:
        raise ValueError('Database target or role mismatch')
    if env.get('CB_DB_SSLMODE') != 'verify-full' or not env.get('CB_DB_SSLROOTCERT'):
        raise ValueError('Verified TLS and CA are required')
