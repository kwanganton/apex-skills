# aws-ords-manager

A Claude Code plugin with one skill: setting up, linking, upgrading, moving and troubleshooting **Oracle REST Data Services
(ORDS)** web servers on **AWS**: EC2 (Amazon Linux 2023) in front of RDS for Oracle, with APEX.

| File | Covers |
|---|---|
| `SKILL.md` | Safety rules, which file to read, the server facts to collect first |
| `aws-setup.md` | Security groups, EC2, key pairs, RDS snapshots and copies, option and parameter groups, AMI, Elastic IP |
| `install-and-link.md` | Fresh install, joining an existing ORDS schema, another database, Apache |
| `upgrade.md` | ORDS, APEX and Oracle upgrades: rehearsal on copies, production, going back |
| `troubleshooting.md` | Symptom, usual cause, what to do |
| `lessons.md` | What went wrong and why, and **what has not been tested yet** |

The method: rehearse every upgrade on a copy of the server and the database that *cannot reach production*, time it, then
repeat it in production.

**Status: early.** The guides come from planning a real upgrade, the ords-tools manuals and AWS's documentation. Steps not yet
run for real are listed at the top of `lessons.md`. Try everything on a copy first.

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-skills
/plugin install aws-ords-manager@apex-skills
```

Without the plugin system: copy `skills/aws-ords-manager` (in this folder) to `~/.claude/skills/aws-ords-manager`.

## Credits

The install and upgrade steps use [ords-tools](https://github.com/juliusbsimon/ords-tools) by juliusbsimon (MIT licence): a separate
project, linked to and not copied here. Not affiliated with Oracle or Amazon.
