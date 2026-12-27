# Upgrading ORDS, APEX and Oracle

Order: **ORDS, then APEX, then Oracle**, testing after each, so a fault has one suspect. Newer ORDS generally serves older
APEX; older ORDS may not serve newer APEX.

## Choosing versions

- ORDS: the dry run names the exact build. **Pin that build** (`--version`), so production gets what was rehearsed.
- APEX: only what RDS lists for your Oracle version (AWS: Oracle APEX option, "Requirements").
- Oracle: AWS's "Release notes for Amazon RDS for Oracle" lists the engine versions and the release update in each.

## The rehearsal

1. Snapshot, then restore as a copy with its own option, parameter and security groups (`aws-setup.md`).
2. Launch the new server. Prove it cannot reach production.
3. Install the **current** ORDS version against the copy (`install-and-link.md`). Test the apps.
4. Image the server: the image can replace the old production server later.
5. Upgrade ORDS, test. Upgrade APEX, test. Upgrade Oracle, test. **Time each one.**
6. Window = measured minutes plus 30-50%.
7. Delete the copy.

## Before production

1. Export every APEX app. An app exported from a newer APEX cannot be imported into an older one.
2. Manual RDS snapshot in the window, *available* before going on.
3. Save lists to compare afterwards:

   ```sql
   select owner, count(*) from dba_objects where status = 'INVALID' group by owner order by 1;
   select principal, host, lower_port, privilege from dba_host_aces where principal like 'APEX\_%' escape '\' order by 1, 2;
   ```

## ORDS

```bash
sudo ./ords-diag.sh                               # no FAIL. An INVALID pool makes the upgrade roll back
sudo ./ords-upgrade.sh --dry-run                  # read: installed, upgrade to, db backup
sudo ./ords-upgrade.sh --version <build>          # stops ORDS; puts the old program back by itself on failure
sudo ./ords-diag.sh
```

- Logs: `/var/backups/ords-upgrade/<time>/upgrade.log`.
- Upgrade every ORDS server on that database in the same window.
- It resets `ORDS_PUBLIC_USER`'s password to the one in this server's wallet: keep wallets identical across servers.
- Pause any watchdog that restarts ORDS.
- The config must be outside the ORDS program folder; the tools refuse otherwise.

## APEX (RDS)

1. Create a **new option group** for the new version (`APEX`, `APEX-DEV`, and every other option the current group has). Switch the instance to
   it: Modify > Option group, apply immediately, wait for *available*. Do not edit the current group: other databases and old snapshots use it.
   After the rehearsal, use the same group for production.
2. If APEX uses Oracle's CDN: `select version_no from apex_release;`, then
   `exec apex_instance_admin.set_parameter('IMAGE_PREFIX', 'https://static.oracle.com/cdn/apex/<version>/');` and `commit;`.
   Otherwise put the new version's images on the web server. Wrong or missing: pages open without styles.
3. **Network access**: grants made to the APEX schema by name (`APEX_240200`) may be missing for the new one. Compare with the
   saved list and grant what is lacking (`dbms_network_acl_admin.append_host_ace`), or web calls fail with ORA-24247.
4. Restart ORDS. HTTP 570 on every page: `APEX_PUBLIC_USER` is locked or expired.

## Oracle version (RDS)

Modify > engine version, apply immediately. The database restarts. Compare the invalid objects with the saved list.

## Going back

| After | Way back | Cost |
|---|---|---|
| ORDS upgrade | `sudo ./ords-upgrade.sh --rollback` | Program and config only; the ORDS schema stays new |
| APEX or Oracle upgrade | Restore the snapshot to a new instance, point ORDS at its endpoint, roll ORDS back | **Everything entered since the snapshot is lost**: decide within the window |
| Server move | Move the Elastic IP back | None, while both servers use the same ORDS version |

On that restore choose production's own parameter and security groups, and an option group that still has the old APEX version: copy
the group before changing it.

## Production test list

What a cut-off copy could not test: email, messages, file storage, printing, sign-in checks that call an outside service, and one
real submission on each public form. Read the logs again the next morning.
