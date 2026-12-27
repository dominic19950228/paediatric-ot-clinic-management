"""
Django settings for the Paediatric OT Clinic Management System.

Initial development environment: Docker Compose (web + PostgreSQL 16).
Every deployment-specific value is read from environment variables. No
credentials are hard-coded here; local development values live in the
untracked `.env` file that Docker Compose loads automatically.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _env(name: str) -> str:
    """Return a required environment variable, or fail naming only the key."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        raise ImproperlyConfigured(f"Missing required environment variable: {name}")
    return value


def _env_bool(name: str, default: bool = False) -> bool:
    """Parse a boolean environment variable such as DJANGO_DEBUG=true."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(
        f"Environment variable {name} must be a boolean value (true/false)."
    )


# ---------------------------------------------------------------------------
# Core security settings
# ---------------------------------------------------------------------------
SECRET_KEY = _env("DJANGO_SECRET_KEY")
DEBUG = _env_bool("DJANGO_DEBUG", default=False)

# Local development only: the server is published on 127.0.0.1:8000.
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

# ---------------------------------------------------------------------------
# Session and CSRF cookie settings (development and production)
# ---------------------------------------------------------------------------
# HttpOnly keeps the session cookie out of reach of client-side script,
# reducing the impact of cross-site scripting on session theft. It does not
# prevent XSS by itself.
SESSION_COOKIE_HTTPONLY = True
# SameSite=Lax limits the cookie to same-site requests and top-level
# navigations; it complements, but does not replace, CSRF validation.
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_PATH = "/"
# Secure cookies are enabled whenever DEBUG is False, so production
# deployments require HTTPS. Local HTTP development remains supported while
# DEBUG is True. The Secure attribute only controls whether the browser
# sends the cookie over HTTPS; it does not configure HTTPS itself and does
# not perform HTTP-to-HTTPS redirects.
SESSION_COOKIE_SECURE = not DEBUG
# The CSRF cookie can also be HttpOnly in this project because frontend
# clients obtain CSRF tokens from the authentication API JSON responses
# (/api/v1/auth/csrf/ and the login response) rather than reading the cookie.
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_PATH = "/"
# Same Secure-cookie policy as the session cookie: required for production
# HTTPS deployments, relaxed only for local HTTP development.
CSRF_COOKIE_SECURE = not DEBUG

# ---------------------------------------------------------------------------
# Session expiration policy
# ---------------------------------------------------------------------------
# Server-side sessions expire 30 minutes after their last activity. Saving
# the session on eligible requests refreshes that expiry, so it slides
# forward with use; activity is measured in HTTP requests, and background
# requests such as polling or prefetching may also refresh it.
SESSION_COOKIE_AGE = 30 * 60
SESSION_SAVE_EVERY_REQUEST = True
# Ask the browser for a session cookie instead of a persistent one. Browser
# session restoration features may still preserve cookies, so this is a
# request to the browser, not a guarantee of server-side invalidation.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# ---------------------------------------------------------------------------
# Applications and middleware
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "config.apps.SuperuserOnlyAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "clinic",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database — PostgreSQL only, no SQLite fallback
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _env("POSTGRES_DB"),
        "USER": _env("POSTGRES_USER"),
        "PASSWORD": _env("POSTGRES_PASSWORD"),
        "HOST": _env("POSTGRES_HOST"),
        "PORT": _env("POSTGRES_PORT"),
    }
}

# ---------------------------------------------------------------------------
# Authentication — Django's standard auth.User (no custom user model)
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "auth.User"

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

if DEBUG:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"].append(
        "rest_framework.renderers.BrowsableAPIRenderer"
    )

# ---------------------------------------------------------------------------
# Internationalization — clinic operates on Sydney local time, stored in UTC
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-au"
TIME_ZONE = "Australia/Sydney"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files and primary keys
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
