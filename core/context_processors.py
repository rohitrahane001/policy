import os

from django.conf import settings

_ASSETS = ["css/style.css", "js/main.js"]


def _asset_version():
    """Changes whenever style.css or main.js is edited, so the browser never uses an old cached copy."""
    try:
        return int(max(os.path.getmtime(os.path.join(settings.BASE_DIR, "static", a)) for a in _ASSETS))
    except OSError:
        return 1


def site_context(request):
    from .views import get_role
    return {
        "SITE_NAME": "ClaimGuard Insurance",
        "ASSET_V": _asset_version(),
        "role": get_role(request.user) if hasattr(request, "user") else None,
    }
