# 06 - Branch Monitoring with Uptime Kuma

A private uptime dashboard for 16+ branches, built on one Windows PC with
no admin access to the network.

## Problem

I do IT support for a company with 16+ branches, a head office (HQ) and a
factory. There was no monitoring at all. We found out a branch was offline
only when someone called. I have no admin access to the firewall, Active
Directory or the servers, so I could not install a central monitoring tool.
I had to build something private that runs only on my own work PC.

## Solution

- **Uptime Kuma 1.23** running on Node.js (no Docker), on my Windows PC.
  It listens only on `127.0.0.1:3001`, so nobody else can reach it.
- It starts at boot with a **Windows Scheduled Task** (runs as SYSTEM, a small
  `.cmd` loop restarts it if it crashes).
- A **Python script** (`import_monitors.py`) reads a CSV of devices and creates
  the monitors through the `uptime-kuma-api` library. It is safe to re-run:
  it skips monitors that already exist.
- Checks are plain **ICMP ping**. No subnet scans, no changes to the network,
  no passwords in files (login comes from environment variables).

## Design: 2 monitors per branch

Each branch is a group with two ping monitors that take **different paths**:

| Monitor | Target | Path |
|---|---|---|
| Gateway | branch router / firewall | over the branch-to-HQ link |
| RM Server | main PC/server at the branch | over a VPN (Radmin VPN) through the internet |

```mermaid
flowchart LR
    PC["HQ PC<br/>Uptime Kuma<br/>127.0.0.1:3001"]
    PC -- "HQ link" --> GA["Branch A<br/>Gateway"]
    PC -- "VPN" --> SA["Branch A<br/>RM Server"]
    PC -- "HQ link" --> GB["Branch B<br/>Gateway"]
    PC -- "VPN" --> SB["Branch B<br/>RM Server"]
    PC -. "... 16+ branches" .-> GN["Branch N<br/>Gateway + RM Server"]
```

Because the two checks use different paths, together they tell you *where*
the problem is:

| Gateway | RM Server | Most likely cause |
|---|---|---|
| DOWN | UP | Link to HQ / VPN tunnel problem (branch has internet) |
| UP | DOWN | Server/PC is off or frozen |
| DOWN | DOWN | Power or internet outage at the branch |

## Tuning

Some branches use **4G routers** and the VPN drops for a few seconds now and
then. With default settings this gave many false alerts.

- Normal devices: check every 60 s, **3 retries** (60 s apart) before DOWN.
- VPN / 4G devices: check every 60 s, **5 retries, 30 s apart**.

The script applies the VPN settings to any IP inside `VPN_NET`
(set it to your VPN's address range at the top of the script).

## Real examples (anonymized)

- **Offline for ~6 hours, nobody reported it.** A branch went offline and
  the dashboard showed it hours before anyone called IT.
- **Internet up, HQ link down for ~11 hours.** Gateway DOWN + RM Server UP:
  the branch could reach the internet but not HQ. Without the second monitor
  this would have looked like a full outage.
- **Firewall stuck at boot.** After a reboot, a branch firewall with a
  failing fan stopped at the BIOS "press F1" prompt. It stayed down until
  someone pressed the key on site.

## Results (first 2 weeks)

| Metric | Value |
|---|---|
| Branch outages of 5 minutes or more | about 60 |
| Time to flag an outage | about 3 minutes (set by the retry settings above) |
| Longest single outage | about 34 hours: HQ link down while the branch still had internet |
| Times many branches lost the HQ link at once | 10 (6 or more sites each time) |

The counts leave out times when the monitoring PC itself was off or changed
network. It runs on a laptop, so there are gaps in the data.

![Uptime Kuma dashboard with branch names replaced](screenshots/dashboard.png)

*Branch names and IPs are replaced. The factory shows red because its firewall
now blocks ping, not because it is down.*

## What the data showed

**1. "The branches are down" was really one line at HQ.**
Ten or more sites lost their HQ link in the same few minutes, twice in one
week, while HQ and the branches still had internet. That ruled out the
branches. Both times, the HQ line that carries the VPN had run out of prepaid credit.
*Proposed fix:* auto-renew that line, and add a second VPN path.

**2. One branch dropped every 12 hours.**
It looked like random faults and was treated as separate problems. Listing
every drop showed a pattern: offline at about 12:03 and 00:03, usually for 20 to 30
minutes. Real faults are random, so I asked what happens there at 12 o'clock.
The branch has no mains electricity. It runs on a generator, which is stopped
and refilled every 12 hours.
*Proposed fix:* a UPS that keeps the router and the server on during the refill.

**3. The monitor itself can lie.**
When the laptop changed network, every branch looked down at once. The fix is
to check the HQ gateway and an outside address (8.8.8.8) first: if either one
dropped too, the problem is on my side, not at the branches.

## Files

| File | What it is |
|---|---|
| `import_monitors.py` | Creates groups + ping monitors from the CSV |
| `devices.example.csv` | Example device list (fake data) |
| `screenshots/` | Dashboard screenshot, names and IPs replaced |

CSV format: `site,device,ip,type` where `type` is `router`, `nvr`, `pos` or
`server`. Rows containing `TODO` are skipped.

## How to use

```powershell
# 1. Install Node.js LTS, then Uptime Kuma 1.23.x
git clone --branch 1.23.17 --depth 1 https://github.com/louislam/uptime-kuma.git
cd uptime-kuma
npm run setup
node server/server.js --host=127.0.0.1 --port=3001
# open http://127.0.0.1:3001 and create the admin account

# 2. Install the Python library
pip install uptime-kuma-api==1.2.1

# 3. Set the login (once, then open a new terminal)
setx KUMA_USER "your-admin"
setx KUMA_PASS "your-password"

# 4. Create your device list and import
copy devices.example.csv devices.csv     # then edit it
python import_monitors.py --dry-run
python import_monitors.py
```

Why Kuma 1.23 and not 2.x: the `uptime-kuma-api` library supports
Uptime Kuma 1.x only.

## What I learned

- You can get real visibility with **no admin rights**: a ping from one PC
  is enough to start.
- **Two monitors on two different paths** are much more useful than one.
  They point to the cause, not just "branch down".
- **Tune retries per link type.** 4G and VPN links need more retries, or
  people start ignoring the alerts.
- Task Scheduler's "restart on failure" does **not** restart a program that
  crashes after it started. A small restart loop fixed that.
- Pin versions. The newest Uptime Kuma broke the Python library I depended on.
- Keep the real device list and the database **out of Git**. Only fake
  example data is published.
