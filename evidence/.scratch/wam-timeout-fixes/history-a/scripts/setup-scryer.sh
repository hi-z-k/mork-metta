#!/usr/bin/env bash
# Clone upstream Scryer Prolog at the pinned commit and apply our patch series.
# Safe to run again: it resets the checkout to the pin each time.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
pin="$(tr -d '[:space:]' < "$root/scripts/scryer-pin.txt")"
dir="$root/vendor/scryer-prolog"
if [ ! -d "$dir/.git" ]; then
  mkdir -p "$root/vendor"
  git clone "${SCRYER_UPSTREAM:-https://github.com/mthom/scryer-prolog}" "$dir"
fi
cd "$dir"
git -c core.hooksPath=/dev/null am --abort 2>/dev/null || true
git fetch --quiet origin "$pin" 2>/dev/null || git fetch --quiet origin
git checkout --quiet --force --detach "$pin"
git clean -fdxq -e target
git -c user.name=mork-metta -c user.email=noreply@invalid am --quiet "$root"/patches/scryer/*.patch
echo "scryer-prolog at $(git rev-parse --short HEAD) with $(ls "$root"/patches/scryer/*.patch | wc -l) patches"
