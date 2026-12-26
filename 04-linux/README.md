# 04 · Linux Server

Ubuntu Server VM in VMware Workstation (home lab, not production).

## Goal
Log in with SSH keys only, and give one team a shared folder that other users can't open.

## Environment

| Item | Value |
|---|---|
| VM | Ubuntu Server 26.04 LTS, 2 GB RAM, VMware NAT |
| IP | `192.168.189.133` (DHCP) |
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

## Verification

| Test | Expected | Result | Screenshot |
|---|---|---|---|
| SSH with the key | Logs in | Pass | [01-ssh-key-login.png](screenshots/01-ssh-key-login.png) |
| SSH with the key turned off | `Permission denied (publickey)` | Pass | [02-password-login-denied.png](screenshots/02-password-login-denied.png) |
| `sshd -T` for `permitrootlogin` | `no` | Pass | [05-root-login-disabled.png](screenshots/05-root-login-disabled.png) |
| `ls -ld /srv/sales` | `drwxrws---`, group `sales` | Pass | [03-setgid-folder.png](screenshots/03-setgid-folder.png) |
| omar edits sara's file, mona lists the folder | omar can, mona is denied | Pass | [04-permissions-test.png](screenshots/04-permissions-test.png) |
