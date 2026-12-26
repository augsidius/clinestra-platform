"""The Clinestra platform: API, sign-in, patient portal, consent forms and clinical notes on the ``clinestra`` SDK.

    from clinestra_platform import create_app
    app = create_app()          # reads .env, or run: clinestra-platform serve --dev
"""
from ._version import __version__
from .app import create_app
from .auth import APIKeyAuth, DevHeaderAuth

__all__ = ["__version__", "create_app", "APIKeyAuth", "DevHeaderAuth"]
