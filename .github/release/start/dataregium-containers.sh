#!/bin/sh
# This file was generated with the assistance of an AI coding tool.
# Dataregium @VERSION@ in Docker or Podman on this computer (macOS and Linux). It answers this computer alone.
#   sh dataregium-containers.sh          start it, and open it in the browser
#   sh dataregium-containers.sh stop     stop it; the data stays
set -eu

version="@VERSION@"
bundle_sum="@SHA256@"
bundle="${DATAREGIUM_BUNDLE:-https://github.com/marwiss/Dataregium/releases/download/v$version/dataregium-local-$version.tar.gz}"
image="ghcr.io/marwiss/dataregium:$version"
address="http://127.0.0.1:8000"

fail() { echo "ERROR   $1" >&2; exit 1; }
if docker info >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then engine=docker
elif podman info >/dev/null 2>&1 && podman compose version >/dev/null 2>&1; then engine=podman
else fail "neither Docker nor Podman with Compose answers; install one of them, or start it, and run this again"; fi

if [ "$(uname -s)" = Darwin ]; then default="$HOME/Library/Application Support/Dataregium"; else default="${XDG_DATA_HOME:-$HOME/.local/share}/dataregium"; fi
home="${DATAREGIUM_HOME:-$default}/containers"
(umask 077; mkdir -p "$home")
cd "$home"

if [ "${1:-}" = stop ]; then
  [ -f .env ] || fail "Dataregium has not been started here"
  exec $engine compose stop
fi

if [ "$(cat version 2>/dev/null)" != "$version" ]; then
  curl -fsSL --retry 3 -o bundle.tar.gz "$bundle" || fail "could not fetch $bundle"
  if command -v sha256sum >/dev/null; then sum=$(sha256sum bundle.tar.gz); else sum=$(shasum -a 256 bundle.tar.gz); fi
  [ "${sum%% *}" = "$bundle_sum" ] || { rm -f bundle.tar.gz; fail "$bundle is not the file this start file knows; nothing of it was used"; }
  tar -xzf bundle.tar.gz docker
  rm -f bundle.tar.gz
  echo "$version" >version
fi
if [ ! -f .env ]; then
  echo "Fetching Dataregium $version, the first time only ..."
  (umask 077; $engine run --rm --network none --entrypoint sh "$image" -c "dataregium init --local --tier bim-gis --path /tmp/new >/dev/null && cat /tmp/new" >new.env)
  # A name of its own beside another Dataregium in the same Docker.
  echo "COMPOSE_PROJECT_NAME=dataregium-local" >>new.env
  mv new.env .env
fi
$engine compose up -d --no-build
echo "Waiting for the server ..."
tries=0
until curl -fsS -o /dev/null "$address/healthz" 2>/dev/null; do
  tries=$((tries + 1))
  [ "$tries" -lt 120 ] || fail "the server did not answer; $engine compose logs in $home says why"
  sleep 1
done
if [ ! -f administrator-made ]; then
  $engine compose exec -T api dataregium user create admin --admin --project "My project"
  echo "Write the password down: the user is admin, and the password is not shown again. My project is there to start in."
  touch administrator-made
fi
echo "Dataregium runs on $address for this computer alone."
[ -z "${DATAREGIUM_NO_BROWSER:-}" ] || exit 0
if [ "$(uname -s)" = Darwin ]; then open "$address"; elif command -v xdg-open >/dev/null; then xdg-open "$address" >/dev/null 2>&1 || true; fi
