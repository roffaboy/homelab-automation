#!/bin/sh
# Ansible managed
# Makes light the theme Jellyfin's web app uses until someone chooses another.
f=/usr/share/jellyfin/web/config.json
jq --arg t "light" \
  '.themes |= map(del(.default) | if .id == $t then .default = true else . end)' "$f" > /tmp/config.json
cat /tmp/config.json > "$f"
