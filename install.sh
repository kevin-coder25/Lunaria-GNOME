#!/usr/bin/env bash
# Installs Lunaria-GNOME for the current user. No root needed.
#
#   ./install.sh                install or update
#   ./install.sh --with-icons   also install or update the icon pack
#   ./install.sh --uninstall    remove it and bring back the earlier look
set -euo pipefail
umask 022

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DATA_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}"
CONFIG_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}"
EXT_DIR="${DATA_DIR}/gnome-shell/extensions"
THEME_DIR="${HOME}/.themes/Lunaria-GNOME"
ICON_DIR="${HOME}/.local/share/icons/macOS-GoldenGate-dark"  # where install-icons.sh puts it
# How things looked before the first install, for --uninstall.
ORIGINAL="${DATA_DIR}/lunaria-gnome/original"
BACKUP_DIR="${DATA_DIR}/lunaria-install-backup-$(date +%Y%m%d-%H%M%S)"

EXTENSIONS=(
  lunaria-window-animations@kevin.local
  lunaria-dock-zoom@kevin.local
  lunaria-calendar-widget@kevin.local
)
GTK_FILES=(gtk-{3,4}.0/{gtk.css,gtk-dark.css,settings.ini})
# Schema, key and value, as gsettings prints them.
SETTINGS=(
  "org.gnome.desktop.interface color-scheme 'prefer-dark'"
  "org.gnome.desktop.interface gtk-theme 'Lunaria-GNOME'"
  "org.gnome.desktop.interface icon-theme 'macOS-GoldenGate-dark'"
  "org.gnome.shell.extensions.user-theme name 'Lunaria-GNOME'"
  "org.gnome.desktop.interface enable-animations true"
  "org.gnome.desktop.a11y.interface reduced-motion 'no-preference'"
)

say() { printf '%s\n' "$*"; }
warn() { printf 'Warning: %s\n' "$*" >&2; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

# edit_list KEY add|remove UUID: changes one of GNOME Shell's lists of extensions.
edit_list() {
  local key=$1 action=$2 uuid=$3 current item found=0
  local -a items=() result=()
  current=$(gsettings get org.gnome.shell "${key}") || return 1
  mapfile -t items < <(grep -oE "'[^']*'" <<<"${current}" || true)
  for item in "${items[@]}"; do
    if [[ ${item} == "'${uuid}'" ]]; then
      found=1
      [[ ${action} == remove ]] && continue
    fi
    result+=("${item}")
  done
  if [[ ${action} == add ]]; then
    [[ ${found} == 1 ]] && return 0
    result+=("'${uuid}'")
  elif [[ ${found} == 0 ]]; then
    return 0
  fi
  local IFS=,
  gsettings set org.gnome.shell "${key}" "[${result[*]}]"
}

check_files() {
  local path
  for path in theme/Lunaria-GNOME/index.theme "${GTK_FILES[@]/#/gtk-config/}" \
    "${EXTENSIONS[@]/#/extensions/}"; do
    [[ -e ${REPO_ROOT}/${path} ]] || die "${path} is missing. Download the whole repository again."
  done
}

save_original() {
  [[ ! -d ${ORIGINAL} ]] || return 0
  local file entry schema key value current
  rm -rf -- "${ORIGINAL}.new"
  mkdir -p -- "${ORIGINAL}.new"
  for file in "${GTK_FILES[@]}"; do
    # A file that is already ours comes from an older installer. There is no original to keep.
    if [[ -e ${CONFIG_DIR}/${file} || -L ${CONFIG_DIR}/${file} ]] &&
      ! cmp -s "${CONFIG_DIR}/${file}" "${REPO_ROOT}/gtk-config/${file}"; then
      mkdir -p -- "${ORIGINAL}.new/$(dirname "${file}")"
      cp -P -- "${CONFIG_DIR}/${file}" "${ORIGINAL}.new/${file}"  # a link stays a link
    fi
  done
  for entry in "${SETTINGS[@]}"; do
    read -r schema key value <<<"${entry}"
    current=$(gsettings get "${schema}" "${key}" 2>/dev/null) || continue
    [[ ${current} == "${value}" ]] || printf '%s %s %s\n' "${schema}" "${key}" "${current}"
  done >"${ORIGINAL}.new/settings"
  mv -- "${ORIGINAL}.new" "${ORIGINAL}"
}

install_theme() {
  say '-> Installing the theme...'
  local css="${THEME_DIR}/gnome-shell/gnome-shell.css" text
  mkdir -p -- "${HOME}/.themes"
  rm -rf -- "${THEME_DIR}"
  cp -r -- "${REPO_ROOT}/theme/Lunaria-GNOME" "${THEME_DIR}"
  text=$(<"${css}")
  printf '%s\n' "${text//__HOME__/"${HOME}"}" >"${css}"
}

install_gtk() {
  say '-> Installing the GTK3 and GTK4 configs...'
  local file target
  for file in "${GTK_FILES[@]}"; do
    target="${CONFIG_DIR}/${file}"
    cmp -s "${target}" "${REPO_ROOT}/gtk-config/${file}" && continue
    if [[ -e ${target} || -L ${target} ]]; then
      mkdir -p -- "${BACKUP_DIR}/$(dirname "${file}")"
      # Moved, not copied over: a link must not let us write into someone else's file.
      mv -- "${target}" "${BACKUP_DIR}/${file}"
    fi
    mkdir -p -- "$(dirname "${target}")"
    install -m 644 -- "${REPO_ROOT}/gtk-config/${file}" "${target}"
  done
  [[ ! -d ${BACKUP_DIR} ]] || say "   Your earlier GTK files are in ${BACKUP_DIR}"
}

install_extensions() {
  say '-> Installing the GNOME Shell extensions...'
  local ext source target supported version
  version=$(gnome-shell --version | grep -oE '[0-9]+' | head -n 1)
  mkdir -p -- "${EXT_DIR}"
  for ext in "${EXTENSIONS[@]}"; do
    source="${REPO_ROOT}/extensions/${ext}"
    target="${EXT_DIR}/${ext}"
    supported=$(tr -d '\n' <"${source}/metadata.json" | grep -oE '"shell-version": *\[[^]]*\]' |
      grep -oE '[0-9]+' | tr '\n' ' ')
    if [[ " ${supported}" != *" ${version} "* ]]; then
      warn "skipped ${ext}: it supports GNOME ${supported}and you have ${version}."
      continue
    fi
    if [[ -L ${target} ]]; then
      say "   ${ext} is a link, so its files were left alone."
    else
      rm -rf -- "${target}"
      cp -r -- "${source}" "${target}"
    fi
    # Written directly, because GNOME Shell only notices new extensions at the next login.
    edit_list disabled-extensions remove "${ext}" && edit_list enabled-extensions add "${ext}" ||
      warn "could not enable ${ext}. After logging in again, use the Extensions app."
  done
  [[ $(gsettings get org.gnome.shell disable-user-extensions) != true ]] ||
    warn 'extensions are switched off in GNOME. Turn them on in the Extensions app.'
  [[ $(gsettings get org.gnome.shell enabled-extensions) == *user-theme@* ]] ||
    warn 'turn on the "User Themes" extension, or the top bar and menus will not use the theme.'
  /usr/bin/python3 -c 'import cairo, gi
for name, version in (("Gtk", "4.0"), ("ECal", "2.0"), ("EDataServer", "1.2")):
    gi.require_version(name, version)' 2>/dev/null ||
    warn 'the calendar needs Python 3 with PyGObject, pycairo, GTK 4 and Evolution Data Server.'
}

apply_settings() {
  say '-> Applying the GNOME settings...'
  local entry schema key value
  for entry in "${SETTINGS[@]}"; do
    read -r schema key value <<<"${entry}"
    [[ ${key} == icon-theme && ! -d ${ICON_DIR} ]] && continue
    gsettings set "${schema}" "${key}" "${value}" 2>/dev/null || warn "could not set ${schema} ${key}."
  done
}

do_install() {
  local with_icons=$1
  command -v gnome-shell >/dev/null || die 'GNOME Shell was not found.'
  check_files
  save_original
  install_theme
  install_gtk
  if [[ ${with_icons} == 1 || ! -d ${ICON_DIR} ]]; then
    bash "${REPO_ROOT}/scripts/install-icons.sh" ||
      warn 'the icons could not be installed. Try again later with ./install.sh --with-icons'
  fi
  install_extensions
  apply_settings
  say ''
  say 'Lunaria-GNOME is installed. Log out and back in to finish.'
}

do_uninstall() {
  local ext file target entry schema key value saved
  check_files
  say '-> Removing the extensions...'
  for ext in "${EXTENSIONS[@]}"; do
    edit_list enabled-extensions remove "${ext}" || warn "could not disable ${ext}."
    # Without a trailing slash this removes a link, never what it leads to.
    rm -rf -- "${EXT_DIR:?}/${ext}"
  done

  say '-> Bringing back the earlier settings...'
  for entry in "${SETTINGS[@]}"; do
    read -r schema key value <<<"${entry}"
    # Anything changed since the install is the user's own choice.
    [[ $(gsettings get "${schema}" "${key}" 2>/dev/null) == "${value}" ]] || continue
    saved=$(grep -F "${schema} ${key} " "${ORIGINAL}/settings" 2>/dev/null) || saved=''
    if [[ -n ${saved} ]]; then
      gsettings set "${schema}" "${key}" "${saved#"${schema} ${key} "}" || warn "could not restore ${key}."
    elif [[ ${value} == *Lunaria* ]]; then
      gsettings reset "${schema}" "${key}" || warn "could not reset ${key}."
    fi
  done

  for file in "${GTK_FILES[@]}"; do
    target="${CONFIG_DIR}/${file}"
    [[ -e ${target} ]] || continue
    if ! cmp -s "${target}" "${REPO_ROOT}/gtk-config/${file}"; then
      warn "kept ${target}, because it is not the version from this repository."
    else
      rm -- "${target}"
      if [[ -e ${ORIGINAL}/${file} || -L ${ORIGINAL}/${file} ]]; then
        cp -P -- "${ORIGINAL}/${file}" "${target}"
      fi
    fi
  done
  rm -rf -- "${THEME_DIR}"
  # Kept next to the other backups, in case a file above was skipped.
  [[ ! -d ${ORIGINAL} ]] || mv -- "${ORIGINAL}" "${BACKUP_DIR}"
  rmdir -- "${ORIGINAL%/*}" 2>/dev/null || true
  say ''
  say 'Lunaria-GNOME is removed. The icon pack and your backups were kept.'
  say 'Log out and back in to finish.'
}

main() {
  local action=install with_icons=0 arg
  for arg in "$@"; do
    case "${arg}" in
      --with-icons) with_icons=1 ;;
      --uninstall) action=uninstall ;;
      -h | --help)
        say 'Usage: ./install.sh [--with-icons | --uninstall]'
        say '  --with-icons   Install/update the macOS 27 Golden Gate icon pack'
        say '  --uninstall    Remove Lunaria-GNOME and bring back the earlier look'
        exit 0
        ;;
      *) die "unknown option: ${arg} (try --help)" ;;
    esac
  done
  [[ ${EUID} -ne 0 ]] || die 'run this as your normal user, not with sudo.'
  command -v gsettings >/dev/null || die 'gsettings was not found. Lunaria-GNOME needs GNOME.'
  if [[ ${action} == uninstall ]]; then
    do_uninstall
  else
    do_install "${with_icons}"
  fi
}

main "$@"
