# Progress Log

## Week 7 Day 4 (26 Dec 2026): SSH and permissions
- Ubuntu Server VM: SSH key login, password and root login disabled
- Users sara, omar, mona; shared folder /srv/sales with setgid (2770) for the sales group
- Tested: key login works, password login refused, omar can edit sara's file, mona is denied
- Next: nginx, systemctl, journalctl, ufw
