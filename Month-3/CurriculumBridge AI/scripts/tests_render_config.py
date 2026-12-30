import unittest
from unittest.mock import patch, mock_open
from scripts.render_start import configuration


class RenderConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(CB_SECRET_KEY='a'*50, CB_ML_TOKEN='b'*32,
            CB_DB_HOST='aws-0-ap-south-1.pooler.supabase.com', CB_DB_PROVIDER='supabase',
            CB_DB_MODE='session', CB_PROJECT_REF='a'*20, CB_DB_RUNTIME_ROLE='runtime',
            CB_DB_POOLER_HOST='aws-0-ap-south-1.pooler.supabase.com',
            CB_DB_NAME='postgres', CB_DB_USER='runtime.'+'a'*20, CB_DB_PASSWORD='synthetic',
            CB_DB_SCHEMA='cb_private', CB_DB_SSLROOTCERT='ca.pem', CB_DB_SSLMODE='verify-full',
            CB_ENV='production', CB_TRUST_PROXY_SSL='1', RENDER_EXTERNAL_HOSTNAME='demo.onrender.com')

    @patch('scripts.render_start.open', new_callable=mock_open, read_data=b'CA')
    @patch('scripts.render_start.os.path.isfile', return_value=True)
    def test_separation_and_rejections(self, _, mocked_open):
        port, web, ml = configuration(self.env)
        self.assertEqual(web['CB_ML_URL'], 'http://127.0.0.1:5100')
        self.assertNotIn('CB_DB_PASSWORD', ml)
        self.assertEqual(ml['CB_ML_TOKEN'], web['CB_ML_TOKEN'])
        for key, value in [('CB_DB_HOST','other.example'), ('CB_DB_SSLMODE','require'),
                           ('CB_TRUST_PROXY_SSL','0'), ('CB_ENV','development')]:
            with self.assertRaises(ValueError):
                configuration(dict(self.env, **{key:value}))

    @patch('scripts.render_start.open', new_callable=mock_open, read_data=b'CA')
    @patch('scripts.render_start.os.path.isfile', return_value=True)
    def test_diagnostic_codes(self, _, mocked_open):
        cases = [
            ({'CB_SECRET_KEY':''}, 'CFG_MISSING:CB_SECRET_KEY'),
            ({'CB_SECRET_KEY':'short'}, 'CFG_DJANGO_SECRET_TOO_SHORT'),
            ({'CB_ML_TOKEN':'short'}, 'CFG_ML_TOKEN_TOO_SHORT'),
            ({'CB_DB_SSLMODE':'require'}, 'CFG_TLS_MODE'),
            ({'CB_DB_HOST':'other.example'}, 'CFG_DB_HOST_OR_USER'),
            ({'CB_DB_SCHEMA':'public'}, 'CFG_DB_SCHEMA'),
            ({'CB_DB_RUNTIME_ROLE':'postgres'}, 'CFG_RUNTIME_ROLE'),
            ({'PORT':'invalid'}, 'CFG_PORT_FORMAT'),
            ({'PORT':'5100'}, 'CFG_PORT_RANGE'),
            ({'RENDER_EXTERNAL_HOSTNAME':'invalid'}, 'CFG_RENDER_HOSTNAME'),
            ({'CB_TRUST_PROXY_SSL':'0'}, 'CFG_PROXY_TLS'),
        ]
        for changes, code in cases:
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, '^'+code+'$'):
                configuration(dict(self.env, **changes))
        mocked_open.side_effect = PermissionError()
        with self.assertRaisesRegex(ValueError, '^CFG_CA_UNREADABLE$'):
            configuration(self.env)
