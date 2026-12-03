#!/bin/bash
# Removes the UniFi apps from a Cloud Key Gen2 Plus on UniFi OS 6.x.
# Adapted from jnovack/cloudkey phase1-purge.sh.
# Usage: ./purge-unifi.sh 2>&1 | tee /root/strip.log   then reboot.
set -uo pipefail

# Removing any of these stops the device booting or cuts off SSH.
PROTECTED="ck-ui ubnt-tools cloudkey-plus-apq8053-base-files cloudkey-g2-apq8053-base-files cloudkey-apq8053-initramfs openssh-server systemd udev"

UNITS="ck-splash-reboot.service ck-splash-shutdown.service ds-monitor.service ds.service infctld-emergency.service infctld.service ms.service msp.service msr.service mst.service msx-monitor.service ubnt-dpkg-restore.service ubnt-systemhub.service ubnt-unifi-setup.service uhwd.service ulp-go.service unifi-access.service unifi-audit-protect.service unifi-connect.service unifi-core.service unifi-identity-update.service unifi-innerspace.service unifi-matter-controller.service unifi-protect.service unifi-sdcard@.service unifi-talk.service unifi-user-assets.service unifi.service uos-agent.service uos-discovery-client.service usd.service usdbd.service unifi-audit-cleanup.timer"

BATCHES=(
  "unifi-protect protect-verify ms msf msp msr mst ds ai-feature-console ai-feature-controller unifi-face-shared-lib"
  "unifi-talk freeswitch-unifi-talk unifi-connect unifi-innerspace unifi-matter-controller"
  "unifi-rclone analytic-report-go ustate-exporter ui-snmp ble-http-transport"
  "unifi-assets-uckp unifi-assets-uckg2 unifi-email-templates-all python3-unifi-console-protos"
  "unifi unifi-core"
  "unifi-directory unifi-identity-update uid-agent ucs-agent uos-agent uos-discovery-client uos ulp-go"
  "ustd ubnt-systemhub ubnt-unifi-setup ucore-setup-listener"
  "mongodb-server mongodb-clients mongodb-server-core fluent-bit"
)

die() { echo "ABORT: $*" >&2; exit 1; }

check_ssh() {
  systemctl is-active --quiet ssh && ss -tln | grep -q ':22\b' || die "SSH is down, stop here"
}

installed() {
  for p in "$@"; do
    case "$(dpkg-query -W -f='${db:Status-Abbrev}' "$p" 2>/dev/null)" in i*|rc*) echo "$p" ;; esac
  done
}

# Dry run first; stop if apt would remove a protected package.
gate() {
  local sim
  sim=$(apt-get "$@" --simulate | awk '/^(Remv|Purg) /{print $2}')
  for p in $PROTECTED; do
    grep -qx "$p" <<<"$sim" && die "apt-get $* would remove $p"
  done
}

[[ $EUID -eq 0 ]] || die "run as root"
dpkg --get-selections > /root/pre-cleanup-dpkg-selections.txt

for u in $UNITS; do systemctl disable --now "$u" >/dev/null 2>&1; done

for batch in "${BATCHES[@]}"; do
  # shellcheck disable=SC2086
  todo=$(installed $batch)
  [ -n "$todo" ] || continue
  echo "--- removing: $(echo $todo)"
  # shellcheck disable=SC2086
  gate purge $todo && apt-get purge -y $todo || die "purge failed"
  check_ssh
done

echo "--- autoremove"
gate --purge autoremove && apt-get --purge autoremove -y || die "autoremove failed"
check_ssh

# All PostgreSQL clusters on a stock Cloud Key belong to UniFi.
command -v pg_lsclusters >/dev/null &&
  pg_lsclusters -h | while read -r ver name _; do pg_dropcluster --stop "$ver" "$name"; done

rm -rf /data/unifi /data/uos /data/autobackup /data/unifi-talk

echo "--- remaining Ubiquiti packages (expected: ubnt-tools and other board packages)"
dpkg -l | awk '$1=="ii" && $2 ~ /unifi|ubnt|uos|ucs-|uid-agent|ulp-go/ {print $2}'
echo "Done. Reboot, then check you can still SSH in."
