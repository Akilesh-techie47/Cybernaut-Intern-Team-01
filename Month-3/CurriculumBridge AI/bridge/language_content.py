"""Language-tag validation for authored content, not linguistic verification."""
from .languages import LANGUAGE_CODES

# Script checks cannot distinguish languages sharing a script.
RANGES = {'hi': (0x0900, 0x097f), 'mr': (0x0900, 0x097f),
          'te': (0x0c00, 0x0c7f), 'ta': (0x0b80, 0x0bff),
          'ml': (0x0d00, 0x0d7f), 'kn': (0x0c80, 0x0cff),
          'bn': (0x0980, 0x09ff), 'gu': (0x0a80, 0x0aff)}


def has_script(value, language):
    if not isinstance(value, str):
        return False
    if language == 'en':
        return any('a' <= c.lower() <= 'z' and c.isascii() for c in value)
    low, high = RANGES[language]
    return any(low <= ord(c) <= high and c.isalpha() for c in value)


def localized_texts(value, path, limit, required_language=None):
    from .knowledge_imports import text
    from .services import WorkflowError
    allowed = LANGUAGE_CODES - {'en', 'ta'}
    if not isinstance(value, dict) or set(value) - allowed:
        raise WorkflowError(f'{path}: invalid localized languages')
    if required_language in allowed and required_language not in value:
        raise WorkflowError(f'{path}: provide content in the declared source language')
    if set(value) - ({required_language} if required_language in allowed else set()):
        raise WorkflowError(f'{path}: localized content must match the declared source language')
    for language, content in value.items():
        text(content, f'{path}.{language}', limit)
        if not has_script(content, language):
            raise WorkflowError(f'{path}.{language}: expected script is missing')
