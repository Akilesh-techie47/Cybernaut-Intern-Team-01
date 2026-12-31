"""One publisher-licensed workbook, separate from imported catalogue records."""
import hashlib
from functools import lru_cache
from urllib.request import ProxyHandler, Request, build_opener

from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from .pages import language_context
from .private_resources import NoRedirect


PDF_URL = 'https://www.uen.org/emedia/resources/MSM/7Ch1Student_Workbook.pdf'
PDF_SIZE = 3_133_108
PDF_SHA256 = '6152e5c58e979943d73d81ac74ad89de505ea28c62bc70dbe470f8b1ed6422d9'
TITLE = 'Grade 7 Student Workbook · Chapter 1'


@lru_cache(maxsize=1)
def workbook_bytes():
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(PDF_URL, headers={'Accept': 'application/pdf'})
    with opener.open(request, timeout=10) as upstream:
        if (upstream.status != 200 or upstream.headers.get_content_type() != 'application/pdf'
                or upstream.headers.get('Content-Encoding')
                or upstream.headers.get('Content-Length') != str(PDF_SIZE)):
            raise ValueError('Publisher response does not match the reviewed PDF')
        data = upstream.read(PDF_SIZE + 1)
    if (len(data) != PDF_SIZE or not data.startswith(b'%PDF-')
            or hashlib.sha256(data).hexdigest() != PDF_SHA256):
        raise ValueError('Publisher file does not match the reviewed edition')
    return data


@require_GET
def read_open_workbook(request):
    return render(request, 'bridge/pdf_book.html', {
        **language_context(request), 'title': TITLE,
        'pdf_content_url': reverse('open-workbook-content'),
        'publisher_pdf_url': PDF_URL,
        'license_url': 'https://creativecommons.org/licenses/by/3.0/',
    })


@require_GET
def open_workbook_content(request):
    try:
        data = workbook_bytes()
    except (OSError, ValueError):
        return HttpResponse('The reviewed PDF is temporarily unavailable. Use the publisher link.',
                            status=503, headers={'Cache-Control': 'no-store'})
    return HttpResponse(data, content_type='application/pdf', headers={
        'Content-Disposition': 'attachment; filename="utah-grade-7-workbook-chapter-1.pdf"',
        'Cache-Control': 'public, max-age=3600',
        'X-Content-Type-Options': 'nosniff',
    })
