"""
Session Intelligence Engine — Tier 2
======================================
Identifies trading session (Asia/London/NY), session phase,
manipulation windows, and expansion windows.

Session Times (UTC):
  Asia:     00:00 – 08:00  (manipulation: 06:00-08:00)
  London:   08:00 – 13:00  (manipulation: 07:00-09:00, key open: 08:00)
  NY:       13:00 – 21:00  (manipulation: 12:00-14:00, key open: 13:30)
  Overlap:  13:00 – 16:00  (London + NY, highest volatility)
  Off:      21:00 – 00:00
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


# ── Session window definitions ─────────────────────────────────────────────────
# (start_hour_utc, end_hour_utc, name)
SESSION_WINDOWS = [
    (8,  13, "LONDON"),
    (13, 16, "OVERLAP"),
    (13, 21, "NEW_YORK"),
    (0,  8,  "ASIA"),
]

# Manipulation windows (UTC hours where stop hunts are most common)
MANIP_WINDOWS = [
    (6,  9),   # London pre-open hunt
    (12, 14),  # NY pre-open hunt
]

# Expansion windows (highest probability of directional moves)
EXPANSION_WINDOWS = [
    (8,  11),   # London open
    (13, 17),   # NY open + overlap
]


class SessionIntelligenceEngine:
    """
    Determines session context from current UTC time.
    No DB required — pure time-based logic.
    """

    def __init__(self, session_factory=None) -> None:
        # session_factory unused but kept for uniform interface
        self.session_factory = session_factory

    def compute(self, dt: datetime | None = None) -> dict[str, Any]:
        """
        Returns session dict matching ContextSnapshot session fields.
        dt: optional datetime (UTC). Defaults to now().
        """
        if dt is None:
            dt = datetime.now(timezone.utc)
        elif dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        hour = dt.hour + dt.minute / 60.0   # fractional UTC hour

        # Determine session
        session_name = "OFF_HOURS"
        if 13 <= hour < 16:
            session_name = "OVERLAP"
        elif 8 <= hour < 13:
            session_name = "LONDON"
        elif 13 <= hour < 21:
            session_name = "NEW_YORK"
        elif 0 <= hour < 8:
            session_name = "ASIA"

        # Session phase: OPEN (first 2h), MID, CLOSE (last 2h), MANIPULATION_WINDOW
        manipulation_window = any(s <= hour < e for s, e in MANIP_WINDOWS)
        expansion_window    = any(s <= hour < e for s, e in EXPANSION_WINDOWS)

        session_starts = {
            "ASIA": 0, "LONDON": 8, "OVERLAP": 13,
            "NEW_YORK": 13, "OFF_HOURS": 21,
        }
        session_ends = {
            "ASIA": 8, "LONDON": 13, "OVERLAP": 16,
            "NEW_YORK": 21, "OFF_HOURS": 24,
        }
        s_start = session_starts.get(session_name, 0)
        s_end   = session_ends.get(session_name, 24)
        s_dur   = max(s_end - s_start, 1)
        position = (hour - s_start) / s_dur  # 0.0 = open, 1.0 = close

        if manipulation_window:
            session_phase = "MANIPULATION_WINDOW"
        elif position < 0.25:
            session_phase = "OPEN"
        elif position > 0.80:
            session_phase = "CLOSE"
        else:
            session_phase = "MID"

        # Session pattern heuristic
        # London open after Asia = often reverses Asia direction (LONDON_REVERSAL)
        # NY open after London = often continues London direction (NY_CONTINUATION)
        session_pattern = "NONE"
        if session_name == "LONDON" and session_phase == "OPEN":
            session_pattern = "LONDON_REVERSAL_POTENTIAL"
        elif session_name == "NEW_YORK" and session_phase == "OPEN":
            session_pattern = "NY_CONTINUATION_POTENTIAL"
        elif session_name == "OVERLAP":
            session_pattern = "HIGH_VOLATILITY_OVERLAP"
        elif manipulation_window:
            session_pattern = "STOP_HUNT_WINDOW"

        return {
            "session_name":        session_name,
            "session_phase":       session_phase,
            "session_bias":        "NEUTRAL",  # set by context aggregator after HTF bias
            "manipulation_window": manipulation_window,
            "expansion_window":    expansion_window,
            "session_pattern":     session_pattern,
        }
