# dns-drift-watch

Snapshot authoritative DNS records for your domains, diff them on every tick, and alert when something changes that you didn't change.

## Why

Most DNS monitoring is uptime monitoring — "does the record resolve?". That misses the threat models that actually hurt:

- **Registrar account compromise** silently swapping NS records.
- **Terraform/Pulumi drift** where someone clicks the registrar UI and the IaC repo no longer reflects reality.
- **MX record hijacking** redirecting mail through a third party for a few hours.
- **Forgotten CAA records** letting an attacker mint a cert via a CA you don't use.

`dns-drift-watch` runs as a small daemon, queries the domain's **authoritative** nameservers directly (bypassing caching resolvers), and keeps a SQLite time-series of every record. When the observed set diverges from the stored set, it fires an alert and logs the diff. NS, MX, CAA, DNSKEY and DS changes are marked critical by default.

## Install

```bash
git clone https://github.com/AliBassam/dns-drift-watch
cd dns-drift-watch
pip install -r requirements.txt
cp config.example.yml config.yml
$EDITOR config.yml
```

Requires Python 3.10+.

## Usage

```bash
# seed initial state without firing alerts (recommended on first run)
python -m dns_drift_watch -c config.yml once --seed

# single poll
python -m dns_drift_watch -c config.yml once

# daemon mode (poll forever at config.interval_seconds)
python -m dns_drift_watch -c config.yml run

# inspect current snapshot
python -m dns_drift_watch -c config.yml status

# show recent drift events
python -m dns_drift_watch -c config.yml history --limit 100
```

## Config

See [`config.example.yml`](config.example.yml). Minimal:

```yaml
interval_seconds: 900
domains:
  - name: example.com
    types: [A, AAAA, MX, TXT, NS, CAA]
alerts:
  stdout:
    enabled: true
  telegram:
    enabled: true
    # falls back to env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
```

Supported alert channels: stdout, Telegram, generic JSON webhook.

## How it works

1. For each domain, resolve its NS records via the system resolver.
2. Resolve each NS hostname to an IP.
3. Send the record-type query (A / MX / etc.) **directly** to each authoritative IP via UDP.
4. Normalize each rdata to canonical string form.
5. Diff against the stored set in SQLite. Added/removed values get logged to the `events` table and dispatched as alerts.

The SQLite schema is intentionally minimal:

- `records(domain, rtype, value, first_seen, last_seen)` — current state.
- `events(ts, domain, rtype, change, value)` — every add/remove ever observed.
- `ticks(ts, domain, rtype, nameserver, ok, error)` — per-poll observability.

## systemd

Example unit at [`contrib/dns-drift-watch.service`](contrib/dns-drift-watch.service).

## License

MIT — see [`LICENSE`](LICENSE).
