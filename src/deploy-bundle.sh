#!/bin/bash
# Deploy changed code files from this Mac to the NAS bundle; the other Mac self-updates within ~2 min.
# Usage: deploy-bundle.sh file1 [file2 ...]   (run from ~/ResearchHub)
# The NAS mount can fail on closing big files (Bad file descriptor) and leave them cut short (2027-01-01: a backup stopped at 32 MiB),
# so every copy is made locally first, sent to a temp name, compared byte for byte and only then renamed into place.
set -e; cd ~/ResearchHub
N="/Volumes/YOUR_NAS_SHARE/research-archive/_hub/install"
put() {  # put <local file> <NAS path>: verified copy, 3 tries
  for i in 1 2 3; do
    cp "$1" "$2.tmp$$" 2>/dev/null || true
    if cmp -s "$1" "$2.tmp$$"; then mv -f "$2.tmp$$" "$2"; return 0; fi
    rm -f "$2.tmp$$"; sleep 3
  done
  echo "could not copy $1 to the NAS intact after 3 tries" >&2; return 1
}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp "$N/researchhub-code.tgz" "$T/cur.tgz" 2>/dev/null || true
cmp -s "$N/researchhub-code.tgz" "$T/cur.tgz" || { echo "could not read the current bundle intact" >&2; exit 1; }
put "$T/cur.tgz" "$N/backup/researchhub-code.$(date +%Y%m%d-%H%M%S).tgz"
mkdir "$T/x"; tar -xzf "$T/cur.tgz" -C "$T/x"; cp "$@" "$T/x/ResearchHub/"
(cd "$T/x" && tar -czf "$T/new.tgz" ResearchHub)
put "$T/new.tgz" "$N/researchhub-code.tgz"
md5 -q "$T/new.tgz" > "$T/VERSION"; put "$T/VERSION" "$N/VERSION"
echo "deployed $* (VERSION $(cat "$T/VERSION"))"
