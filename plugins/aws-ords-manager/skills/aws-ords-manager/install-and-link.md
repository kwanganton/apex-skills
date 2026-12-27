# Installing ORDS and linking it to a database

Terms: the **ORDS schema** is ORDS's own tables inside the database (one per database, shared by all its web servers).
`ORDS_PUBLIC_USER` is the login ORDS uses. A **pool** is one database connection setup in ORDS's config; `default` is the first.

## Which case is it?

| Case | How to tell | What to do |
|---|---|---|
| Fresh: no ORDS in the database | `select ords.installed_version from dual` fails | Install the latest version. It creates the schema and a password in `/root/.ords-public-user-pwd` |
| Joining: ORDS is there, add or replace a server | It returns a version | Install **that same version** with `--version` and `--proxy-pwd-file` |
| Same server, different database | ORDS already runs | "Point ORDS at another database" |
| One server, several databases | | "Second pool" |

## Install with ords-tools (Amazon Linux 2023)

```bash
sudo dnf install -y java-21-amazon-corretto-headless
mkdir -p ~/ords-tools && curl -fsSL https://github.com/juliusbsimon/ords-tools/archive/refs/tags/v1.2.0.tar.gz | tar xz -C ~/ords-tools --strip-components=1
cd ~/ords-tools
# the user types these two
sudo bash -c 'read -rsp "RDS master password: " p; echo; printf "%s\n" "$p" > /root/.ords-admin-pwd; chmod 600 /root/.ords-admin-pwd'
sudo bash -c 'read -rsp "ORDS_PUBLIC_USER password: " p; echo; printf "%s\n" "$p" > /root/.ords-proxy-pwd; chmod 600 /root/.ords-proxy-pwd'
sudo ./ords-install.sh --db-host <endpoint> --db-service <service> --admin-user <RDS master user> \
    --admin-pwd-file /root/.ords-admin-pwd --proxy-pwd-file /root/.ords-proxy-pwd \
    --version <the version in the database> --dry-run
```

Read the plan before running it without `--dry-run`:
- the database host is the intended one;
- **no line "the ORDS schema goes from ... to ..."** when joining. That line means every other server is being upgraded;
- for a fresh install leave out `--proxy-pwd-file` and `--version`.

Java must suit the ORDS version. The installer uses Java 21; ORDS 22.x supports 11 and 17, so there install
`java-17-amazon-corretto-headless` and add `--java-home /usr/lib/jvm/java-17-amazon-corretto`.

Options to be careful with:
- `--new-proxy-password` changes the password in the database and stops every other server on it.
- `--database-actions` turns on SQL Developer Web, REST-enabled SQL and the Database API. Leave it off unless it is needed, and never open
  it to the whole internet.
- `--apex-cdn` changes where APEX loads its images from, for every server on the database.

It makes `/opt/ords` (a link to `/opt/ords-versions/<build>`), `/etc/ords/config`, `ords.service` (user `ords`) and
`/etc/ords-upgrade.conf`. On failure it cleans up and can be run again.

## Settings to carry over from an old server

As the service user, never as root (root-owned files break ORDS). List the old server's `pool.xml` and Java options first:

```bash
O="sudo -u ords JAVA_HOME=<java home> /opt/ords/bin/ords --config /etc/ords/config"
$O config set jdbc.MaxLimit <old value>
```

Java options go in a drop-in, so upgrades leave them alone: `sudo systemctl edit ords`, then

```ini
[Service]
Environment="JDK_JAVA_OPTIONS=-Duser.timezone=UTC"
```

## Point ORDS at another database

1. The target needs the **same ORDS schema version** as this server, and its `ORDS_PUBLIC_USER` password must be known.
2. This server's security group must be allowed on the target's 1521.
3. Then:

   ```bash
   $O config set db.hostname <endpoint>                              # and db.servicename if it differs
   $O config secret --password-stdin db.password < <root-only file>  # only if the password differs
   sudo systemctl restart ords && sudo ./ords-diag.sh
   ```
4. `pool.default.status` must be VALID. Set `RDS_INSTANCE_ID` in `/etc/ords-upgrade.conf` to match.

## Second pool (one ORDS, two databases)

`ords --config /etc/ords/config install --db-pool <name> ...` sets up the second database, reached at `/ords/<name>/`. That
database gets its own ORDS schema. Upgrades then cover every pool in one run (`ORDS_POOLS` when the admin logins differ).

## Apache in front

1. `sudo dnf install -y httpd mod_ssl`. Each site: `ProxyPass /ords http://localhost:8080/ords`, the matching `ProxyPassReverse`,
   `ProxyPreserveHost On`.
2. Copy certificates and keys **server to server**, never through git.
3. Add a default site that refuses unknown host names, and block the ORDS administration tools.
4. `sudo apachectl configtest` before every reload. If Apache gives 503 while ORDS is healthy, look at SELinux: `getenforce`;
   when Enforcing, `sudo setsebool -P httpd_can_network_connect 1`.
5. Keep certificate renewal off on a rehearsal server.

An AWS Application Load Balancer does the same job without Apache: then only the load balancer's group may reach 8080.

## Done means

`sudo ./ords-diag.sh` has no FAIL (READY_WITH_WARNINGS for a missing `RDS_INSTANCE_ID` is normal), and real apps open by name:
`curl -sI --resolve <site>:443:<server IP> https://<site>/ords/f?p=<app>`, then a browser sign-in, a form save and a file upload.
