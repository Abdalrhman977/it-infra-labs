"""
Import monitors from devices.csv into Uptime Kuma (1.23.x).

- One group per site; one ping monitor per row (60s interval, 3 retries).
- Devices inside VPN_NET (e.g. reached over a VPN or 4G) get more tolerant
  settings: 5 retries, 30s apart, to avoid false alerts.
- If an optional "url" column is present and filled, an HTTP monitor is added too.
- Rows containing "TODO" anywhere are skipped.
- Safe to re-run: groups/monitors that already exist (same name) are skipped.
  The script never edits or deletes monitors - do that in the Kuma web UI.

Login is read from environment variables (never stored in this file):
    KUMA_USER   Uptime Kuma username            (required)
    KUMA_PASS   Uptime Kuma password            (prompted if not set)
    KUMA_URL    default http://127.0.0.1:3001
    KUMA_TOTP   optional 2FA code, if you enabled 2FA

Usage:
    python import_monitors.py              # create missing monitors
    python import_monitors.py --dry-run    # only show what would be created
    python import_monitors.py --csv devices.example.csv --dry-run

Requires: pip install uptime-kuma-api==1.2.1   (supports Uptime Kuma 1.x only)
"""

import argparse
import csv
import getpass
import ipaddress
import os
import sys
from pathlib import Path

INTERVAL = 60        # seconds between checks
RETRIES = 3          # failed checks before marking DOWN
RETRY_INTERVAL = 60  # seconds between retries

# Address range of devices reached over a VPN / unstable link.
# Change this to your own VPN's range.
VPN_NET = ipaddress.ip_network("10.99.0.0/16")
VPN_RETRIES = 5
VPN_RETRY_INTERVAL = 30

VALID_TYPES = {"router", "nvr", "pos", "server"}


def load_rows(csv_path):
    """Read the CSV and return (valid_rows, skipped_messages)."""
    rows, skipped = [], []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        required = {"site", "device", "ip", "type"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            sys.exit(f"CSV is missing column(s): {', '.join(sorted(missing))}")
        for line_no, raw in enumerate(reader, start=2):
            row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue
            if any("TODO" in v.upper() for v in row.values()):
                skipped.append(f"line {line_no}: TODO - {row.get('site')} / {row.get('device')}")
                continue
            if not row["site"] or not row["device"]:
                skipped.append(f"line {line_no}: site or device is empty")
                continue
            try:
                ipaddress.ip_address(row["ip"])
            except ValueError:
                skipped.append(f"line {line_no}: invalid IP '{row['ip']}'")
                continue
            if row["type"].lower() not in VALID_TYPES:
                skipped.append(f"line {line_no}: unknown type '{row['type']}' "
                               f"(use {', '.join(sorted(VALID_TYPES))})")
                continue
            row["type"] = row["type"].lower()
            rows.append(row)
    return rows, skipped


def monitor_name(row):
    return f"{row['site']} - {row['device']} ({row['ip']})"


def retry_settings(ip):
    """Return (retries, retry_interval) for an IP."""
    if ipaddress.ip_address(ip) in VPN_NET:
        return VPN_RETRIES, VPN_RETRY_INTERVAL
    return RETRIES, RETRY_INTERVAL


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Import devices.csv into Uptime Kuma")
    parser.add_argument("--csv", default=str(here / "devices.csv"))
    parser.add_argument("--dry-run", action="store_true", help="show the plan, change nothing")
    args = parser.parse_args()

    rows, skipped = load_rows(args.csv)
    for msg in skipped:
        print(f"[skip] {msg}")
    print(f"{len(rows)} usable row(s), {len(skipped)} skipped.\n")

    if args.dry_run:
        for r in rows:
            retries, retry_interval = retry_settings(r["ip"])
            print(f"[plan] group '{r['site']}': PING {monitor_name(r)} "
                  f"[{retries} retries/{retry_interval}s]"
                  + (f" + HTTP {r['url']}" if r.get("url") else ""))
        return

    # Imported here so --dry-run works even without the library installed.
    from uptime_kuma_api import UptimeKumaApi, MonitorType

    url = os.environ.get("KUMA_URL", "http://127.0.0.1:3001")
    user = os.environ.get("KUMA_USER")
    if not user:
        sys.exit("Set KUMA_USER (and KUMA_PASS) first - see README.md.")
    password = os.environ.get("KUMA_PASS") or getpass.getpass(f"Kuma password for {user}: ")

    created = existed = failed = 0
    api = UptimeKumaApi(url, timeout=30)
    try:
        api.login(user, password, os.environ.get("KUMA_TOTP") or "")

        monitors = api.get_monitors()
        groups = {m["name"]: m["id"] for m in monitors if m["type"] == MonitorType.GROUP}
        existing = {m["name"] for m in monitors if m["type"] != MonitorType.GROUP}

        for row in rows:
            site = row["site"]
            if site not in groups:
                try:
                    res = api.add_monitor(type=MonitorType.GROUP, name=site)
                except Exception as e:  # skip this row, keep going
                    failed += 1
                    print(f"[FAIL] group {site}: {e}")
                    continue
                groups[site] = res["monitorID"]
                print(f"[new ] group  {site}")

            wanted = [(MonitorType.PING, monitor_name(row), {"hostname": row["ip"]})]
            if row.get("url"):
                wanted.append((MonitorType.HTTP, f"{monitor_name(row)} web", {"url": row["url"]}))

            retries, retry_interval = retry_settings(row["ip"])

            for mtype, name, target in wanted:
                if name in existing:
                    existed += 1
                    print(f"[have] {name}")
                    continue
                try:
                    api.add_monitor(
                        type=mtype,
                        name=name,
                        parent=groups[site],
                        interval=INTERVAL,
                        maxretries=retries,
                        retryInterval=retry_interval,
                        description=f"type={row['type']}",
                        **target,
                    )
                    existing.add(name)
                    created += 1
                    print(f"[new ] {name}")
                except Exception as e:  # keep going with the other rows
                    failed += 1
                    print(f"[FAIL] {name}: {e}")
    finally:
        api.disconnect()

    print(f"\nDone: {created} created, {existed} already existed, {failed} failed.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
