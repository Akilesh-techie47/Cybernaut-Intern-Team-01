"""UI language choices. Source and assessment languages are recorded separately."""
LANGUAGES = [
    ('en', 'English'), ('hi', 'हिन्दी'), ('te', 'తెలుగు'), ('ta', 'தமிழ்'),
    ('ml', 'മലയാളം'), ('kn', 'ಕನ್ನಡ'), ('bn', 'বাংলা'), ('mr', 'मराठी'), ('gu', 'ગુજરાતી'),
]
LANGUAGE_CODES = frozenset(code for code, _ in LANGUAGES)