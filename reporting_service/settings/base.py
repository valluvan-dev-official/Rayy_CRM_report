"""
Base Django settings shared by development and production.
All environment-specific and secret values come from `.env` / real env vars —
never hardcoded here.
"""
from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(str(env_file))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "drf_spectacular",
    "django_celery_beat",
    "core",
    "accounts_app",
    "reports",
    "monitoring",
    "warehouse",
    "sync_engine",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.CorrelationIdMiddleware",
]

ROOT_URLCONF = "reporting_service.urls"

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

WSGI_APPLICATION = "reporting_service.wsgi.application"
ASGI_APPLICATION = "reporting_service.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", default="reporting_service"),
        "USER": env("POSTGRES_USER", default="reporting_service"),
        "PASSWORD": env("POSTGRES_PASSWORD", default=""),
        "HOST": env("POSTGRES_HOST", default="localhost"),
        "PORT": env("POSTGRES_PORT", default="5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Redis cache ---
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        },
    }
}

# --- Field-level encryption for OAuth secrets ---
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

# --- Zoho CRM configuration ---
ZOHO_DC = env("ZOHO_DC", default="IN")
ZOHO_CLIENT_ID = env("ZOHO_CLIENT_ID", default="")
ZOHO_CLIENT_SECRET = env("ZOHO_CLIENT_SECRET", default="")
ZOHO_INITIAL_REFRESH_TOKEN = env("ZOHO_INITIAL_REFRESH_TOKEN", default="")
ZOHO_API_VERSION = env("ZOHO_API_VERSION", default="v8")

# --- Power BI / reporting API consumer keys ---
REPORTING_API_KEYS = env.list("REPORTING_API_KEYS", default=[])
REPORTING_API_THROTTLE_RATE = env("REPORTING_API_THROTTLE_RATE", default="100/minute")

# --- Admin sync-control API keys (distinct from REPORTING_API_KEYS — see
# sync_engine/authentication.py for why these must never overlap) ---
ADMIN_API_KEYS = env.list("ADMIN_API_KEYS", default=[])
ADMIN_API_THROTTLE_RATE = env("ADMIN_API_THROTTLE_RATE", default="30/minute")

# --- Cache TTLs (seconds) ---
CACHE_TTL_RECORDS = env.int("CACHE_TTL_RECORDS", default=300)
CACHE_TTL_METADATA = env.int("CACHE_TTL_METADATA", default=3600)
CACHE_TTL_USERS = env.int("CACHE_TTL_USERS", default=1800)

# --- Celery ---
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
CELERY_BEAT_SCHEDULE = {
    "refresh-oauth-tokens": {
        "task": "tasks.token_tasks.refresh_oauth_tokens",
        "schedule": timedelta(minutes=10),
    },
    "sync-metadata": {
        "task": "tasks.sync_tasks.sync_metadata",
        "schedule": timedelta(hours=1),
    },
    "sync-fields": {
        "task": "tasks.sync_tasks.sync_fields",
        "schedule": timedelta(hours=1),
    },
    "sync-crm-statistics": {
        "task": "tasks.sync_tasks.sync_crm_statistics",
        "schedule": timedelta(minutes=30),
    },
    "clean-expired-cache": {
        "task": "tasks.cache_tasks.clean_expired_cache",
        "schedule": timedelta(hours=6),
    },
    "health-check": {
        "task": "monitoring.tasks.health_check_task",
        "schedule": timedelta(minutes=5),
    },
    # --- Warehouse sync engine ---
    "incremental-leads": {
        "task": "tasks.warehouse_sync_tasks.run_incremental_sync",
        "schedule": timedelta(minutes=5),
        "args": ("leads",),
    },
    "incremental-contacts": {
        "task": "tasks.warehouse_sync_tasks.run_incremental_sync",
        "schedule": timedelta(minutes=5),
        "args": ("contacts",),
    },
    "incremental-deals": {
        "task": "tasks.warehouse_sync_tasks.run_incremental_sync",
        "schedule": timedelta(minutes=5),
        "args": ("deals",),
    },
    "metadata-sync-hourly": {
        "task": "tasks.warehouse_sync_tasks.run_metadata_sync",
        "schedule": timedelta(hours=1),
    },
    "daily-full-validation": {
        "task": "tasks.data_quality_tasks.run_daily_validation",
        "schedule": crontab(hour=2, minute=0),
    },
    "weekly-integrity-check": {
        "task": "tasks.data_quality_tasks.run_weekly_integrity_check",
        "schedule": crontab(hour=3, minute=0, day_of_week=0),
    },
    "monthly-cleanup": {
        "task": "tasks.data_quality_tasks.run_monthly_cleanup",
        "schedule": crontab(hour=4, minute=0, day_of_month=1),
    },
}

# --- Django REST Framework ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.authentication.ApiKeyAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "reports": REPORTING_API_THROTTLE_RATE,
        "admin_sync": ADMIN_API_THROTTLE_RATE,
    },
    "EXCEPTION_HANDLER": "core.exceptions.reporting_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 50,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Zoho Reporting Service API",
    "DESCRIPTION": (
        "Standalone enterprise middleware exposing normalized Zoho CRM data "
        "to Power BI and other BI tools via secure JSON REST APIs."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# --- Structured logging ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "mask_secrets": {
            "()": "core.logging.SensitiveDataFilter",
        },
    },
    "formatters": {
        "json": {
            "()": "core.logging.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["mask_secrets"],
        },
    },
    "root": {
        "handlers": ["console"],
        "level": env("DJANGO_LOG_LEVEL", default="INFO"),
    },
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "reporting_service": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
