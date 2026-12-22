#!/bin/sh
# Skynode: runs before every start (see the egg's startup). txAdmin starts the game server from
# the server.cfg in its own folder, which ignores the Startup page. This copies the Startup page's
# FIVEM_LICENSE into that server.cfg and turns txAdmin's autostart on, so a key set there works
# like one saved on the panel's txAdmin page. Does nothing without a valid key.
# Source: skynodehost/eggs panelv2/fivem/license-sync.sh
KEY=$(printf '%s' "${FIVEM_LICENSE:-}" | tr -d ' \r\n')
printf '%s' "$KEY" | grep -Eq '^(cfxk_[A-Za-z0-9_]{1,60}_[A-Za-z0-9_]{1,20}|[A-Za-z0-9_]{32})$' || exit 0
CONF=txData/default/config.json
[ -f "$CONF" ] || exit 0
DATA=$(sed -n 's/.*"dataPath": *"\([^"]*\)".*/\1/p' "$CONF" | head -n 1)
CFG="${DATA%/}/server.cfg"
[ -n "$DATA" ] && [ -f "$CFG" ] || exit 0
if grep -Eq '^[[:space:]]*(set[[:space:]]+)?sv_licenseKey' "$CFG"; then
  grep -Fq "sv_licenseKey \"$KEY\"" "$CFG" || sed -i -E "s|^[[:space:]]*(set[[:space:]]+)?sv_licenseKey.*|sv_licenseKey \"$KEY\"|" "$CFG"
else
  sed -i "1i sv_licenseKey \"$KEY\"" "$CFG"
fi
sed -i 's/"autoStart": *false/"autoStart": true/' "$CONF"
echo "[skynode] license key from the Startup page is in ${CFG#/home/container/}"
