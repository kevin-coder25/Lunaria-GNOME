<div align="center">

# 🌌 Lunaria-GNOME

**Cosmic Aurora Glass desktop suite for GNOME 48–51**  
*Translucent midnight-indigo glass · macOS Genie animations · Wave dock zoom · Google Calendar & Reminders widget · macOS 27 Golden Gate icons*

[![GNOME Shell](https://img.shields.io/badge/GNOME%20Shell-48%20%7C%2049%20%7C%2050%20%7C%2051-5c85ff?style=for-the-badge&logo=gnome&logoColor=white)](https://www.gnome.org/)
[![GTK](https://img.shields.io/badge/GTK-3%20%26%204%20%2F%20libadwaita-38b6ff?style=for-the-badge&logo=gtk&logoColor=white)](https://gtk.org/)
[![Platform](https://img.shields.io/badge/Fedora-Wayland-6b7cff?style=for-the-badge&logo=fedora&logoColor=white)](https://fedoraproject.org/)
[![Icons](https://img.shields.io/badge/Icons-macOS%2027%20Golden%20Gate-7cc4ff?style=for-the-badge&logo=apple&logoColor=white)](https://github.com/cesarconte/macos-goldengate-icons)
[![License](https://img.shields.io/badge/License-MIT-42d692?style=for-the-badge)](LICENSE)

<br/>

<img src="assets/screenshots/desktop-widget-hero.jpg" alt="Lunaria-GNOME Cosmic Aurora Desktop with Google Calendar Widget" width="95%"/>

</div>

---

## ✨ What's Included

| Component | Path | Highlights |
| :--- | :--- | :--- |
| **Cosmic Aurora Glass Theme** | [`theme/Lunaria-GNOME/`](theme/Lunaria-GNOME/) | Borderless transparent top bar, midnight-indigo glass Quick Settings & Overview, 18px rounded windows, `#7cc4ff` sky-blue selection, and matching Chromium/Brave theme manifest |
| **Unified GTK3 & GTK4 Configs** | [`gtk-config/`](gtk-config/) | Consistent cosmic glass styling across libadwaita, raw GTK4, and non-CSD GTK3 apps (including dark-mode `menubar`/`toolbar` contrast for tools like `virt-manager`) |
| **macOS Genie Window Animations** | [`extensions/lunaria-window-animations@kevin.local/`](extensions/lunaria-window-animations@kevin.local/) | Custom `Clutter.DeformEffect` Genie minimize/unminimize + `360ms` `EASE_OUT_EXPO` maximize/unmaximize, synced seamlessly with rounded window corner borders |
| **macOS Wave Dock Zoom** | [`extensions/lunaria-dock-zoom@kevin.local/`](extensions/lunaria-dock-zoom@kevin.local/) | Smooth wave-style icon magnification on hover for Dash to Dock |
| **Google Calendar & Reminder Widget** | [`extensions/lunaria-calendar-widget@kevin.local/`](extensions/lunaria-calendar-widget@kevin.local/) | Top-right Wayland desktop widget (`Meta.WindowType.DESKTOP`) powered by GTK4 + Evolution Data Server with live **Google Calendar** and two-way **Google Tasks** reminders, plus a **Light / Dark / System** theme switch and real frosted-glass blur (GNOME 51 with GTK 4.24+; solid glass elsewhere) |
| **macOS 27 Golden Gate Icons** | [`scripts/install-icons.sh`](scripts/install-icons.sh) | Automated installer for Standard, Light, and Dark variants with Fedora GNOME fallback (`Adwaita,hicolor,breeze`) and custom app symlinks |

---

## 📸 Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshots/desktop-widget-hero.jpg" alt="Desktop with Google Calendar & Reminders Widget"/>
      <br/><sub><b>Cosmic Desktop & Calendar Widget</b> — floating spatial Google Calendar & Reminders widget with macOS 27 icons</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshots/notifications-dark-glass.jpg" alt="Dark Glass Calendar & Notifications Popover"/>
      <br/><sub><b>Dark Glass Notifications</b> — translucent notification center & calendar beside the desktop widget</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshots/quick-settings-dark-glass.jpg" alt="Dark Glass Quick Settings"/>
      <br/><sub><b>Dark Glass Quick Settings</b> — midnight-indigo frosted control center over desktop widget</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshots/apps-menu-glass.jpg" alt="Translucent Apps Menu"/>
      <br/><sub><b>Translucent Apps Menu</b> — cosmic glass application launcher with macOS 27 Golden Gate icons</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshots/desktop-cosmic.jpg" alt="Desktop and Light Quick Settings"/>
      <br/><sub><b>Light Crystal Glass Quick Settings</b> — borderless transparent top bar & earlier light glass look</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshots/calendar-glass.jpg" alt="Light Glass Calendar & Notifications Popover"/>
      <br/><sub><b>Light Glass Calendar Popover</b> — frosted translucent calendar & notifications over wallpaper</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshots/windows-unified.jpg" alt="Unified GTK4 and App Window Styling"/>
      <br/><sub><b>Unified Window Chrome</b> — consistent 18px rounded glass corners & sky-blue accents</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshots/genie-animation.jpg" alt="macOS Genie Minimize Animation"/>
      <br/><sub><b>macOS Genie Minimize Animation</b> — smooth warp effect synced with rounded corner frames</sub>
    </td>
  </tr>
</table>

---

## 🚀 Quick Install

```bash
git clone https://github.com/kevin-coder25/Lunaria-GNOME.git
cd Lunaria-GNOME
./install.sh --with-icons
```

> **Note:** On Wayland, newly added GNOME Shell extensions register on the next session start. **Log out and log back in** after installing so the Genie animations, dock zoom, and top-right Calendar & Reminders widget activate cleanly.

The installer changes your theme, icons, GTK config files and dark mode setting. It keeps a copy of what you had before.

### Uninstall

```bash
./install.sh --uninstall
```

This removes the theme and extensions and brings back your earlier settings and GTK files. The icon pack stays installed.

### Install Icons Only

If you only want the **macOS 27 (Golden Gate)** icon pack (Standard, Light, and Dark variants) adapted for Fedora GNOME:

```bash
./scripts/install-icons.sh
```

---

## 🧩 Recommended Companion Extensions

Enable these in **Extension Manager** for the complete look:

- **User Themes** — activates the `Lunaria-GNOME` GNOME Shell theme
- **Dash to Dock** — pairs with `lunaria-dock-zoom` for the floating bottom dock
- **Rounded Window Corners Reborn** — adds crisp rounded borders (fully synced with `lunaria-window-animations`)
- **Desktop Icons NG (DING)** — desktop icons layered cleanly behind the Calendar & Reminders widget

---

## 📁 Repository Structure

```text
Lunaria-GNOME/
├── assets/screenshots/       # Desktop, popover, window, and animation previews
├── extensions/
│   ├── lunaria-calendar-widget@kevin.local/   # Google Calendar & Reminders desktop widget
│   ├── lunaria-dock-zoom@kevin.local/         # macOS wave dock magnification
│   └── lunaria-window-animations@kevin.local/ # macOS Genie minimize & smooth maximize
├── gtk-config/
│   ├── gtk-3.0/              # GTK3 overrides & dark toolbar contrast rules
│   └── gtk-4.0/              # GTK4 / libadwaita overrides & sky-blue selection
├── icons/custom-apps/        # Extra custom app SVGs linked during icon install
├── scripts/
│   └── install-icons.sh      # Installs macOS 27 Golden Gate icons (Light/Dark/Standard)
├── theme/Lunaria-GNOME/      # GNOME Shell, GTK3, GTK4, and Chromium theme bundle
├── install.sh                # One-command installer & uninstaller
├── .gitignore
└── LICENSE                   # MIT License
```

---

## 💡 Tips & Troubleshooting

- **Google Calendar & Reminder Widget**: Click the person button on the widget, then **Add Google account**, and sign in through GNOME Settings (Online Accounts). The widget syncs your Google Calendars and **Google Tasks** (`My Tasks`) automatically every 5 minutes via Evolution Data Server—no extra OAuth setup required.
- **GTK3 Toolbar Contrast**: Keep **`macOS-GoldenGate-dark`** selected in **GNOME Tweaks** when using dark mode so toolbar action icons (e.g., `virt-manager`) render in bright ink.
- **Animations Disabled?**: Verify reduced motion is off:
  ```bash
  gsettings set org.gnome.desktop.interface enable-animations true
  gsettings set org.gnome.desktop.a11y.interface reduced-motion 'no-preference'
  ```

---

## 📄 License & Credits

- **Lunaria-GNOME** theme, scripts, and custom extensions are licensed under the **[MIT License](LICENSE)** (`Copyright (c) 2026 kevin`).
- The **macOS 27 (Golden Gate)** icon pack installed by [`scripts/install-icons.sh`](scripts/install-icons.sh) is fetched directly from [cesarconte/macos-goldengate-icons](https://github.com/cesarconte/macos-goldengate-icons) (GPL-3.0, based on [vinceliuice/WhiteSur-icon-theme](https://github.com/vinceliuice/WhiteSur-icon-theme)).
