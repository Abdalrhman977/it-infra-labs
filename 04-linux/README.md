# 04 · Linux Server

Ubuntu Server VM in VMware Workstation (home lab, not production).

## Goal
Log in with SSH keys only, give one team a shared folder that other users can't open, run a web server behind a firewall that allows only SSH and HTTP, and back it all up daily.

## Environment

| Item | Value |
|---|---|
| VM | Ubuntu Server 26.04 LTS, 2 GB RAM, VMware NAT |
| `ens33` | `192.168.189.133/24` (NAT, DHCP), default gateway `192.168.189.2` |
| `ens37` | `192.168.10.20/24` (`labnet`, same subnet as the AD lab) |
| Client | Windows PC, PowerShell `ssh` |

## 1. SSH hardening
Created an ed25519 key pair on Windows with `ssh-keygen -t ed25519` and added the public key to `~/.ssh/authorized_keys` on the server.

`/etc/ssh/sshd_config.d/00-hardening.conf`:
```
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
```

Check the syntax, restart, then confirm the active setting:
```bash
sudo sshd -t && sudo systemctl restart ssh
sudo sshd -T | grep -i passwordauthentication
```

The file starts with `00-` because sshd uses the first value it reads, and Ubuntu's `50-cloud-init.conf` can set `PasswordAuthentication yes`.

## 2. Users and shared folder

| User | Group `sales` | Expected access to `/srv/sales` |
|---|---|---|
| sara | Yes | Read and write |
| omar | Yes | Read and write |
| mona | No | None |

```bash
sudo groupadd sales
sudo usermod -aG sales sara
sudo usermod -aG sales omar
sudo mkdir -p /srv/sales
sudo chown root:sales /srv/sales
sudo chmod 2770 /srv/sales
```

`2770`: the `2` is setgid (new files inherit the `sales` group), `7` for the owner, `7` for the group, `0` for everyone else.

## 3. nginx and firewall
```bash
sudo apt update && sudo apt install -y nginx
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx HTTP'
sudo ufw enable
```

SSH is allowed before `ufw enable`, otherwise the firewall would block new SSH connections. Incoming traffic is denied by default, so only ports 22 and 80 are open.

`sudo ss -tulpn` shows what is listening: `sshd` on 22 and `nginx` on 80. DNS (`systemd-resolve`, 53) and time sync (`chronyd`, 323) listen on loopback only.

## 4. Daily backup with cron
[`scripts/lab-backup.sh`](scripts/lab-backup.sh) packs `/srv/sales`, `/etc/nginx` and `/var/www/html` into a dated `.tar.gz`, checks that the archive can be read, keeps the newest 7 and logs `OK` or `FAILED` to `/var/log/lab-backup.log`.

`/etc/cron.d/lab-backup` (every day at 14:00):
```
0 14 * * * root /usr/local/sbin/lab-backup.sh
```

Restore one file from the latest backup:
```bash
LATEST=$(sudo ls -1r /var/backups/lab | head -1)
sudo tar -xzpf /var/backups/lab/$LATEST -C / srv/sales/day4.txt
```

**Limitation:** the backups are on the same disk as the data, so they protect against a deleted file or a bad config, not a dead disk. A real setup needs a copy on another machine and one off-site.

## Verification

| Test | Expected | Result | Screenshot |
|---|---|---|---|
| SSH with the key | Logs in | Pass | [01-ssh-key-login.png](screenshots/01-ssh-key-login.png) |
| SSH with the key turned off | `Permission denied (publickey)` | Pass | [02-password-login-denied.png](screenshots/02-password-login-denied.png) |
| `sshd -T` for `permitrootlogin` | `no` | Pass | [05-root-login-disabled.png](screenshots/05-root-login-disabled.png) |
| `ls -ld /srv/sales` | `drwxrws---`, group `sales` | Pass | [03-setgid-folder.png](screenshots/03-setgid-folder.png) |
| omar edits sara's file, mona lists the folder | omar can, mona is denied | Pass | [04-permissions-test.png](screenshots/04-permissions-test.png) |
| Open `http://192.168.189.133` from Windows | Custom page loads | Pass | [06-nginx-page.png](screenshots/06-nginx-page.png) |
| `ufw status verbose` | Deny incoming, allow 22 and 80 | Pass | [07-ufw-status.png](screenshots/07-ufw-status.png) |
| `ss -tulpn` | `sshd` on 22, `nginx` on 80 | Pass | [08-listening-ports.png](screenshots/08-listening-ports.png) |
| Run the backup 9 times | Only the newest 7 stay | Pass | [12-backup-keeps-7.png](screenshots/12-backup-keeps-7.png) |
| Delete a file, restore it from the backup | Same content, owner and group | Pass | [13-restore-test.png](screenshots/13-restore-test.png) |
| Run the backup with a source folder missing | `FAILED` in the log | Pass | [14-backup-failure-logged.png](screenshots/14-backup-failure-logged.png) |
| cron set to every minute as a test | New `OK` line each minute | Pass | [15-cron-runs.png](screenshots/15-cron-runs.png) |

## Break and fix: nginx won't start
I removed one `;` from the nginx config on purpose, then found the fault from the logs.

| Step | What I saw |
|---|---|
| Symptom | Browser: `ERR_CONNECTION_REFUSED`. `systemctl restart nginx` failed ([screenshot](screenshots/09-nginx-down.png)) |
| Diagnosis | `systemctl status`, `journalctl -u nginx` and `nginx -t` all gave `invalid parameter "listen" in /etc/nginx/sites-enabled/default:23` ([screenshot](screenshots/10-nginx-error.png)) |
| Cause | Missing `;` on the line above, `listen 80 default_server`, so nginx read the next `listen` as a parameter |
| Fix | Added the `;`, ran `nginx -t`, restarted. Service `active` and the page loads ([screenshot](screenshots/11-nginx-fixed.png)) |

## Lessons
- Run `sudo nginx -t && sudo systemctl restart nginx`. The restart only happens if the config is valid, so a typo doesn't take the site down.
- The line number in the error can be one line after the real mistake.
- A backup only counts once a restore has been tested.
- Check the server time zone before scheduling. The VM was on UTC, so I set it to `Africa/Cairo` first.
