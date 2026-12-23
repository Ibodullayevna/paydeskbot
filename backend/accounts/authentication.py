from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .services import AuthService


class SessionTokenAuthentication(BaseAuthentication):
    """Bearer tokens in a header. Browsers never attach them on their own, so CSRF does not apply."""

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Sessiya noto'g'ri.")
        session = AuthService.resolve(parts[1].decode("latin-1"))
        if session is None:
            raise AuthenticationFailed("Sessiya tugagan. Qayta kiring.")
        return session.user, session

    def authenticate_header(self, request) -> str:
        return "Bearer"
