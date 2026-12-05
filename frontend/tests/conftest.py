"""Hace que pytest use el settings real de Django (config.settings)."""

import os
import sys
from pathlib import Path

import django

FRONTEND_DIR = Path(__file__).resolve().parents[1]


def pytest_configure():
    if str(FRONTEND_DIR) not in sys.path:
        sys.path.insert(0, str(FRONTEND_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()