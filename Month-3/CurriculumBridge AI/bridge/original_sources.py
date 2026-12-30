"""Coordinator-declared sources. Declarations are evidence for review, not verification."""
import re
from urllib.parse import urlsplit

from .services import WorkflowError

SCOPE_FIELDS = ('board', 'jurisdiction', 'programme', 'local_year', 'subject', 'language')


def declared_source_fields(data):
    from .knowledge_imports import text
    try:
        url = urlsplit(data.get('url', ''))
        valid = url.scheme == 'https' and url.hostname and not (url.username or url.password or url.port or url.fragment)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise WorkflowError('Use a stable HTTPS provenance URL without credentials')
    if data.get('rights_attested') not in (True, 'on'):
        raise WorkflowError('Confirm the original-content or permission declaration')
    basis = data.get('rights_basis')
    if basis not in ('original', 'permission'):
        raise WorkflowError('Choose original authorship or documented permission')
    for key, limit in [('edition', 80), ('rights_reference', 500), ('reuse_notes', 2000), ('scope_notes', 2000)]:
        text(data.get(key), key, limit)
    scope = data.get('declared_scope')
    if scope is None:
        scope = {key: data.get('scope_' + key) for key in SCOPE_FIELDS}
    if not isinstance(scope, dict) or set(scope) != set(SCOPE_FIELDS):
        raise WorkflowError('Provide all declared scope fields')
    for key, limit in zip(SCOPE_FIELDS, (60, 80, 100, 40, 80, 12)):
        text(scope[key], 'scope.' + key, limit)
    from .languages import LANGUAGE_CODES
    if scope['language'] not in LANGUAGE_CODES | {'en-ta'}:
        raise WorkflowError('Choose a supported source language')
    if not re.fullmatch(r'(Grade|Class|Year|Standard) [1-9][0-9]?', scope['local_year']):
        raise WorkflowError('Use an explicit local grade or year')
    return {'declared_scope': scope, 'rights_basis': basis, 'rights_reference': data['rights_reference']}


def validate_source_scope(source, data):
    if source.source_kind == 'official':
        from .knowledge import require_official_source
        if require_official_source(source.issuer, source.url)[1] != data['board']:
            raise WorkflowError('source_id: source does not match the programme')
    elif source.source_kind == 'declared':
        # Recheck stored declarations at preview, review and commit.
        fields = declared_source_fields({
            'url': source.url, 'rights_attested': True, 'rights_basis': source.rights_basis,
            'rights_reference': source.rights_reference, 'edition': source.edition,
            'reuse_notes': source.reuse_notes, 'scope_notes': source.scope_notes,
            'declared_scope': source.declared_scope})
        expected = {key: data.get(key, {'subject': 'Mathematics', 'language': 'en-ta'}.get(key))
                    for key in SCOPE_FIELDS}
        if fields['declared_scope'] != expected:
            raise WorkflowError('source_id: declared scope does not match curriculum')
    else:
        raise WorkflowError('Unsupported source kind')
