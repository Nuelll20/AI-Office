"""Kompatibilitas mundur: arahkan scout.py ke office/agents/adit.py."""
from .agents.adit import MOCK_IDEAS, SYSTEM, latest_batch, run

__all__ = ["MOCK_IDEAS", "SYSTEM", "latest_batch", "run"]
