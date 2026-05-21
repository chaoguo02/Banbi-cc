#!/usr/bin/env python3
"""
MCP Time Server — provide time/date tools via MCP stdio protocol.

Zero external dependencies (stdlib only). Implements JSON-RPC 2.0 over stdin/stdout.

Lifecycle:
  initialize → tools/list → tools/call → ...
"""

import json
import sys
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any

# ── Tool definitions ────────────────────────────────────────────────

TOOLS = [
    {
        "name": "time_get_current",
        "description": "Get the current date and time for a given IANA timezone",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "IANA timezone name, e.g. Asia/Shanghai, America/New_York. Defaults to local time if omitted.",
                }
            },
        },
    },
    {
        "name": "time_list_timezones",
        "description": "List common IANA timezone names grouped by region",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "time_convert",
        "description": "Convert a datetime string from one timezone to another",
        "inputSchema": {
            "type": "object",
            "properties": {
                "datetime": {
                    "type": "string",
                    "description": "Datetime string in ISO-8601 or 'YYYY-MM-DD HH:mm:ss' format",
                },
                "source_timezone": {
                    "type": "string",
                    "description": "Source IANA timezone, e.g. Asia/Shanghai",
                },
                "target_timezone": {
                    "type": "string",
                    "description": "Target IANA timezone, e.g. America/New_York",
                },
            },
            "required": ["datetime", "source_timezone", "target_timezone"],
        },
    },
    {
        "name": "time_duration",
        "description": "Calculate the duration between two datetime+timezone pairs",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_datetime": {
                    "type": "string",
                    "description": "Start datetime, e.g. 2025-01-01 00:00:00",
                },
                "start_timezone": {
                    "type": "string",
                    "description": "Start timezone, e.g. Asia/Shanghai",
                },
                "end_datetime": {
                    "type": "string",
                    "description": "End datetime, e.g. 2025-01-01 10:00:00",
                },
                "end_timezone": {
                    "type": "string",
                    "description": "End timezone, e.g. America/New_York",
                },
            },
            "required": [
                "start_datetime",
                "start_timezone",
                "end_datetime",
                "end_timezone",
            ],
        },
    },
]

# ── Timezone helpers (stdlib only, no pytz) ──────────────────────────

# Approximate UTC offsets for common IANA timezones (used for display only)
COMMON_OFFSETS: dict[str, str] = {
    "UTC": "+00:00",
    "Asia/Shanghai": "+08:00",
    "Asia/Chongqing": "+08:00",
    "Asia/Urumqi": "+06:00",
    "Asia/Tokyo": "+09:00",
    "Asia/Seoul": "+09:00",
    "Asia/Singapore": "+08:00",
    "Asia/Hong_Kong": "+08:00",
    "Asia/Dubai": "+04:00",
    "Asia/Kolkata": "+05:30",
    "Asia/Bangkok": "+07:00",
    "America/New_York": "-05:00",
    "America/Chicago": "-06:00",
    "America/Denver": "-07:00",
    "America/Los_Angeles": "-08:00",
    "America/Anchorage": "-09:00",
    "America/Sao_Paulo": "-03:00",
    "Europe/London": "+00:00",
    "Europe/Paris": "+01:00",
    "Europe/Berlin": "+01:00",
    "Europe/Moscow": "+03:00",
    "Europe/Istanbul": "+03:00",
    "Australia/Sydney": "+11:00",
    "Pacific/Auckland": "+13:00",
    "Africa/Cairo": "+02:00",
}


def _utc_offset_for_timezone(tz_name: str) -> timedelta:
    """Get UTC offset for a timezone at current time (uses tzlocal fallback)."""
    try:
        import zoneinfo  # Python 3.9+

        tz = zoneinfo.ZoneInfo(tz_name)
        now = datetime.now(tz)
        return now.utcoffset() or timedelta(0)
    except Exception:
        # Fallback for zoneinfo not available: use manual approximation
        return timedelta(0)


def _format_utc_offset(tz_name: str) -> str:
    """Format UTC offset as ±HH:MM."""
    if tz_name in COMMON_OFFSETS:
        return COMMON_OFFSETS[tz_name]
    try:
        offset = _utc_offset_for_timezone(tz_name)
        total_sec = int(offset.total_seconds())
        sign = "+" if total_sec >= 0 else "-"
        abs_sec = abs(total_sec)
        hh = abs_sec // 3600
        mm = (abs_sec % 3600) // 60
        return f"{sign}{hh:02d}:{mm:02d}"
    except Exception:
        return "+00:00"


def _now_in_timezone(tz_name: str) -> datetime:
    """Get current datetime in the specified timezone."""
    try:
        import zoneinfo
        tz = zoneinfo.ZoneInfo(tz_name)
        return datetime.now(tz)
    except Exception:
        # Fallback: offset-based approximation
        return datetime.now(timezone.utc)


def _format_datetime(dt: datetime) -> str:
    """Format datetime as YYYY-MM-DD HH:mm:ss."""
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# ── Tool implementations ──────────────────────────────────────────────


def tool_get_current(args: dict[str, Any]) -> dict:
    tz_name = args.get("timezone", "UTC")
    now = _now_in_timezone(tz_name)
    offset = _format_utc_offset(tz_name)
    weekday = now.strftime("%A")
    unix_sec = int(now.timestamp())
    unix_ms = int(now.timestamp() * 1000)

    lines = [
        f"🕐 Current time in {tz_name} (UTC{offset}):",
        f"   Date: {now.strftime('%Y-%m-%d')} ({weekday})",
        f"   Time: {now.strftime('%H:%M:%S')}",
        f"   Unix: {unix_sec} (seconds), {unix_ms} (ms)",
        f"   UTC:  {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
    ]
    return {"content": [{"type": "text", "text": "\n".join(lines)}]}


def tool_list_timezones(args: dict[str, Any] | None = None) -> dict:
    groups: dict[str, list[str]] = {
        "🇨🇳 China": ["Asia/Shanghai", "Asia/Chongqing", "Asia/Urumqi"],
        "🇯🇵 Japan / Korea": ["Asia/Tokyo", "Asia/Seoul"],
        "🇺🇸 US / Canada": [
            "America/New_York",
            "America/Chicago",
            "America/Denver",
            "America/Los_Angeles",
            "America/Anchorage",
        ],
        "🇪🇺 Europe": [
            "Europe/London",
            "Europe/Paris",
            "Europe/Berlin",
            "Europe/Moscow",
            "Europe/Istanbul",
        ],
        "🌏 Asia / Pacific": [
            "Asia/Singapore",
            "Asia/Hong_Kong",
            "Asia/Dubai",
            "Asia/Kolkata",
            "Asia/Bangkok",
            "Australia/Sydney",
            "Pacific/Auckland",
        ],
        "🌍 Others": ["Africa/Cairo", "America/Sao_Paulo", "UTC"],
    }
    lines = ["Available timezones:"]
    for region, zones in groups.items():
        lines.append(f"  {region}:")
        for z in zones:
            offset = _format_utc_offset(z)
            lines.append(f"    {z}  (UTC{offset})")
    lines.append("")
    lines.append("Any valid IANA timezone name is accepted.")
    return {"content": [{"type": "text", "text": "\n".join(lines)}]}


def _parse_datetime(dt_str: str, tz_name: str) -> datetime:
    """Parse a datetime string as local time in the given timezone."""
    # Try ISO-8601 first
    try:
        dt = datetime.fromisoformat(dt_str)
        if dt.tzinfo is not None:
            return dt
    except Exception:
        pass

    # Try "YYYY-MM-DD HH:mm:ss" or "YYYY-MM-DD"
    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"]:
        try:
            dt = datetime.strptime(dt_str, fmt)
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"Cannot parse datetime: {dt_str}")

    # Attach timezone
    try:
        import zoneinfo
        dt = dt.replace(tzinfo=zoneinfo.ZoneInfo(tz_name))
    except Exception:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def tool_convert(args: dict[str, Any]) -> dict:
    dt_str = args["datetime"]
    src_tz = args["source_timezone"]
    tgt_tz = args["target_timezone"]

    dt = _parse_datetime(dt_str, src_tz)

    try:
        import zoneinfo
        target_zone = zoneinfo.ZoneInfo(tgt_tz)
        converted = dt.astimezone(target_zone)
    except Exception:
        converted = dt

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"🔄 Time conversion:\n"
                    f"   From: {_format_datetime(dt)} ({src_tz})\n"
                    f"   To:   {_format_datetime(converted)} ({tgt_tz})"
                ),
            }
        ]
    }


def tool_duration(args: dict[str, Any]) -> dict:
    start = _parse_datetime(args["start_datetime"], args["start_timezone"])
    end = _parse_datetime(args["end_datetime"], args["end_timezone"])
    diff = end - start
    abs_sec = abs(int(diff.total_seconds()))
    sign = "-" if diff.total_seconds() < 0 else ""

    days = abs_sec // 86400
    hours = (abs_sec % 86400) // 3600
    minutes = (abs_sec % 3600) // 60
    seconds = abs_sec % 60

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"⏱ Duration:\n"
                    f"   {sign}{days}d {hours}h {minutes}m {seconds}s\n"
                    f"   {sign}{abs_sec} seconds\n"
                    f"   {sign}{abs_sec * 1000} ms"
                ),
            }
        ]
    }


# ── MCP stdio transport ──────────────────────────────────────────────


def handle_request(method: str, params: dict[str, Any]) -> dict:
    if method == "initialize":
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "paicli-time-server", "version": "1.0.0"},
        }
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments", {})
        tool_map = {
            "time_get_current": tool_get_current,
            "time_list_timezones": tool_list_timezones,
            "time_convert": tool_convert,
            "time_duration": tool_duration,
        }
        handler = tool_map.get(name)
        if handler is None:
            raise ValueError(f"Unknown tool: {name}")
        return handler(args)
    # Unknown method — return empty result per MCP spec
    return {}


def main():
    for line in sys.stdin:
        trimmed = line.strip()
        if not trimmed:
            continue

        try:
            req = json.loads(trimmed)
        except json.JSONDecodeError:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {})

        # Notifications (no id) — no response needed
        if req_id is None:
            continue

        try:
            result = handle_request(method, params)
            response = {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as e:
            response = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {e}"}],
                    "isError": True,
                },
            }

        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
