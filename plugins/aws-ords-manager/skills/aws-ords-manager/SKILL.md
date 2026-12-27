---
name: aws-ords-manager
description: Set up, link, upgrade, move and troubleshoot Oracle REST Data Services (ORDS) web servers on AWS - EC2 (Amazon Linux 2023) in front of RDS for Oracle with APEX. Covers security groups, key pairs, RDS snapshots, copies, option groups and parameter groups; a fresh ORDS install; joining or linking ORDS to a database; Apache in front; ORDS, APEX and Oracle version upgrades with a dry run on copies; moving the Elastic IP; rollback; and the ords-tools scripts. Use for any ORDS server, EC2 or RDS task behind APEX apps, and when ORDS or every APEX site is down (503, 570, 571, 574, an INVALID pool, ORA-01017, ORA-28000). Not for writing REST modules or for other clouds.
---

# aws-ords-manager: ORDS web servers on EC2 and RDS

How it usually fits together: a browser reaches Apache or a load balancer (80 and 443), then ORDS (8080), then the Oracle database on
RDS (1521), where APEX lives. This skill covers everything from the EC2 server to RDS.

## Rules that come first

1. **Ask before every AWS change**, and before using the AWS CLI at all. Give the console steps by default.
2. **Ask before changing a server or database**: installs, restarts, config edits, upgrades, rollbacks. Free to run once access is
   given: `ords-diag.sh`, `ords-upgrade.sh --dry-run`, reading logs.
3. **The user types passwords** into root-only files on the server. Never in chat, on a command line or in git.
4. **Know which database you are on before anything that writes.** Read `db.hostname` and say it. An ORDS install or
   upgrade changes the ORDS schema for *every* server on that database, and only a snapshot restore takes it back.
5. **Rehearse on copies that cannot reach production**: own security groups, option group and parameter group.
6. **Say what is tested and what is not.** `lessons.md` starts with the steps not yet done for real.

## Which file

| Task | Read |
|---|---|
| EC2, security groups, key pair, snapshot, copy, option and parameter groups, AMI, Elastic IP | `aws-setup.md` |
| Fresh ORDS, join an existing ORDS schema, another database, second pool, Apache, settings | `install-and-link.md` |
| Upgrade ORDS, APEX or Oracle; dry run; production; rollback | `upgrade.md` |
| Something is down or a check fails | `troubleshooting.md` |
| What went wrong before, what is untested | `lessons.md` (read before every task) |

The scripts' own manuals: <https://github.com/juliusbsimon/ords-tools> (`docs/INSTALL.md`, `docs/GUIDE.md`, `docs/REFERENCE.md`).
This skill was written against v1.2.0. Look for a newer release, and read its notes before using it.

## Collect these facts first

Keep them in a private file of the project, not in this skill:

- Web servers: operating system, login user, address, **every** ORDS server on the database.
- ORDS: version, config folder, how it is started, the settings changed from the defaults.
- Database: RDS identifier, service name, Oracle and APEX versions, Single-AZ or Multi-AZ.
- Security groups on each, and what each lets in.
- What sits in front: Apache, load balancer, CDN; how certificates renew.
- The quietest hours, from real usage.

```sql
select version_no from apex_release;
select ords.installed_version from dual;
select version_full from product_component_version where rownum = 1;
```

## After every task

Write down what was learned: date, symptom, cause, fix, and how long the step took.
