import unittest
from config.db_guard import validate_database


class DatabaseGuardTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(CB_DB_SCHEMA='cb_private', CB_PROJECT_REF='a'*20, CB_DB_RUNTIME_ROLE='cb_runtime',
            CB_DB_MODE='session', CB_DB_POOLER_HOST='aws-0-ap-south-1.pooler.supabase.com',
            CB_DB_HOST='aws-0-ap-south-1.pooler.supabase.com', CB_DB_USER='cb_runtime.'+'a'*20,
            CB_DB_NAME='postgres', CB_DB_SSLMODE='verify-full', CB_DB_SSLROOTCERT='ca.pem')

    def test_modes_and_denials(self):
        validate_database(self.env)
        for key, value in [('CB_DB_PORT','6543'), ('CB_DB_USER','postgres.'+'a'*20),
            ('CB_DB_HOST','evil.example'), ('CB_DB_SSLMODE','require'), ('CB_PROJECT_REF','b'*20)]:
            with self.assertRaises(ValueError):
                validate_database(dict(self.env, **{key:value}))
        validate_database(dict(self.env, CB_DB_MODE='direct',
            CB_DB_HOST='db.'+'a'*20+'.supabase.co', CB_DB_USER='cb_runtime'))
