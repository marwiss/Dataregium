#!/bin/sh
# This file was generated with the assistance of an AI coding tool.
# Dataregium @VERSION@ on this computer (macOS and Linux): fetches what it needs the first time, then starts it.
# Everything lies in one folder, which is removed to uninstall. Nothing is reachable from other computers.
#   sh dataregium.sh [--no-browser]
set -eu

version="@VERSION@"
bundle_sum="@SHA256@"
uv="0.14.0"
bundle="${DATAREGIUM_BUNDLE:-https://github.com/marwiss/Dataregium/releases/download/v$version/dataregium-local-$version.tar.gz}"

fail() { echo "ERROR   $1" >&2; exit 1; }
[ "$(id -u)" != 0 ] || fail "do not start this as root"

case "$(uname -s) $(uname -m)" in
  "Linux x86_64") system="x86_64-unknown-linux-gnu"; uv_sum="5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9" ;;
  "Linux aarch64") system="aarch64-unknown-linux-gnu"; uv_sum="8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef" ;;
  "Darwin arm64") system="aarch64-apple-darwin"; uv_sum="9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1" ;;
  "Darwin x86_64") fail "a Mac with an Intel processor lacks ready-built parts; run Dataregium with Docker or Podman instead" ;;
  *) fail "there are no ready-built parts for $(uname -s) on $(uname -m)" ;;
esac

if [ "$(uname -s)" = Darwin ]; then default="$HOME/Library/Application Support/Dataregium"; else default="${XDG_DATA_HOME:-$HOME/.local/share}/dataregium"; fi
home="${DATAREGIUM_HOME:-$default}"
app="$home/app-$version"

# Fetch $1 to $2 and hold it to the SHA-256 $3 before anything reads it.
fetch() {
  curl -fsSL --retry 3 -o "$2" "$1" || fail "could not fetch $1"
  if command -v sha256sum >/dev/null; then sum=$(sha256sum "$2"); else sum=$(shasum -a 256 "$2"); fi
  [ "${sum%% *}" = "$3" ] || { rm -f "$2"; fail "$1 is not the file this start file knows; nothing of it was used"; }
}

if [ ! -f "$app/ready" ]; then
  echo "Fetching Dataregium $version to $home, the first time only ..."
  (umask 077; mkdir -p "$home")
  rm -rf "$app"; mkdir "$app"
  fetch "https://github.com/astral-sh/uv/releases/download/$uv/uv-$system.tar.gz" "$app/uv.tar.gz" "$uv_sum"
  tar -xzf "$app/uv.tar.gz" -C "$app" --strip-components 1
  fetch "$bundle" "$app/bundle.tar.gz" "$bundle_sum"
  tar -xzf "$app/bundle.tar.gz" -C "$app"
  export UV_CACHE_DIR="$app/cache" UV_PYTHON_INSTALL_DIR="$home/python" UV_NO_CONFIG=1 UV_LINK_MODE=copy
  "$app/uv" venv -q --managed-python --python 3.13 "$app/venv"
  "$app/uv" pip install -q --python "$app/venv" --require-hashes --only-binary :all: --find-links "$app/wheels" -r "$app/requirements.txt"
  rm -rf "$app/cache" "$app/uv.tar.gz" "$app/bundle.tar.gz" "$app/wheels"
  touch "$app/ready"
  # The releases before this one; the data lies beside them and stays.
  for old in "$home"/app-*; do [ "$old" = "$app" ] || rm -rf "$old"; done
fi
exec "$app/venv/bin/python" -m opencde.cli local --folder "$home" "$@"
