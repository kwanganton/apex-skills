# Troubleshooting

Start with facts, changing nothing: `sudo ./ords-diag.sh`, `systemctl status ords`, `journalctl -u ords -n 100`. Then walk inwards:

1. `curl -sI http://localhost:8080/ords/` on the server: ORDS alone.
2. `curl -sI --resolve <site>:443:<server IP> https://<site>/ords/`: Apache and ORDS.
3. The site by name: the CDN as well.

The first one that fails is where the fault is.

| Symptom | Usual cause | Do |
|---|---|---|
| Every site 503 | ORDS stopped, or Apache may not connect to it | Step 1; SELinux |
| CDN "origin down" (Cloudflare 521 / 522) | Apache down, or the security group blocks the CDN | Step 2 from an allowed IP |
| 404 on one app | The workspace's allowed host names lack that name | Instance Administration > the workspace |
| HTTP 570 on every APEX page | `APEX_PUBLIC_USER` locked or expired | `select account_status from dba_users where username = 'APEX_PUBLIC_USER';` |
| HTTP 571 / 574, pool INVALID | ORDS cannot log in to the database | The ORA- error in the log, next rows |
| ORA-01017 | Wrong `ORDS_PUBLIC_USER` password in the wallet | `config secret db.password`, restart |
| ORA-28000 / ORA-28001 | That account is locked / expired | Unlock or reset it, same password on every server |
| ORA-12170, timeout on 1521 | Security group, or your own IP changed | `aws-setup.md` |
| ORA-01031 during `ords install` | The RDS master user lacks a grant | AWS's page on ORDS for RDS for Oracle lists them |
| Pages without styles | `IMAGE_PREFIX` does not match the APEX version | `upgrade.md`, APEX step 2 |
| ORA-24247 after an APEX upgrade | Network access still names the old APEX schema | `upgrade.md`, APEX step 3 |
| "Permission denied" in the ORDS config | `ords` was run as root | `sudo chown -R ords:ords /etc/ords/config` |
| Slow, then refused connections | Pool full (`jdbc.MaxLimit`) or long queries | Active sessions first; raise the limit only within the database's own |

Restarting ORDS cuts every site for its start-up time: collect the log first, and ask.
