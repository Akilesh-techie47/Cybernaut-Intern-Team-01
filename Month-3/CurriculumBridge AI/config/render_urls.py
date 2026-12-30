"""Production route for the two collected, manifest-addressed public assets."""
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
}


@require_safe
def static_asset(request, asset):
    # No user-controlled directory lookup: only exact names recorded in the
    # build-time manifest for the two explicitly public files are accepted.
    names = {staticfiles_storage.stored_name(name): mime for name, mime in PUBLIC.items()}
    mime = names.get(asset)
    if mime is None:
        raise Http404
    try:
        stream = staticfiles_storage.open(asset, 'rb')
    except FileNotFoundError:
        raise Http404 from None
    response = FileResponse(stream, content_type=mime)
    response['Cache-Control'] = 'public, max-age=31536000, immutable'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


urlpatterns = [*existing, path('static/<path:asset>', static_asset)]
