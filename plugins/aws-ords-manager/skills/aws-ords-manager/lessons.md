# Lessons

## Not yet done for real

These steps are written from manuals and planning. Try them on a copy, and expect surprises.

- An APEX option upgrade on RDS, and which network grants carry over.
- The script's own RDS snapshot (`RDS_INSTANCE_ID`): its author tested it only against a stand-in.
- Moving the Elastic IP, the `JDK_JAVA_OPTIONS` drop-in, the SELinux note, a second pool.

## Learned so far

- **Give visitors a decent page while ORDS is away.** On an Apache proxy, `ErrorDocument 503` in the main settings is inherited by every virtual host. ORDS itself answers 570 to 574 when it runs without its database:
  `ProxyErrorOverride On 502 503 504 570 571 572 573 574` (Apache 2.4.47 or newer) hands only those to Apache, which uses the `ErrorDocument` of 500 for the 57x codes. If a rule refuses requests without a secret header, put the
  page's text in the `ErrorDocument` line itself, as a separate file is fetched by a second internal request. Cloudflare shows its own page for 502 and 504.
- **Test proxy settings in a second Apache** run by an ordinary user on a local port, with a small script answering as ORDS, before touching the live one.
- **After ORDS is back, Apache may answer 503 for up to a minute more** (`retry`, default 60 seconds). Wait before calling a site broken.
- **Stop the rehearsal machines when the tests are done.** A stopped database and server cost only their disks. RDS starts a stopped database again by itself after 7 days, so note the date.
- **A server without an Elastic IP gives its public address back when it is stopped.** Any web name still pointing there can end up at a stranger's server: remove the DNS record in the same step, and
  check scripts for the old address.
- **Build the replacement server against a copy, not production.** It then has no route to production until the move, so no mistake
  during the install can upgrade the live ORDS schema.
- **Do not reuse production's security groups for a rehearsal.** The web server's group is itself the permission to reach the
  production database.
- **An RDS restore takes default groups unless told otherwise**: no APEX option, and scheduled jobs that start at once on real data.
- **Joining with a newer ORDS upgrades the schema for every server on the database.** The installer refuses an older release, but only
  warns about a newer one. Join with the version the database already has.
- **Network grants often name the APEX schema** (`APEX_240200`). Look for them before an APEX upgrade.
- **ords-tools does not run on CentOS 7**: systemd 219 has no `systemctl show --value`, and bash 4.2 treats an empty array as unbound
  (`words[@]: unbound variable`). It stopped before changing anything. Move to a current system instead of patching the scripts.
- **More than one ORDS config on a server**: only the one the running process uses counts. Check the process's `ORDS_CONFIG` and its open
  database connections before trusting a folder.
- **Database Actions, REST-enabled SQL and the Database API may be on without anyone knowing.** Check them, port 8080 and port 1521 from
  outside on every server.
- **After limiting 1521 to your own IP, a sudden timeout usually means your IP changed.**
- **Do not edit the option group a database shares with others or with old snapshots.** Make a new one per APEX version and switch to it: the
  rehearsal is then the same action as production.
- **The restore screen starts with *Public access: No* and a different instance size.** Compare every field with production before creating the copy.
- **A restored copy opens with the default parameter group and gets yours minutes later**, so its scheduled jobs run for a while. Block outbound traffic in
  its security group from the start.
- **Test the `ORDS_PUBLIC_USER` password before the upgrade day.** A running ORDS signs in from its own wallet, so an outdated note goes unnoticed until a new
  server needs it. `select password_change_date from dba_users where username = 'ORDS_PUBLIC_USER'` shows when it last changed.
- **`ords-install.sh` v1.2.0 works against RDS and with ORDS 22.2 on Java 17** (joining an existing schema; about a minute).
- **Apps that require HTTPS can send a rehearsal visitor to the live server** when opened over plain http. Put Apache with TLS in front first and set
  `X-Forwarded-Proto: https`. Use `Header edit Location ^http:// https://` without `always` for redirects that come from ORDS.
- **`httpd -t` fails right after installing mod_ssl on Amazon Linux 2023**, as its default certificate does not exist yet: `sudo systemctl start httpd-init`.
- **Copy the virtual hosts and certificates before making the image**, straight from server to server through a pipe, so private keys are never saved elsewhere.
  Then open every site on the new server (`curl --connect-to ::<new ip>:`) and compare it with the live one.
- **`ords-upgrade.sh` goes from ORDS 22.2 to 26.3 on RDS in about a minute**, once the master user has the rights on Amazon's ORDS page (`grant_sys_object` with
  SELECT and grant option; READ is refused). Without them it stops with ORA-01031 and puts the old ORDS back by itself; the next try resumes where it stopped.
- **Count invalid objects before and after an ORDS upgrade**: code that calls the ORDS package needs a recompile.
- **A closed test server can still have a trusted certificate**: Let's Encrypt with DNS validation needs no open port. Do not let certbot renew copies of live
  certificates there.
- **Before an image, `shred -u` password files**: an image copies the blocks of deleted files too. Disable the ORDS service in it.
- **A restored copy is slow until its storage initialization reaches 100%.** Time nothing before that.
- **A restored database comes back with the default parameter group**, so its scheduled jobs run, whatever the original used.
- **An APEX upgrade can fail and break the APEX installation**, for example when the instance is too small to finish it. The apps are then lost
  and the data is not. Export all apps and workspaces first, rehearse on an instance of the same size, and watch CPU, memory and storage.
- **An old pool without `plsql.gateway.mode` works on ORDS 22.2 and not on 26.** Seen with 26.3.2: without the setting every APEX page answers 404. `ords install` therefore adds `proxied`, which runs pages
  through the gateway user (usually `APEX_PUBLIC_USER`); if that account is locked, every page fails with ORA-28000. Either unlock it, or set `direct` (pages run as the pool's own user) after the
  upgrade and restart ORDS. Check `pool.xml` and the account before the upgrade.
- **"All pools VALID" and a 302 on `/ords/` do not prove that APEX works.** After an upgrade, open real pages and look at their titles.
- **The password in the ORDS wallet belongs to the exact connection text** (`@//host:1521/service`). Changing the host, or only the capitals of the service name, gives "database password secret is missing".
- **Rehearse with production's own `pool.xml` and account states**, with only the host changed. A fresh install on the test server hides such differences.
- **ORDS 22.2 kept serving APEX on tables upgraded to 26.3.2** in our test, so putting the old program back can be enough. Test this on your own copy, and keep the database snapshot anyway.
- **When the last site leaves an old server**, look for what else ran only there: certificate renewals, scheduled jobs, log checks.
- **Amazon Linux 2023 stays on its release until told otherwise.** For security updates: `dnf upgrade --security --releasever=latest`, then restart what `needs-restarting -s` names.
- **An Elastic IP without an instance is not automatically unused.** RDS databases and load balancers leave "Associated instance ID" empty. Look at the association ID, and at EC2 > Network interfaces > Description
  (`RDSNetworkInterface` = a database), before releasing one. First delete DNS names that point at it, or its next owner can serve pages on your name.
- **Restart ORDS after the database was away, even when the sites are back.** ORDS asks the database once whether `APEX_RELEASE` exists and remembers the answer. If it asked during the outage, `/ords/_/landing` keeps saying "Oracle APEX: App Unavailable" while APEX works.
- **Look at the backup window before choosing the hour** (RDS > the database > Maintenance & backups; it is in UTC). A change should not meet the nightly backup.
- **Look for waiting maintenance as well.** The console warns that *Apply immediately* also applies pending maintenance, such as an operating system update (about 10 minutes more).
- **Oracle 19c release update on RDS, measured once** (500 GB, 4 vCPU): 5 minutes away. RDS makes its own backup before and after.
- **After an APEX upgrade compare broken objects by name, not by count.** One repaired and one newly broken object give the same number. Save `owner | type | name` of every invalid object before, and look only at lines that are new.
- **A check script must fail on a database that was never upgraded.** Print the server name and the version, and compare with an expected value; "no rows selected" must not mean good in one part and bad in another.
- **To test many sites on a copy**, start a separate browser profile with `--host-resolver-rules="MAP <name> <test server IP>, ..."`. A site that forwards to another name needs both names in the list, or you end up on the live one.
- **Deleting a load balancer does not delete its security groups**, and AWS refuses to delete a group that is in use.
