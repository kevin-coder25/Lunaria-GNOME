#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WITH_ICONS=0

for arg in "$@"; do
  case "${arg}" in
    --with-icons) WITH_ICONS=1 ;;
    -h|--help)
      echo "Usage: ./install.sh [--with-icons]"
      echo "  --with-icons   Install/update the macOS 27 Golden Gate icon pack"
      exit 0
      ;;
  esac
done

BACKUP_DIR="${HOME}/.local/share/lunaria-install-backup-$(date +%Y%m%d-%H%M%S)"
echo "-> Installing Lunaria-GNOME theme..."
mkdir -p "${HOME}/.themes"
rm -rf "${HOME}/.themes/Lunaria-GNOME"
cp -r "${REPO_ROOT}/theme/Lunaria-GNOME" "${HOME}/.themes/Lunaria-GNOME"

SHELL_CSS="${HOME}/.themes/Lunaria-GNOME/gnome-shell/gnome-shell.css"
if [ -f "${SHELL_CSS}" ]; then
  sed -i "s|__HOME__|${HOME}|g" "${SHELL_CSS}"
fi

echo "-> Installing GTK3 and GTK4 configs..."
for ver in gtk-3.0 gtk-4.0; do
  target="${HOME}/.config/${ver}"
  if [ -d "${target}" ]; then
    mkdir -p "${BACKUP_DIR}"
    cp -r "${target}" "${BACKUP_DIR}/${ver}"
  fi
  mkdir -p "${target}"
  cp -r "${REPO_ROOT}/gtk-config/${ver}/"* "${target}/"
done

echo "-> Installing custom GNOME Shell extensions..."
EXT_DIR="${HOME}/.local/share/gnome-shell/extensions"
mkdir -p "${EXT_DIR}"
for ext in \
  lunaria-window-animations@kevin.local \
  lunaria-dock-zoom@kevin.local \
  lunaria-calendar-widget@kevin.local; do
  rm -rf "${EXT_DIR}/${ext}"
  cp -r "${REPO_ROOT}/extensions/${ext}" "${EXT_DIR}/${ext}"
done
chmod +x "${EXT_DIR}/lunaria-calendar-widget@kevin.local/widget.py"

if [ "${WITH_ICONS}" -eq 1 ] || [ ! -d "${HOME}/.local/share/icons/macOS-GoldenGate-dark" ]; then
  bash "${REPO_ROOT}/scripts/install-icons.sh"
fi

if command -v gsettings >/dev/null 2>&1; then
  echo "-> Applying GNOME settings..."
  gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark' || true
  gsettings set org.gnome.desktop.interface gtk-theme 'Lunaria-GNOME' || true
  gsettings set org.gnome.desktop.interface icon-theme 'macOS-GoldenGate-dark' || true
  gsettings set org.gnome.shell.extensions.user-theme name 'Lunaria-GNOME' || true
  gsettings set org.gnome.desktop.interface enable-animations true || true
  gsettings set org.gnome.desktop.a11y.interface reduced-motion 'no-preference' || true

  echo "-> Enabling Lunaria extensions..."
  for ext in \
    lunaria-window-animations@kevin.local \
    lunaria-dock-zoom@kevin.local \
    lunaria-calendar-widget@kevin.local; do
    gnome-extensions enable "${ext}" >/dev/null 2>&1 || true
  done
fi

echo ""
echo "Lunaria-GNOME installation complete!"
echo "If any new extensions do not appear immediately on Wayland, log out and log back in."
