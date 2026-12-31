#!/usr/bin/env bash
set -euo pipefail

APPDIR="${APPDIR:?APPDIR is required}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/ojuny-media-creator/nix"
NP_LOCATION="$DATA"
STATE="$DATA/.nix-portable"
STORE="$STATE/nix/store"
TOOLS="$APPDIR/usr/bin/tools"
BWRAP="$TOOLS/bwrap"
PROOT="$TOOLS/proot"
BUSYBOX="$TOOLS/busybox"
NIX_STORE_BIN="@nixStoreBin@"
SEED_ID="@appExe@"

mkdir -p "$STATE/nix/var/nix" "$STATE/conf" "$STATE/empty"

rm -rf "$STATE/empty/homeless-shelter"
cat > "$STATE/empty/nix-clean-homeless" <<'EOF'
#!/bin/sh
if command -v rm >/dev/null 2>&1; then
  rm -rf /homeless-shelter
  exit 0
fi
for candidate in /usr/bin/rm /bin/rm /run/current-system/sw/bin/rm; do
  if [ -x "$candidate" ]; then
    "$candidate" -rf /homeless-shelter
    exit 0
  fi
done
exit 0
EOF
chmod +x "$STATE/empty/nix-clean-homeless"

cat > "$STATE/conf/nix.conf" <<'EOF'
build-users-group =
experimental-features = nix-command flakes
sandbox = false
pre-build-hook = /nix-clean-homeless
post-build-hook = /nix-clean-homeless
EOF

export NIX_CONF_DIR="$STATE/conf"
export NP_LOCATION="$NP_LOCATION"
export OJUNY_MEDIA_CREATOR_HOST_STORE="$STORE"

is_bwrap() {
  "$BWRAP" --bind "$STATE/empty" / --dev-bind /dev /dev --proc /proc \
    --bind "$TOOLS" /tools --bind "$STATE/nix" /nix \
    -- /tools/busybox true >/dev/null 2>&1
}

if is_bwrap; then
  RUNTIME=bwrap
else
  RUNTIME=proot
fi

run_ns() {
  local -a args
  local p name
  if [ "$RUNTIME" = "bwrap" ]; then
    args=("$BWRAP" --bind "$STATE/empty" / --dev-bind /dev /dev --proc /proc)
    for p in /*; do
      name="${p#/}"
      case "$name" in
        nix|dev|proc) continue ;;
      esac
      if [ -e "$p" ]; then
        args+=(--bind "$p" "$p")
      fi
    done
    args+=(--bind "$STATE/nix" /nix -- "$@")
    "${args[@]}"
  else
    args=("$PROOT" -r "$STATE/empty" -b /dev:/dev -b /proc:/proc)
    for p in /*; do
      name="${p#/}"
      case "$name" in
        nix|dev|proc) continue ;;
      esac
      if [ -e "$p" ]; then
        args+=(-b "$p:$p")
      fi
    done
    args+=(-b "$STATE/nix:/nix")
    args+=("$@")
    "${args[@]}"
  fi
}

if [ ! -f "$STATE/initialized" ] || [ "$(cat "$STATE/initialized" 2>/dev/null || true)" != "$SEED_ID" ]; then
  mkdir -p "$STATE"
  zstd -d -c "$APPDIR/usr/lib/ojuny-media-creator/store.tar.zst" | tar -xf - -C "$STATE"
  run_ns "$NIX_STORE_BIN" --load-db < "$APPDIR/usr/lib/ojuny-media-creator/registration"
  printf '%s\n' "$SEED_ID" > "$STATE/initialized"
fi

exec_placeholder() {
  run_ns "@appExe@" "$@"
}

exec_placeholder "$@"
