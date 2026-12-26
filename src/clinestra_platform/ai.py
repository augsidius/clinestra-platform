"""The one place the platform touches the AI agents. Everything works without them.

Install the ``clinestra-agents`` repository next to this one to turn them on. ``CLINESTRA_AI=0`` turns them off.
"""
from __future__ import annotations

import importlib
import importlib.util
import os

__all__ = ["enabled", "module"]


def enabled() -> bool:
    return os.environ.get("CLINESTRA_AI", "1") != "0" and importlib.util.find_spec("clinestra_agents") is not None


def module(name: str):
    """``clinestra_agents.<name>``. Raises ``LookupError`` when the agents are not installed or are switched off."""
    if not enabled():
        raise LookupError("The AI agents are not installed or are switched off. See clinestra-agents.")
    return importlib.import_module(f"clinestra_agents.{name}")
