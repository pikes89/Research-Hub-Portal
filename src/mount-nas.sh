#!/bin/bash
# Mount the NAS share if it is missing (launchd every 30 min). Home address first, then Tailscale.
# Tests the SMB port, not ping: since 2027-01-01 the old address belongs to another device.
NASSHARE="YOUR_NAS_SHARE"; NAS="/Volumes/$NASSHARE/research-archive"
[ -d "$NAS/_hub" ] && exit 0
for host in 192.168.1.50 100.64.0.10; do
  nc -z -G 3 "$host" 445 >/dev/null 2>&1 || continue
  security find-internet-password -s "$host" >/dev/null 2>&1 || continue   # no saved sign-in: skip, never prompt
  osascript -e "mount volume \"smb://YOURUSER@$host/$NASSHARE\"" >/dev/null 2>&1
  for i in 1 2 3 4 5 6; do [ -d "$NAS/_hub" ] && exit 0; sleep 5; done
done
exit 1
