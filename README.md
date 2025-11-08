# astuteanteater

Query your Wispr Flow quota usage from the command line.

## Motivation

Check how many words you've used in your Wispr Flow free tier quota (2000 words/week) without opening the app. Monitor your usage patterns, see which apps you dictate in most, and track daily usage over time.

## Installation

```bash
uv pip install -e .
```

## Usage Cheatsheet

```bash
# Show current week's usage (last 7 days)
astuteanteater

# Show usage with daily breakdown
astuteanteater --daily

# Show usage for last 20 days
astuteanteater --period 20d

# Show usage for last 20 days with daily breakdown for those 20 days
astuteanteater --period 20d --daily

# Show usage for last 30 days with daily breakdown for last 10 days
astuteanteater --period 30d --daily 10d

# Show top apps by word count
astuteanteater --apps

# Show everything for last 14 days
astuteanteater --period 14d --daily --apps

# Output as JSON
astuteanteater --out json

# Output as JSON with daily breakdown
astuteanteater --daily --out json

# Get specific values with jq
astuteanteater --out json | jq '.usage.words'
astuteanteater --out json | jq '.usage.remaining'
astuteanteater --daily --out json | jq '.daily[0].words'

# Show debug information including SQL queries
astuteanteater -vvv

# Use custom database path
astuteanteater --db /path/to/flow.sqlite
```

## Duration Format

| Format | Meaning           |
| ------ | ----------------- |
| `7d`   | 7 days            |
| `2w`   | 2 weeks (14 days) |
| `1m`   | 1 month (30 days) |
| `1y`   | 1 year (365 days) |

## JSON Output Example

```bash
astuteanteater --daily --out json
```

```json
{
  "usage": {
    "entries": 147,
    "words": 2009,
    "quota": 2000,
    "remaining": -9,
    "percent": 100,
    "is_over_quota": true
  },
  "daily": [
    {
      "date": "2025-11-08",
      "entries": 17,
      "words": 300
    },
    {
      "date": "2025-11-07",
      "entries": 6,
      "words": 133
    },
    {
      "date": "2025-11-06",
      "entries": 18,
      "words": 333
    },
    {
      "date": "2025-11-05",
      "entries": 64,
      "words": 657
    },
    {
      "date": "2025-11-04",
      "entries": 11,
      "words": 143
    },
    {
      "date": "2025-11-03",
      "entries": 29,
      "words": 443
    },
    {
      "date": "2025-11-01",
      "entries": 2,
      "words": 0
    }
  ]
}
```

## Exit Codes

- `0` - Under quota
- `1` - Over quota
- `2` - Error (database not found, invalid arguments, etc.)

## Requirements

- Python 3.12+
- macOS (Wispr Flow database location is macOS-specific)
- Wispr Flow installed

## Database Location

Default: `~/Library/Application Support/Wispr Flow/flow.sqlite`
