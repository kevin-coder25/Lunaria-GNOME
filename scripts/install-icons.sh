#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ICON_DEST="${HOME}/.local/share/icons"
TMP_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

echo "-> Cloning macOS 27 (Golden Gate) icon theme..."
git clone --depth=1 https://github.com/cesarconte/macos-goldengate-icons.git "${TMP_DIR}/macos-goldengate-icons"

mkdir -p "${ICON_DEST}"
echo "-> Installing Standard, Light, and Dark variants to ${ICON_DEST}..."
bash "${TMP_DIR}/macos-goldengate-icons/install.sh" -d "${ICON_DEST}" -n macOS-GoldenGate

for variant in macOS-GoldenGate macOS-GoldenGate-light macOS-GoldenGate-dark; do
  idx="${ICON_DEST}/${variant}/index.theme"
  if [ -f "${idx}" ]; then
    sed -i 's/^Inherits=.*/Inherits=Adwaita,hicolor,breeze/' "${idx}"
  fi
done

GG_APPS="${ICON_DEST}/macOS-GoldenGate/apps/scalable"
if [ -d "${GG_APPS}" ]; then
  declare -A APP_LINKS=(
    ["chatgpt.svg"]="gpt.svg"
    ["Cisco_Packet_Tracer_9.0.1.svg"]="packet.svg"
    ["claude-desktop.svg"]="claude.svg"
    ["org.gnome.NetworkDisplays.svg"]="preferences-desktop-display.svg"
    ["org.videolan.vlc.svg"]="org.videolan.VLC.svg"
    ["steam_icon_1222670.svg"]="steam.svg"
    ["tigervnc.svg"]="remote-desktop.svg"
  )

  for link_name in "${!APP_LINKS[@]}"; do
    target="${APP_LINKS[${link_name}]}"
    if [ ! -e "${GG_APPS}/${link_name}" ] && [ -e "${GG_APPS}/${target}" ]; then
      ln -s "${target}" "${GG_APPS}/${link_name}"
    fi
  done

  if [ -d "${REPO_ROOT}/icons/custom-apps" ]; then
    cp -n "${REPO_ROOT}/icons/custom-apps/"*.svg "${GG_APPS}/" 2>/dev/null || true
  fi
fi

echo "-> Rebuilding GTK icon caches..."
for variant in macOS-GoldenGate macOS-GoldenGate-light macOS-GoldenGate-dark; do
  if command -v gtk-update-icon-cache >/dev/null 2>&1 && [ -d "${ICON_DEST}/${variant}" ]; then
    gtk-update-icon-cache -f -t "${ICON_DEST}/${variant}"
  fi
done

echo "Done! macOS 27 Golden Gate icons installed (Standard, Light, Dark)."
