#!/usr/bin/env node

/**
 * MCP Time Server — provide time/date tools via MCP stdio protocol.
 *
 * Zero external dependencies. Implements the MCP stdio transport
 * (JSON-RPC 2.0 over stdin/stdout, one JSON object per line).
 *
 * Lifecycle:
 *   initialize → initialized notification → tools/list → tools/call → ...
 */

import * as readline from "node:readline";

// ── Tool definitions ────────────────────────────────────────────────

const TOOLS = [
  {
    name: "time_get_current",
    description: "Get the current date and time for a given IANA timezone",
    inputSchema: {
      type: "object",
      properties: {
        timezone: {
          type: "string",
          description:
            "IANA timezone name, e.g. Asia/Shanghai, America/New_York. Defaults to UTC if omitted.",
        },
      },
    },
  },
  {
    name: "time_list_timezones",
    description: "List common IANA timezone names grouped by region",
    inputSchema: {
      type: "object",
      properties: {},
    },
  },
  {
    name: "time_convert",
    description:
      "Convert a datetime string from one timezone to another",
    inputSchema: {
      type: "object",
      properties: {
        datetime: {
          type: "string",
          description:
            "Datetime string in ISO-8601 or 'YYYY-MM-DD HH:mm:ss' format",
        },
        source_timezone: {
          type: "string",
          description: "Source IANA timezone, e.g. Asia/Shanghai",
        },
        target_timezone: {
          type: "string",
          description: "Target IANA timezone, e.g. America/New_York",
        },
      },
      required: ["datetime", "source_timezone", "target_timezone"],
    },
  },
  {
    name: "time_duration",
    description:
      "Calculate the duration between two datetime+timezone pairs",
    inputSchema: {
      type: "object",
      properties: {
        start_datetime: {
          type: "string",
          description: "Start datetime, e.g. 2025-01-01 00:00:00",
        },
        start_timezone: {
          type: "string",
          description: "Start timezone, e.g. Asia/Shanghai",
        },
        end_datetime: {
          type: "string",
          description: "End datetime, e.g. 2025-01-01 10:00:00",
        },
        end_timezone: {
          type: "string",
          description: "End timezone, e.g. America/New_York",
        },
      },
      required: ["start_datetime", "start_timezone", "end_datetime", "end_timezone"],
    },
  },
];

// ── Tool implementations ──────────────────────────────────────────────

function handleToolCall(name, args) {
  switch (name) {
    case "time_get_current":
      return toolGetCurrent(args);
    case "time_list_timezones":
      return toolListTimezones();
    case "time_convert":
      return toolConvert(args);
    case "time_duration":
      return toolDuration(args);
    default:
      throw new Error(`Unknown tool: ${name}`);
  }
}

function toolGetCurrent({ timezone }) {
  const tz = timezone || "UTC";
  const now = new Date();
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: tz,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  const parts = formatter.formatToParts(now);
  const get = (type) => parts.find((p) => p.type === type)?.value || "";

  const dateStr = `${get("year")}-${get("month")}-${get("day")}`;
  const timeStr = `${get("hour")}:${get("minute")}:${get("second")}`;
  const weekday = new Intl.DateTimeFormat("en-US", {
    timeZone: tz,
    weekday: "long",
  }).format(now);
  const unixMs = now.getTime();
  const unixSec = Math.floor(unixMs / 1000);

  const lines = [
    `🕐 Current time in ${tz}:`,
    `   Date: ${dateStr} (${weekday})`,
    `   Time: ${timeStr}`,
    `   Unix: ${unixSec} (seconds), ${unixMs} (ms)`,
    `   UTC:  ${now.toISOString()}`,
  ];
  return { content: [{ type: "text", text: lines.join("\n") }] };
}

function toolListTimezones() {
  // Common IANA timezones used in practice
  const groups = {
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
    "🌍 Others": [
      "Africa/Cairo",
      "America/Sao_Paulo",
      "UTC",
    ],
  };

  const lines = ["Available timezones:"];
  for (const [region, zones] of Object.entries(groups)) {
    lines.push(`  ${region}:`);
    for (const z of zones) {
      const offset = timezoneOffset(z);
      lines.push(`    ${z}  (UTC${offset})`);
    }
  }
  lines.push("");
  lines.push("Any valid IANA timezone name is accepted, use TZ database names.");

  return { content: [{ type: "text", text: lines.join("\n") }] };
}

function toolConvert({ datetime, source_timezone, target_timezone }) {
  const srcDate = parseDatetime(datetime, source_timezone);
  const options = {
    timeZone: target_timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  };
  const formatter = new Intl.DateTimeFormat("en-CA", options);
  const parts = formatter.formatToParts(srcDate);
  const get = (type) => parts.find((p) => p.type === type)?.value || "";

  const result = `${get("year")}-${get("month")}-${get("day")} ${get("hour")}:${get("minute")}:${get("second")}`;

  return {
    content: [
      {
        type: "text",
        text: [
          `🔄 Time conversion:`,
          `   From: ${datetime} (${source_timezone})`,
          `   To:   ${result} (${target_timezone})`,
        ].join("\n"),
      },
    ],
  };
}

function toolDuration({ start_datetime, start_timezone, end_datetime, end_timezone }) {
  const start = parseDatetime(start_datetime, start_timezone);
  const end = parseDatetime(end_datetime, end_timezone);
  const diffMs = end - start;
  const absMs = Math.abs(diffMs);
  const sign = diffMs < 0 ? "-" : "";

  const days = Math.floor(absMs / 86400000);
  const hours = Math.floor((absMs % 86400000) / 3600000);
  const minutes = Math.floor((absMs % 3600000) / 60000);
  const seconds = Math.floor((absMs % 60000) / 1000);

  return {
    content: [
      {
        type: "text",
        text: [
          `⏱ Duration:`,
          `   ${sign}${days}d ${hours}h ${minutes}m ${seconds}s`,
          `   ${sign}${(absMs / 1000).toFixed(0)} seconds`,
          `   ${sign}${absMs} ms`,
        ].join("\n"),
      },
    ],
  };
}

// ── Helpers ──────────────────────────────────────────────────────────

function parseDatetime(datetime, timezone) {
  // Try ISO first, then treat as local datetime in the given timezone
  let d = new Date(datetime);
  if (!isNaN(d.getTime())) return d;

  // Parse "YYYY-MM-DD HH:mm:ss" as local time in the given timezone
  const match = datetime.match(
    /^(\d{4})-?(\d{2})-?(\d{2})(?:[T ](\d{2}):?(\d{2}):?(\d{2}))?/
  );
  if (!match) throw new Error(`Cannot parse datetime: ${datetime}`);

  const [, y, m, day, h = "00", min = "00", s = "00"] = match;
  const isoStr = `${y}-${m}-${day}T${h}:${min}:${s}`;
  const utcDate = new Date(isoStr + "Z");
  // Adjust for timezone offset
  const targetOffset = timezoneOffsetMinutes(timezone);
  const d2 = new Date(utcDate.getTime() + targetOffset * 60000);
  return d2;
}

function timezoneOffsetMinutes(tz) {
  const now = new Date();
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: tz,
    timeZoneName: "shortOffset",
  });
  const parts = formatter.formatToParts(now);
  const tzName = parts.find((p) => p.type === "timeZoneName")?.value || "";
  const match = tzName.match(/UTC([+-]\d+):?(\d+)?/);
  if (!match) return 0;
  const hours = parseInt(match[1], 10);
  const mins = match[2] ? parseInt(match[2], 10) : 0;
  return hours * 60 + (hours >= 0 ? mins : -mins);
}

function timezoneOffset(tz) {
  const totalMin = timezoneOffsetMinutes(tz);
  const sign = totalMin >= 0 ? "+" : "-";
  const absMin = Math.abs(totalMin);
  const hh = String(Math.floor(absMin / 60)).padStart(2, "0");
  const mm = String(absMin % 60).padStart(2, "0");
  return `${sign}${hh}:${mm}`;
}

// ── MCP stdio transport ──────────────────────────────────────────────

const rl = readline.createInterface({ input: process.stdin, terminal: false });

rl.on("line", (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;

  let request;
  try {
    request = JSON.parse(trimmed);
  } catch {
    return; // ignore malformed JSON
  }

  const { id, method, params } = request;

  // Notifications have no id — no response needed
  if (id == null) {
    return;
  }

  try {
    switch (method) {
      case "initialize": {
        respond(id, {
          protocolVersion: "2024-11-05",
          capabilities: { tools: {} },
          serverInfo: { name: "paicli-time-server", version: "1.0.0" },
        });
        break;
      }
      case "tools/list": {
        respond(id, { tools: TOOLS });
        break;
      }
      case "tools/call": {
        const result = handleToolCall(params.name, params.arguments || {});
        respond(id, result);
        break;
      }
      default: {
        respond(id, {});
        break;
      }
    }
  } catch (err) {
    respond(id, {
      content: [{ type: "text", text: `Error: ${err.message}` }],
      isError: true,
    });
  }
});

function respond(id, result) {
  const message = JSON.stringify({ jsonrpc: "2.0", id, result });
  process.stdout.write(message + "\n");
}
