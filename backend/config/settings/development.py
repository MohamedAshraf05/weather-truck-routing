"""Local development settings."""

from .base import *  # noqa: F401,F403

DEBUG = env_bool("DEBUG", True)  # noqa: F405

ALLOWED_HOSTS = env_list(  # noqa: F405
    "ALLOWED_HOSTS",
    ["localhost", "127.0.0.1", "0.0.0.0", "testserver"],
)

CORS_ALLOWED_ORIGINS = env_list(  # noqa: F405
    "CORS_ALLOWED_ORIGINS",
    [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
)

# Console email backend keeps local development free of outbound mail.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
