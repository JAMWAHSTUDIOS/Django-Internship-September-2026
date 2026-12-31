from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from accounts.models import User


def role_required(*roles):
    """Allow access only to users with a matching role; return HTTP 403 otherwise."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            if request.user.is_platform_admin and User.Role.ADMIN in roles:
                return view_func(request, *args, **kwargs)
            if request.user.role in roles:
                return view_func(request, *args, **kwargs)
            return render(request, 'errors/403.html', status=403)

        return _wrapped

    return decorator
