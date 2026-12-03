# UniFi Cloud Key Fixup

Turn a UniFi Cloud Key Gen2 Plus into a small Debian server. This removes
every UniFi app (Network, Protect, Access, Talk, Connect) and keeps the
Ubiquiti kernel and board packages so the device still boots. You end up
with Debian 13, Docker, Gitea, backups and a front-panel status display.

The purge script is adapted from [jnovack/cloudkey](https://github.com/jnovack/cloudkey).

> **Warning:** this deletes all UniFi apps and their data. Getting UniFi back
> means a factory reset or a firmware recovery. Do it on a device you can
> afford to lose.

## What you need

- A Cloud Key Gen2 Plus (UCK-G2-PLUS) on UniFi OS 6.x. Tested on 6.1.4.
- SSH enabled in the UniFi OS console settings, and the root password you set there.
- A wired network connection and another computer with `ssh` and `scp`.
- Optional: a 2.5" drive in the bay, mounted at `/volume`. Gitea and the
  backups live there.
- Optional: a NAS or other SSH host for off-device backups.

## What is in here

| Path | What it does |
| --- | --- |
| `scripts/purge-unifi.sh` | Removes the UniFi apps in small batches. Checks each batch with a dry run first and stops if it would touch a board package or SSH |
| `apt/52cloudkey-unattended` | Security updates only, no auto reboot, never touches board packages |
| `gitea/docker-compose.yml` | Gitea on port 3030, git over SSH on 2223 |
| `scripts/backup-gitea.sh` | Nightly Gitea backup (database, repos, config), keeps the last 7 |
| `scripts/gitea-watchdog.sh` + `systemd/gitea-watchdog.*` | Restarts Gitea if it stays unhealthy |
| `scripts/offsite-backup.sh` + `systemd/offsite-backup.*` | Copies backups to a NAS over SSH each night |
| `scripts/ck-lcd-status.py` + `systemd/ck-lcd-status.service` | Status pages on the front LCD (host, disk, memory, Gitea, Tailscale) |

## Steps

Replace `<ip>` with the Cloud Key's address.

### 1. Back up and copy the files over

Save any UniFi backups you want to keep. Then:

```sh
scp -r scripts apt systemd gitea offsite-backup.example root@<ip>:/root/fixup/
ssh root@<ip>
```

### 2. Remove the UniFi apps

```sh
cd /root/fixup/scripts
chmod +x *.sh
./purge-unifi.sh 2>&1 | tee /root/strip.log
reboot
```

If the script stops with `ABORT`, do not force it. Read the message and the
log first. After the reboot, check you can SSH in again before going on.

### 3. Update Debian and install the basics

```sh
apt-get update
apt-get full-upgrade -y -o Dpkg::Options::=--force-confold
apt-get install -y docker.io docker-compose sqlite3 rsync unattended-upgrades
cp /root/fixup/apt/52cloudkey-unattended /etc/apt/apt.conf.d/
```

Never remove `ck-ui`, `ubnt-tools`, `cloudkey-plus-apq8053-base-files` or
`cloudkey-apq8053-initramfs`. The device will not boot without them.

### 4. Set up the data drive (optional)

This wipes the drive. Find it with `lsblk` first (usually `/dev/sda`) and
make sure it is the bay drive, not the internal storage.

```sh
lsblk
mkfs.ext4 -L volume /dev/sda      # change /dev/sda if yours is different
mkdir -p /volume
echo 'LABEL=volume /volume ext4 defaults,nofail 0 2' >> /etc/fstab
mount /volume
```

### 5. Lock down SSH

From your own computer, copy your key over and check you can log in with it:

```sh
ssh-copy-id root@<ip>
ssh root@<ip>
```

Then on the Cloud Key, turn off password logins:

```sh
printf 'PasswordAuthentication no\nPermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/10-keys-only.conf
systemctl reload ssh
```

Test a new key login in a second window before closing your current session.

### 6. Tailscale (optional)

```sh
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list -o /etc/apt/sources.list.d/tailscale.list
apt-get update && apt-get install -y tailscale
tailscale up
```

### 7. Gitea

```sh
mkdir -p /volume/gitea/data && chown -R 1000:1000 /volume/gitea/data
cp /root/fixup/gitea/docker-compose.yml /volume/gitea/
cd /volume/gitea && docker-compose up -d
```

Open `http://<ip>:3030/` and create the admin account. Use your own strong
password.

### 8. Backups and watchdog

```sh
cp /root/fixup/scripts/{backup-gitea.sh,gitea-watchdog.sh,offsite-backup.sh,ck-lcd-status.py} /usr/local/sbin/
cp /root/fixup/systemd/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now gitea-watchdog.timer
(crontab -l 2>/dev/null; echo "0 3 * * * /usr/local/sbin/backup-gitea.sh") | crontab -
```

Off-device copy to a NAS (optional):

```sh
cp /root/fixup/offsite-backup.example /etc/default/offsite-backup   # then edit it
ssh-keygen -t ed25519 -N '' -f /root/.ssh/nas-backup_ed25519
# Add the .pub key to the NAS user, then record the NAS host key:
ssh-keyscan <nas-host> > /root/.ssh/known_hosts_nas
systemctl enable --now offsite-backup.timer
```

### 9. Front-panel display

```sh
systemctl enable --now ck-lcd-status.service
```

The pages change every 60 seconds.

## Settings

The scripts read these environment variables. The defaults match the steps above.

| Variable | Default | Used by |
| --- | --- | --- |
| `GITEA_DATA` | `/volume/gitea/data` | backup-gitea.sh, ck-lcd-status.py |
| `BACKUP_DIR` | `/volume/backups/gitea` | backup-gitea.sh, offsite-backup.sh |
| `CONTAINER` | `gitea` | gitea-watchdog.sh |
| `GITEA_URL` | `http://localhost:3030` | ck-lcd-status.py |
| `NAS`, `NAS_DEST`, `NAS_KEY` | none | offsite-backup.sh (from `/etc/default/offsite-backup`) |
