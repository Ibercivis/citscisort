#!/bin/sh
# Every pin in requirements-core.txt is the pin requirements.txt has.
#
# The core list is a subset of the full one, so it can fall behind without
# anything failing: CI and the local container would then run a version the
# server does not. This refuses that.
#
#   ./check-core-requirements.sh
set -eu

cd "$(dirname "$0")"

pins() {
  sed 's/#.*//' "$1" | tr -d ' \r' | grep -E '^[A-Za-z0-9_.-]+==' | sort -f
}

missing=''
for pin in $(pins requirements-core.txt); do
  if ! pins requirements.txt | grep -qix "$pin"; then
    missing="$missing $pin"
  fi
done

if [ -n "$missing" ]; then
  echo "requirements-core.txt pins versions requirements.txt does not:" >&2
  for pin in $missing; do
    name=$(echo "$pin" | sed 's/==.*//')
    echo "  $pin  (requirements.txt: $(pins requirements.txt | grep -i "^$name==" || echo 'absent'))" >&2
  done
  echo "Move the pin in both files, in the same commit." >&2
  exit 1
fi

echo "check-core-requirements: every core pin matches requirements.txt"
