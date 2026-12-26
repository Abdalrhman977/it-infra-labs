# Progress Log

## Week 7 Day 4 (26 Dec 2026): SSH and permissions
- Ubuntu Server VM: SSH key login, password and root login disabled
- Users sara, omar, mona; shared folder /srv/sales with setgid (2770) for the sales group
- Tested: key login works, password login refused, omar can edit sara's file, mona is denied

## Week 7 Day 5 (26 Dec 2026): nginx, logs, firewall
- Installed nginx with a custom page; ufw allows only SSH and HTTP
- Checked addresses, routes and listening ports (ip a, ip route, ss -tulpn)
- Broke / fixed: removed a `;` from the nginx config, site went down, found it with journalctl and nginx -t
- Next: Bash backup script with cron
