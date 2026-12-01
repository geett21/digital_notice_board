"""Small host diagnostics for requests reaching the Django application."""

import logging

from django.core.exceptions import DisallowedHost


logger = logging.getLogger('noticeboard.host')


class HostDiagnosticMiddleware:
    """Log host validation failures before Django turns them into HTTP 400."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_host = request.META.get('HTTP_HOST', '')
        try:
            validated_host = request.get_host()
        except DisallowedHost as exc:
            logger.warning(
                'Rejected request host: HTTP_HOST=%r SERVER_NAME=%r '
                'settings_module=%r allowed_hosts=%r reason=%s',
                raw_host,
                request.META.get('SERVER_NAME', ''),
                __import__('django.conf', fromlist=['settings']).settings.SETTINGS_MODULE,
                __import__('django.conf', fromlist=['settings']).settings.ALLOWED_HOSTS,
                exc,
            )
            raise

        logger.info(
            'Request host accepted: host=%r HTTP_HOST=%r settings_module=%r',
            validated_host,
            raw_host,
            __import__('django.conf', fromlist=['settings']).settings.SETTINGS_MODULE,
        )
        return self.get_response(request)
