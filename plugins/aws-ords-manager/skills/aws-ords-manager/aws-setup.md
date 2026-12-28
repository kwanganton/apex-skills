# AWS side: EC2, security groups, RDS

Keep everything in one region and one VPC. Names such as `web-prod-sg` are examples.

## Security groups

A security group is AWS's firewall around one server or database. A rule can name another *group* as its source: then any
server wearing that group is let in. Attaching a group to a server is therefore itself a permission.

**Production**

| Group | On | Inbound |
|---|---|---|
| `web-prod-sg` | Web server | 80 and 443 from visitors (or only from the CDN or load balancer); 22 from your own IP. Never 8080 |
| `db-prod-sg` | RDS | 1521 from `web-prod-sg`, and from your own IP if needed. Never 0.0.0.0/0 |

**Rehearsal: always separate groups.** They are free, and they are what stops a mistake reaching production.

| Group | On | Inbound | Outbound |
|---|---|---|---|
| `ords-dryrun-sg` | New EC2 | 22, 80, 443 from My IP | Default (all): it needs dnf, GitHub and Oracle |
| `db-dryrun-sg` | The copy | 1521 from `ords-dryrun-sg` and My IP | **None** (delete the default rule), so a copy of real data cannot email, message or call anyone |

- **Set the VPC first** on the create screen: it starts on the account's default VPC, and a group cannot be moved.
- Create the EC2 group first; the database group refers to it. Attach only these.
- Prove the separation from the new server before installing anything:

  ```bash
  timeout 5 bash -c '</dev/tcp/<database endpoint>/1521' && echo REACHABLE || echo blocked
  ```

  It must print `blocked` for production and `REACHABLE` for the copy.
- At the real move the new server gets the production web group. No rebuild.
- A timeout means a security group or a changed home IP; "connection refused" means nothing is listening.

## New EC2 server

1. AMI: **Amazon Linux 2023**. Not Amazon Linux 2 (no dnf; support ended June 2026).
2. For a first size, match the old server's memory. Same VPC, public subnet.
3. Key pair: an existing one can be reused in the same region (the console shows *Key pair assigned at launch*). The login user is
   **`ec2-user`**. PuTTY must be 0.75 or later. `ssh` cannot read a `.ppk`: export an OpenSSH key with PuTTYgen.
4. Save the connection under its own name, so it is not mistaken for production.
5. **The launch form's defaults are unsafe or wrong**: network = the account's default VPC (cannot be changed later), firewall = a *new* group with SSH
   open to 0.0.0.0/0, size t3.micro, disk 8 GB, and after choosing the VPC any of its subnets. Set key, VPC, subnet, *Select existing security group*,
   size and disk, then read the Summary.
6. **Check who you are talking to before the first sign-in**: the server's host key fingerprint is printed in its system log (Actions > Monitor and
   troubleshoot > Get system log; empty for the first minutes). Compare it with what PuTTY shows, or with `ssh-keyscan <ip> | ssh-keygen -lf -`.
7. Its public address changes when the server is stopped and started (not on a restart), unless it has an Elastic IP.

## RDS: snapshot and copy

- A snapshot always restores to a **new** instance with a new endpoint.
- A manual snapshot can pause a Single-AZ database briefly. For a rehearsal use the day's automated snapshot; before a production
  change take a manual one in the window.
- **Choose these on the restore screen**, because RDS otherwise takes its defaults:
  - *Option group*: production's own may be used, but **never edited**, because an edit changes every database on it. Upgrade APEX by creating
    a new group for the new version and switching the database to it (Modify > Option group). The old group stays for the snapshots.
    A new group needs the same persistent options as the old one (for example `Timezone`).
  - *Parameter group*: one of its own (Amazon's `default.*` groups cannot be edited: create a new one) with `job_queue_processes` = 0, so the copy's
    jobs stop. **Not from the first minute**: RDS opens the copy with the default group and attaches yours a few minutes later, with a restart. Only a
    security group without outbound rules keeps those first jobs from reaching anyone.
  - *Security group*: the rehearsal one only.
  - *Also wrong by default*: **Credentials** starts on Secrets Manager (new password, extra cost): choose *Self managed* to
    keep the snapshot's password. **Instance type** starts on a current m-class: set production's class. **Public access** starts on **No**: set it as
    production, or a client outside the VPC cannot connect. **Availability Zone** has no preference. **Auto minor version upgrade** is on: turn it off
    on a rehearsal. The option group, parameter group and auto upgrade are inside *Additional configuration*, which is closed at the bottom.
- While *Creating*, the console shows the default parameter group as *Applying* and the option group as *Pending apply*; the security group is on from
  the start. IAM roles (S3 access) are not restored.
- **Storage initialization**: a restored copy loads its data from the backup in the background and is slow until that reaches 100% (Configuration tab,
  Primary storage). Do not time an upgrade before then: the times would be too long.
- First check on the copy: `show parameter job_queue_processes` gives 0.
- The copy has production's passwords and personal data. Protect it the same way and delete it when done.

## AMI (image of the EC2)

- Remove the password files first. The ORDS wallet and certificates stay inside: keep the image private.
- **Disable the ORDS service before imaging.** A server launched from the image starts with the old `db.hostname`: set the
  hostname, then enable the service.
- Without *No reboot* the server restarts during imaging.

## Elastic IP (moving the sites to another server)

EC2 > Elastic IPs > Associate, ticking *Allow this Elastic IP address to be reassociated*. DNS does not change when every record
points at that address: check the CDN's origin records too. Going back is the same move in reverse, while the old server still
runs. The address then shows a new SSH host key. Only one server may renew the certificates.

## Clean-up after a rehearsal

The copy and its snapshots, the EC2, the rehearsal's parameter group, then the security groups.
