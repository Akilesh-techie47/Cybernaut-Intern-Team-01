"""Optional private storage access. Only Django can request a short-lived URL."""
import json
import re
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from .models import LearningResource
from .services import audit
from .views import role


def valid_key(key, resource_id):
    return bool(re.fullmatch(r'resources/' + str(resource_id) + r'/[A-Za-z0-9_-]{1,100}\.(pdf|txt|html)', key))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def signed_url(resource):
    origin, bucket, secret = settings.CB_STORAGE_URL, settings.CB_STORAGE_BUCKET, settings.CB_STORAGE_SIGNING_KEY
    parsed = urlsplit(origin)
    if (parsed.scheme != 'https' or not re.fullmatch(r'[a-z0-9-]+\.supabase\.co', parsed.hostname or '')
            or parsed.username or parsed.password or parsed.port or parsed.path or parsed.query or parsed.fragment
            or not re.fullmatch(r'[a-z0-9_-]{1,63}', bucket) or not secret
            or not valid_key(resource.storage_key, resource.pk)):
        raise ValueError('Storage is not configured')
    path = '/object/sign/' + bucket + '/' + quote(resource.storage_key, safe='/')
    req = urllib.request.Request(origin + '/storage/v1' + path, data=b'{"expiresIn":60}',
        headers={'Authorization':'Bearer ' + secret, 'apikey':secret, 'Content-Type':'application/json'}, method='POST')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=5) as response:
        body = response.read(16385)
    if len(body) > 16384:
        raise ValueError('Invalid storage response')
    payload = json.loads(body)
    if not isinstance(payload, dict) or not isinstance(payload.get('signedURL'), str):
        raise ValueError('Invalid storage response')
    result = payload['signedURL']
    target = urlsplit(result)
    if (target.scheme or target.netloc or target.fragment or target.path != path
            or not target.query or len(result) > 4096):
        raise ValueError('Invalid signed URL')
    return origin + '/storage/v1' + result


@login_required
@require_POST
def download(request, pk):
    r = role(request.user)
    if r not in ('coordinator','teacher','student'):
        raise PermissionDenied
    qs = LearningResource.objects.filter(status='approved')
    if r != 'coordinator':
        qs = qs.filter(visibility='public')
    obj = get_object_or_404(qs, pk=pk)
    if obj.rights_basis not in ('original','permission') or obj.source_access not in ('original','licensed') or not obj.storage_key:
        raise PermissionDenied
    try:
        url = signed_url(obj)
    except (ValueError, OSError, urllib.error.URLError, KeyError, TypeError):
        return HttpResponse('Private resource access is unavailable.', status=503)
    audit(request.user, 'resource.download', f'resource:{obj.pk}')
    response = HttpResponseRedirect(url)
    response['Cache-Control'] = 'no-store'
    response['Referrer-Policy'] = 'no-referrer'
    return response
