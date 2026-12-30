from django.db import transaction
from .india_registry_data import STATES, TERRITORIES, REGIONAL, NATIONAL, JURISDICTION_SOURCE, BOARD_DIRECTORY


def populate_registry(apps, schema_editor):
    Jurisdiction = apps.get_model('bridge', 'IndiaJurisdiction')
    Authority = apps.get_model('bridge', 'IndiaAuthority')
    Listing = apps.get_model('bridge', 'IndiaBoardListing')
    Scope = apps.get_model('bridge', 'IndiaSourceScope')
    db = schema_editor.connection.alias
    for kind, entries in [('state', STATES), ('territory', TERRITORIES)]:
        for code, name in entries:
            Jurisdiction.objects.using(db).get_or_create(code=code, defaults={
                'name': name, 'kind': kind, 'source_url': JURISDICTION_SOURCE})
    for code, names in REGIONAL.items():
        for name in names:
            authority, _ = Authority.objects.using(db).get_or_create(name=name, defaults={
                'kind': 'board', 'level': 'regional', 'website': '', 'evidence_url': BOARD_DIRECTORY,
                'evidence_note': 'Historical ministry directory listing. Current remit and school affiliation unverified.'})
            Listing.objects.using(db).get_or_create(jurisdiction_id=code, authority=authority,
                                          defaults={'source_url': BOARD_DIRECTORY})
    for name, kind, website, evidence in NATIONAL:
        Authority.objects.using(db).get_or_create(name=name, defaults={
            'kind': kind, 'level': 'national', 'website': website, 'evidence_url': evidence,
            'evidence_note': 'National body or examination. School affiliation and current availability require verification.'})
    scopes = [
        ('NCERT', None, 'Mathematics', 'Grade 6', 'en', 'First edition, April 2024',
         'https://ncert.nic.in/',
         'landing', 'Authority landing page. Scope and version require review.'),
        ('CBSE', None, 'Mathematics', 'Classes 6–10', 'en', 'January 2021',
         'https://cbseacademic.nic.in/',
         'landing', 'Authority landing page. Assessment scope requires review.'),
        ('State Common Board of School Education, Tamil Nadu', 'TN', 'All subjects', 'Standard 6', 'und',
         'Unknown', 'https://www.textbookcorp.tn.gov.in/Std6.php', 'landing',
         'Official textbook landing page. Edition, language and mathematics outcomes not verified. Samacheer Kalvi is a programme label.'),
    ]
    for name, region, subject, stage, language, edition, url, kind, note in scopes:
        Scope.objects.using(db).get_or_create(authority=Authority.objects.using(db).get(name=name), source_url=url,
            local_stage=stage, language=language, defaults={'jurisdiction_id': region, 'subject': subject,
            'edition': edition, 'source_kind': kind, 'checked_on': '2026-01-11', 'notes': note})


@transaction.atomic
def link_catalogue_scopes():
    from .india_models import IndiaSourceScope
    from .catalog_models import CatalogueEntry
    from .models import AuditEvent
    # Exact source, version, subject, language and local stage must agree.
    for scope in IndiaSourceScope.objects.filter(catalogue_entry__isnull=True):
        entries = CatalogueEntry.objects.filter(is_current=True, authority=scope.authority.name, source_url=scope.source_url,
            edition=scope.edition, subject=scope.subject, language=scope.language,
            local_stage=scope.local_stage)
        if entries.count() == 1:
            scope.catalogue_entry = entries.get()
            scope.save(update_fields=['catalogue_entry'])
            AuditEvent.objects.create(action='india.scope_link', object_ref=f'india_scope:{scope.pk}')