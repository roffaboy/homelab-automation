#!/bin/bash
# Ansible managed
# Backs up the app data and the ebook library to gdrive:Backup/homelab, encrypted. The apps
# stop only while their data is copied to /backup/staging (seconds after the first
# time), so the copy is consistent; the upload runs from that copy with the apps back up. Keeps
# 2 daily, 1 weekly and 1 monthly backups.
# Started by homelab-backup.timer; the output is in: journalctl -u homelab-backup
set -uo pipefail
. /usr/local/lib/homelab/lib.sh
staging=/backup/staging

fail() { echo "$1" >&2; notify "❌ <b>Backup failed</b>
$(html "$1")
journalctl -u homelab-backup"; exit 1; }

# One at a time with the automatic deploys (they skip a check while this holds the lock).
open_lock
flock -w 3600 9 || fail "a deploy held the lock for an hour"
# A run of the playbook by hand goes first too: wait for it, at most an hour.
for _ in $(seq 120); do
  pgrep -f '^[^ ]*python[^ ]* [^ ]*/ansible-playbook( |$)' >/dev/null || break
  sleep 30
done

restic cat config >/dev/null 2>&1 || restic init || fail "the backup repository can't be reached or made"

# The apps are started again whatever happens, also when this script is stopped halfway.
stopped=false
trap '$stopped && compose start' EXIT
stopped=true
compose stop
# Left out: what lib.sh skips. --delete-excluded also removes it from the copy if an earlier backup had it.
for dir in "${backup_dirs[@]}"; do
  mkdir -p "$staging$dir"
  rsync -a --delete --delete-excluded "${rsync_skip[@]}" "$dir/" "$staging$dir/" || fail "copying $dir failed"
done
compose start
stopped=false

# In the snapshots the files are under /backup/staging, e.g. /backup/staging/home/tester/srv/media-data/media/books.
restic backup --tag nightly "${backup_dirs[@]/#/$staging}" || fail "restic backup stopped with code $?"
restic forget --tag nightly --prune --keep-daily 2 --keep-weekly 1 --keep-monthly 1 ||
  fail "removing old backups failed"

# Sizes for Homepage's Storage card, read by node-exporter from this folder.
metrics=/home/tester/srv/monitoring-stack/appdata/node-exporter
backup_size=$(restic stats --mode raw-data --json | grep -o '"total_size":[0-9]*' | cut -d: -f2)
{
  for dir in movies series books; do
    [ -d /home/tester/srv/media-data/media/$dir ] || continue
    echo "homelab_media_bytes{dir=\"$dir\"} $(du -sb /home/tester/srv/media-data/media/$dir | cut -f1)"
  done
  echo "homelab_backup_bytes ${backup_size:-0}"
  echo "homelab_backup_success_time $(date +%s)"
} >"$metrics/homelab.prom.tmp" && mv "$metrics/homelab.prom.tmp" "$metrics/homelab.prom"
