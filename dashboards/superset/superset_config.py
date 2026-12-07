"""Superset settings for the local market-monitor dashboard.

Loaded from /app/pythonpath. Secrets come from the environment (see .env.example); nothing
here is a credential.
"""

import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

# Superset's own metadata (users, charts, dashboards) stays in the container volume.
SQLALCHEMY_DATABASE_URI = "sqlite:////app/superset_home/superset.db?check_same_thread=false"

APP_NAME = "Airbnb Lakehouse"

# The dashboard reads a read-only DuckDB copy of gold; nobody should write through Superset.
SQLLAB_CTAS_NO_LIMIT = False
FEATURE_FLAGS = {
    "DASHBOARD_RBAC": False,
    "ENABLE_TEMPLATE_PROCESSING": False,
    "ALERT_REPORTS": False,
}

# One local user, plain HTTP on localhost.
WTF_CSRF_ENABLED = True
TALISMAN_ENABLED = False
CONTENT_SECURITY_POLICY_WARNING = False

THEME_DEFAULT = {
    "token": {
        "colorPrimary": "#0F766E",
        "colorLink": "#0F766E",
        "borderRadius": 6,
    }
}
