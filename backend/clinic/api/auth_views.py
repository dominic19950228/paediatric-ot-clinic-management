"""Session-based authentication endpoints for the clinic REST API."""

from functools import wraps

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import CsrfViewMiddleware, get_token
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.debug import sensitive_variables
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from .auth_serializers import LoginSerializer, UserProfileSerializer


def _json_csrf_protect(view_func):
    """Enforce Django's CSRF validation and return a JSON 403 on rejection.

    DRF's SessionAuthentication only enforces CSRF for already
    authenticated users, so anonymous login attempts would bypass CSRF
    checks entirely. This runs the real CsrfViewMiddleware.process_view
    (including Origin/Referer checks) but converts its HTML rejection
    into the JSON error shape used by the rest of the auth API.
    """

    middleware = CsrfViewMiddleware(view_func)

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        rejection = middleware.process_view(request, view_func, args, kwargs)
        if rejection is None:
            return view_func(request, *args, **kwargs)
        if rejection.status_code == status.HTTP_403_FORBIDDEN:
            response = Response(
                {"detail": "CSRF verification failed."},
                status=status.HTTP_403_FORBIDDEN,
            )
            response.accepted_renderer = JSONRenderer()
            response.accepted_media_type = JSONRenderer.media_type
            response.renderer_context = {}
            return response
        return rejection

    return wrapper


@method_decorator(never_cache, name="dispatch")
class CsrfTokenView(APIView):
    """Issue a CSRF token so clients can authenticate subsequent POST requests."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        return Response({"csrfToken": get_token(request._request)})


@method_decorator(never_cache, name="dispatch")
@method_decorator(sensitive_post_parameters("password"), name="dispatch")
@method_decorator(_json_csrf_protect, name="dispatch")
class LoginView(APIView):
    """Establish a Django session for valid credentials."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    @sensitive_variables("password", "credentials")
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        credentials = serializer.validated_data
        user = authenticate(
            request._request,
            username=credentials["username"],
            password=credentials["password"],
        )
        if user is None or not user.is_active:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        login(request._request, user)

        return Response(
            {
                "user": UserProfileSerializer(user).data,
                "csrfToken": get_token(request._request),
            }
        )


@method_decorator(never_cache, name="dispatch")
class CurrentUserView(APIView):
    """Return the profile of the currently authenticated user."""

    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        return Response(UserProfileSerializer(request.user).data)


@method_decorator(never_cache, name="dispatch")
class LogoutView(APIView):
    """Invalidate the current Django session.

    CSRF protection for authenticated session users is enforced by DRF's
    SessionAuthentication during request authentication.
    """

    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)
