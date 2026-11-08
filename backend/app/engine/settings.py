import json
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

# Single source of truth for valid keys and their defaults. A key absent from
# the table means "default"; the table only ever holds user overrides.
DEFAULTS = {
    "kanji_pace": 7,                                            # spec 6: 3-15
    "register_mix": {"polite": 0.6, "casual": 0.25, "keigo": 0.15},  # spec 7
    "kana_weak_rows": [],                                       # first-run kana check
    "furigana_mode": "unknown",
    "romaji_mode": "unknown",
    "tts_speed": 1.0,
    "tts_speaker": 1,
    "timezone": "America/New_York",
}


def get_setting(conn, key):
    if key not in DEFAULTS:
        raise KeyError(key)
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return DEFAULTS[key] if row is None else json.loads(row["value"])


def set_setting(conn, key, value):
    if key not in DEFAULTS:
        raise KeyError(key)
    conn.execute(
        "INSERT INTO settings(key,value) VALUES (?,?)"
        " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)))
    conn.commit()


def local_date(conn, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(ZoneInfo(get_setting(conn, "timezone"))).date()


def week_start_utc(conn, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    zone = ZoneInfo(get_setting(conn, "timezone"))
    local = now.astimezone(zone)
    monday = local.date() - timedelta(days=local.weekday())
    return datetime.combine(monday, time.min, tzinfo=zone).astimezone(timezone.utc)
