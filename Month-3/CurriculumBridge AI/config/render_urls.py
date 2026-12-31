"""Production route for collected public assets."""
import re

from django.contrib.staticfiles.storage import staticfiles_storage
from django.http import Http404, FileResponse
from django.urls import path
from django.views.decorators.http import require_safe

from config.urls import urlpatterns as existing

PUBLIC = {
    'bridge/site.css': 'text/css',
    'bridge/workspace.css': 'text/css',
    'bridge/workspace.js': 'text/javascript',
    'bridge/icon.svg': 'image/svg+xml',
    'bridge/book.css': 'text/css',
    'bridge/book.js': 'text/javascript',
    'bridge/pdf_book.js': 'text/javascript',
    'bridge/pdfjs/build/pdf.min.mjs': 'text/javascript',
    'bridge/pdfjs/build/pdf.worker.min.mjs': 'text/javascript',
}
PDF_DATA = re.compile(r'bridge/pdfjs/(?:cmaps|standard_fonts|wasm)/[A-Za-z0-9_.-]+\.(bcmap|pfb|ttf|wasm|js)')
PDF_MIME = {'bcmap': 'application/octet-stream', 'pfb': 'application/octet-stream',
            'ttf': 'font/ttf', 'wasm': 'application/wasm', 'js': 'text/javascript'}


@require_safe
def static_asset(request, asset):
    names = {staticfiles_storage.stored_name(name): mime for name, mime in PUBLIC.items()}
    mime = names.get(asset)
    # PDF.js requests its fonts and codecs by original filename. These must
    # be both in a known vendor directory and in the collected static manifest.
    vendor_data = bool(PDF_DATA.fullmatch(asset) and asset in staticfiles_storage.hashed_files)
    if vendor_data:
        mime = PDF_MIME[asset.rsplit('.', 1)[1]]
    if mime is None:
        raise Http404
    try:
        stream = staticfiles_storage.open(asset, 'rb')
    except FileNotFoundError:
        raise Http404 from None
    response = FileResponse(stream, content_type=mime)
    response['Cache-Control'] = 'public, max-age=3600' if vendor_data else 'public, max-age=31536000, immutable'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


urlpatterns = [*existing, path('static/<path:asset>', static_asset)]
