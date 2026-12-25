#!/usr/bin/env python3
"""Lunaria Calendar & Reminders Desktop Widget (GTK4 + Evolution Data Server)."""

import calendar
import ctypes
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from pathlib import Path
import sys
import threading
import time

import cairo
import gi

gi.require_version("EDataServer", "1.2")
gi.require_version("ECal", "2.0")
gi.require_version("ICalGLib", "3.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Gtk", "4.0")

from gi.repository import ECal, EDataServer, Gdk, Gio, GLib, Graphene, Gsk, Gtk, ICalGLib, Pango


# Scene geometry (px). The margins around the plate leave room for its shadow.
PLATE_WIDTH = 344
PLATE_LEFT = 58
PLATE_RADIUS = 30
STAGE_TOP = 18
STAGE_RIGHT = 24
STAGE_BOTTOM = 34
WIDGET_WIDTH = PLATE_LEFT + PLATE_WIDTH + STAGE_RIGHT
ORNAMENT_TOP = 72
ORNAMENT_OVERLAP = 10

# Scene motion
PERSPECTIVE = 1100
MAX_TILT = 2.4  # degrees
ORNAMENT_DEPTH = 26
TILT_SPEED = 11.0

AUTO_REFRESH_SECONDS = 300
CLOCK_TICK_SECONDS = 60

THEMES = ("light", "dark", "system")
SETTINGS_FILE = Path(GLib.get_user_config_dir()) / "lunaria-calendar-widget" / "settings.ini"

LUNARIA_CSS = """
window.lunaria-desktop-widget,
window.lunaria-desktop-widget.background,
window.lunaria-desktop-widget.csd,
window.lunaria-desktop-widget:backdrop {
  background-color: transparent;
  background-image: none;
  border: none;
  outline: none;
  box-shadow: none;
  border-radius: 0px;
}

/* ---- Depth 0: main glass plate ---- */
/* The sheen is made of inset shadows because GTK draws a visible seam through
   rounded gradients while they are tilted in 3D. */
.lunaria-card {
  padding: 16px 16px 16px 20px;
  border-radius: 30px;
  background-color: rgba(17, 21, 46, 0.80);
  color: #eef3ff;
  border: 1px solid rgba(190, 214, 255, 0.24);
  box-shadow:
    inset 30px 60px 90px -40px rgba(150, 168, 255, 0.22),
    inset -20px -60px 90px -40px rgba(8, 11, 32, 0.30),
    inset 0 1px 0 rgba(255, 255, 255, 0.30),
    inset 0 -1px 0 rgba(120, 170, 255, 0.10),
    0 2px 5px rgba(3, 5, 16, 0.30),
    0 9px 20px rgba(3, 5, 16, 0.38);
}

/* ---- Depth 2: floating tab ornament ---- */
.ornament {
  padding: 5px;
  border-radius: 999px;
  background-color: rgba(38, 46, 94, 0.90);
  border: 1px solid rgba(205, 224, 255, 0.32);
  box-shadow:
    inset 0 14px 18px -8px rgba(196, 208, 255, 0.30),
    inset 0 1px 0 rgba(255, 255, 255, 0.38),
    0 2px 4px rgba(3, 5, 16, 0.34),
    0 8px 16px rgba(3, 5, 16, 0.42);
}

.tab-btn {
  min-width: 34px;
  min-height: 34px;
  padding: 0;
  border-radius: 999px;
  background-color: transparent;
  background-image: none;
  color: rgba(222, 232, 255, 0.80);
  border: 1px solid transparent;
  box-shadow: none;
}

.tab-btn:hover {
  color: #ffffff;
  background-color: rgba(200, 216, 255, 0.16);
}

.tab-btn.active {
  background-image: linear-gradient(145deg, #7486ff, #35a9f2);
  color: #ffffff;
  border-color: rgba(206, 230, 255, 0.55);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.42),
    0 3px 9px rgba(64, 140, 255, 0.46);
}

.tab-badge {
  min-width: 9px;
  min-height: 14px;
  padding: 0 3px;
  border-radius: 999px;
  background-color: #f4f7ff;
  color: #1c2450;
  font-size: 9px;
  font-weight: 800;
}

/* ---- Header ---- */
.header-day {
  font-size: 36px;
  font-weight: 300;
  color: #ffffff;
}

.header-date {
  font-size: 15px;
  font-weight: 700;
  color: #f7f9ff;
}

.header-subtitle {
  font-size: 11px;
  font-weight: 500;
  color: rgba(204, 220, 255, 0.84);
}

/* ---- Depth 1: raised glass controls ---- */
.icon-btn,
.nav-arrow-btn {
  min-width: 28px;
  min-height: 28px;
  padding: 2px;
  border-radius: 999px;
  background-color: rgba(168, 190, 255, 0.14);
  background-image: none;
  color: #e4ecff;
  border: 1px solid rgba(196, 216, 255, 0.16);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.18),
    0 2px 5px rgba(3, 5, 16, 0.24);
}

.icon-btn:hover,
.nav-arrow-btn:hover {
  background-color: rgba(178, 200, 255, 0.28);
  color: #ffffff;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.32),
    0 5px 11px rgba(3, 5, 16, 0.36);
}

.month-title-btn {
  padding: 3px 10px;
  min-height: 26px;
  border-radius: 999px;
  background-color: transparent;
  background-image: none;
  color: #f4f7ff;
  font-size: 13px;
  font-weight: 700;
  border: none;
  box-shadow: none;
}

.month-title-btn:hover {
  background-color: rgba(168, 190, 255, 0.18);
}

.weekday-label {
  font-size: 10px;
  font-weight: 700;
  color: rgba(190, 208, 252, 0.80);
  padding: 2px 0;
}

.day-btn {
  min-width: 34px;
  min-height: 34px;
  padding: 2px;
  border-radius: 13px;
  background-color: transparent;
  background-image: none;
  color: #f0f4ff;
  border: 1px solid transparent;
  box-shadow: none;
}

.day-btn.day-outside {
  color: rgba(190, 206, 246, 0.52);
}

.day-btn:hover {
  background-color: rgba(178, 200, 255, 0.20);
  border-color: rgba(206, 224, 255, 0.22);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.24),
    0 5px 11px rgba(3, 5, 16, 0.36);
}

.day-btn.day-selected {
  background-color: rgba(150, 180, 255, 0.26);
  border-color: rgba(190, 220, 255, 0.72);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.34),
    0 4px 10px rgba(3, 5, 16, 0.34);
}

.day-btn.day-today {
  background-image: linear-gradient(145deg, #7486ff, #2f9fea);
  color: #ffffff;
  border-color: rgba(206, 230, 255, 0.55);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.46),
    0 4px 12px rgba(64, 140, 255, 0.50);
}

.day-btn.day-today.day-selected {
  border-color: #ffffff;
}

.day-num {
  font-size: 12px;
  font-weight: 600;
}

.dot-strip {
  min-height: 5px;
}

.section-divider {
  min-height: 1px;
  background-color: rgba(190, 212, 255, 0.16);
  margin: 4px 0;
}

.section-heading {
  font-size: 12px;
  font-weight: 700;
  color: #e6edff;
}

.section-meta {
  font-size: 11px;
  color: rgba(198, 214, 252, 0.80);
}

.agenda-card,
.reminder-row {
  padding: 8px 10px;
  border-radius: 15px;
  background-color: rgba(150, 174, 255, 0.12);
  border: 1px solid rgba(196, 216, 255, 0.14);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.16),
    0 2px 5px rgba(3, 5, 16, 0.22);
}

.agenda-card:hover,
.reminder-row:hover {
  background-color: rgba(164, 188, 255, 0.20);
  border-color: rgba(206, 224, 255, 0.28);
}

/* Room for row shadows inside the scrollers, which clip their content. */
.depth-list {
  padding: 1px 3px 7px 3px;
}

.event-title {
  font-size: 12px;
  font-weight: 600;
  color: #f6f9ff;
}

.event-meta {
  font-size: 10px;
  color: rgba(202, 218, 254, 0.84);
}

.muted-note {
  font-size: 11px;
  color: rgba(200, 216, 252, 0.80);
  padding: 6px 2px;
}

/* Recessed well: sits below the plate */
.quick-entry {
  min-height: 32px;
  padding: 2px 12px;
  border-radius: 999px;
  background-color: rgba(6, 9, 24, 0.52);
  border: 1px solid rgba(190, 212, 255, 0.20);
  box-shadow: inset 0 2px 5px rgba(2, 3, 12, 0.46);
  color: #f6f9ff;
  font-size: 12px;
}

.quick-entry:focus-within {
  border-color: #62ccff;
  box-shadow:
    inset 0 2px 5px rgba(2, 3, 12, 0.46),
    0 0 0 2px rgba(78, 197, 255, 0.26);
}

.due-chip-btn {
  min-height: 30px;
  padding: 2px 10px;
  border-radius: 999px;
  background-color: rgba(168, 190, 255, 0.16);
  background-image: none;
  border: 1px solid rgba(196, 216, 255, 0.22);
  color: #dfe9ff;
  font-size: 11px;
  font-weight: 600;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18);
}

.due-chip-btn:hover {
  background-color: rgba(178, 200, 255, 0.30);
}

.add-btn {
  min-width: 30px;
  min-height: 30px;
  padding: 1px;
  border-radius: 999px;
  background-image: linear-gradient(145deg, #7486ff, #35a9f2);
  color: #ffffff;
  font-weight: 700;
  border: 1px solid rgba(206, 230, 255, 0.50);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.42),
    0 3px 9px rgba(64, 140, 255, 0.40);
}

.add-btn:hover {
  background-image: linear-gradient(145deg, #8695ff, #4dbbff);
}

.reminder-row check {
  min-width: 16px;
  min-height: 16px;
  padding: 0;
  border-radius: 999px;
  background-color: rgba(6, 9, 24, 0.42);
  background-image: none;
  border: 1px solid rgba(200, 220, 255, 0.56);
  box-shadow: inset 0 1px 3px rgba(2, 3, 12, 0.40);
  color: #ffffff;
}

.reminder-row check:hover {
  border-color: #8fd8ff;
}

.reminder-row check:checked {
  background-image: linear-gradient(145deg, #7486ff, #35a9f2);
  border-color: rgba(206, 230, 255, 0.55);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.36);
}

.reminder-title {
  font-size: 12px;
  font-weight: 500;
  color: #f0f4ff;
}

.reminder-title.completed {
  color: rgba(196, 210, 244, 0.60);
  text-decoration-line: line-through;
}

.due-badge {
  font-size: 10px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 999px;
  background-color: rgba(150, 174, 255, 0.22);
  color: #cbdcff;
}

.due-badge.overdue {
  background-color: rgba(255, 102, 122, 0.24);
  color: #ffb0bb;
}

.due-badge.today {
  background-color: rgba(56, 182, 255, 0.26);
  color: #aee5ff;
}

.delete-btn {
  min-width: 24px;
  min-height: 24px;
  padding: 2px;
  border-radius: 999px;
  background-color: transparent;
  background-image: none;
  color: rgba(200, 216, 250, 0.70);
  border: none;
  box-shadow: none;
}

.delete-btn:hover {
  background-color: rgba(255, 98, 120, 0.24);
  color: #ffb0bb;
}

.completed-toggle-btn {
  min-height: 18px;
  padding: 3px 8px;
  border-radius: 999px;
  background-color: transparent;
  background-image: none;
  color: rgba(200, 216, 252, 0.82);
  font-size: 11px;
  font-weight: 600;
  border: none;
  box-shadow: none;
}

.completed-toggle-btn:hover {
  background-color: rgba(168, 190, 255, 0.16);
}

.status-banner {
  font-size: 11px;
  color: #a4dcff;
  padding: 2px 4px;
}

.status-banner.error {
  color: #ffb0bb;
}

.lunaria-card button:focus-visible,
.ornament button:focus-visible {
  outline: 2px solid #8fd8ff;
  outline-offset: 1px;
}

scrollbar slider {
  min-width: 5px;
  border-radius: 999px;
  background-color: rgba(180, 204, 255, 0.34);
}

/* ---- Theme switch ---- */
.theme-switch {
  padding: 3px;
  border-radius: 999px;
  background-color: rgba(6, 9, 24, 0.46);
  border: 1px solid rgba(190, 212, 255, 0.16);
  box-shadow: inset 0 2px 5px rgba(2, 3, 12, 0.40);
}

.theme-btn {
  min-height: 24px;
  padding: 2px 8px;
  border-radius: 999px;
  background-color: transparent;
  background-image: none;
  color: rgba(214, 226, 255, 0.86);
  font-size: 11px;
  font-weight: 600;
  border: 1px solid transparent;
  box-shadow: none;
}

.theme-btn:hover {
  background-color: rgba(178, 200, 255, 0.18);
  color: #ffffff;
}

.theme-btn.active {
  background-color: rgba(168, 190, 255, 0.30);
  border-color: rgba(206, 224, 255, 0.34);
  color: #ffffff;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.28),
    0 2px 5px rgba(3, 5, 16, 0.30);
}

/* ==== Light theme: same geometry and depth, daylight glass ==== */
.light .lunaria-card {
  background-color: rgba(238, 243, 255, 0.88);
  color: #18204a;
  border-color: rgba(255, 255, 255, 0.78);
  box-shadow:
    inset 30px 60px 90px -40px rgba(255, 255, 255, 0.60),
    inset -20px -60px 90px -40px rgba(196, 210, 246, 0.34),
    inset 0 1px 0 rgba(255, 255, 255, 0.95),
    inset 0 -1px 0 rgba(96, 124, 190, 0.14),
    0 2px 5px rgba(24, 34, 80, 0.16),
    0 9px 20px rgba(24, 34, 80, 0.24);
}

.light .ornament {
  background-color: rgba(247, 250, 255, 0.95);
  border-color: rgba(255, 255, 255, 0.90);
  box-shadow:
    inset 0 -14px 18px -8px rgba(206, 219, 250, 0.55),
    inset 0 1px 0 #ffffff,
    0 2px 4px rgba(24, 34, 80, 0.18),
    0 8px 16px rgba(24, 34, 80, 0.26);
}

.light .tab-btn {
  color: #3c4776;
}

.light .tab-btn:hover {
  color: #18204a;
  background-color: rgba(70, 96, 190, 0.13);
}

.light .tab-btn.active,
.light .add-btn,
.light .day-btn.day-today {
  background-image: linear-gradient(145deg, #5266ee, #1a78cc);
  color: #ffffff;
  border-color: rgba(255, 255, 255, 0.60);
}

.light .add-btn:hover {
  background-image: linear-gradient(145deg, #4458e0, #146bba);
}

.light .day-btn.day-today.day-selected {
  border-color: #18204a;
}

.light .tab-badge {
  background-color: #18204a;
  color: #ffffff;
}

.light .header-day,
.light .header-date,
.light .month-title-btn,
.light .section-heading,
.light .event-title,
.light .reminder-title {
  color: #18204a;
}

.light .header-subtitle,
.light .weekday-label,
.light .section-meta,
.light .event-meta,
.light .muted-note,
.light .completed-toggle-btn {
  color: #46517f;
}

.light .icon-btn,
.light .nav-arrow-btn,
.light .due-chip-btn {
  background-color: rgba(255, 255, 255, 0.66);
  color: #2b3666;
  border-color: rgba(96, 120, 190, 0.22);
  box-shadow:
    inset 0 1px 0 #ffffff,
    0 2px 5px rgba(24, 34, 80, 0.13);
}

.light .icon-btn:hover,
.light .nav-arrow-btn:hover,
.light .due-chip-btn:hover {
  background-color: #ffffff;
  color: #18204a;
}

.light .month-title-btn:hover,
.light .completed-toggle-btn:hover {
  background-color: rgba(70, 96, 190, 0.12);
}

.light .day-btn {
  color: #18204a;
}

.light .day-btn.day-outside {
  color: rgba(48, 60, 112, 0.62);
}

.light .day-btn:hover {
  background-color: rgba(255, 255, 255, 0.80);
  border-color: rgba(96, 120, 190, 0.26);
  box-shadow: 0 5px 11px rgba(24, 34, 80, 0.20);
}

.light .day-btn.day-selected {
  background-color: rgba(82, 110, 230, 0.16);
  border-color: rgba(60, 92, 214, 0.76);
  box-shadow: 0 4px 10px rgba(24, 34, 80, 0.16);
}

.light .section-divider {
  background-color: rgba(60, 80, 150, 0.18);
}

.light .agenda-card,
.light .reminder-row {
  background-color: rgba(255, 255, 255, 0.58);
  border-color: rgba(96, 120, 190, 0.17);
  box-shadow:
    inset 0 1px 0 #ffffff,
    0 2px 5px rgba(24, 34, 80, 0.12);
}

.light .agenda-card:hover,
.light .reminder-row:hover {
  background-color: rgba(255, 255, 255, 0.86);
  border-color: rgba(96, 120, 190, 0.30);
}

.light .quick-entry,
.light .theme-switch {
  background-color: rgba(66, 86, 156, 0.12);
  border-color: rgba(70, 94, 170, 0.24);
  box-shadow: inset 0 2px 4px rgba(24, 34, 80, 0.13);
  color: #18204a;
}

.light .due-chip-btn {
  box-shadow: inset 0 1px 0 #ffffff;
}

.light .quick-entry placeholder,
.light .quick-entry > text > placeholder {
  color: #46517f;
  opacity: 1;
}

.light .quick-entry:focus-within {
  border-color: #2a6fd6;
  box-shadow:
    inset 0 2px 4px rgba(24, 34, 80, 0.13),
    0 0 0 2px rgba(42, 111, 214, 0.24);
}

.light .theme-btn {
  color: #3c4776;
}

.light .theme-btn:hover {
  background-color: rgba(255, 255, 255, 0.55);
  color: #18204a;
}

.light .theme-btn.active {
  background-color: #ffffff;
  border-color: rgba(96, 120, 190, 0.24);
  color: #18204a;
  box-shadow: 0 2px 5px rgba(24, 34, 80, 0.17);
}

.light .reminder-row check {
  background-color: rgba(255, 255, 255, 0.80);
  border-color: rgba(60, 80, 150, 0.62);
  box-shadow: inset 0 1px 2px rgba(24, 34, 80, 0.14);
}

.light .reminder-row check:checked {
  background-image: linear-gradient(145deg, #5266ee, #1a78cc);
  border-color: rgba(255, 255, 255, 0.60);
}

.light .reminder-title.completed {
  color: rgba(48, 60, 112, 0.70);
}

.light .due-badge {
  background-color: rgba(70, 96, 190, 0.15);
  color: #2c3c86;
}

.light .due-badge.overdue {
  background-color: rgba(214, 40, 70, 0.14);
  color: #a3152f;
}

.light .due-badge.today {
  background-color: rgba(20, 120, 210, 0.16);
  color: #0c4f8f;
}

.light .delete-btn {
  color: #56618e;
}

.light .delete-btn:hover {
  background-color: rgba(214, 40, 70, 0.14);
  color: #a3152f;
}

.light .status-banner {
  color: #0c4f8f;
}

.light .status-banner.error {
  color: #a3152f;
}

.light .lunaria-card button:focus-visible,
.light .ornament button:focus-visible {
  outline-color: #2a6fd6;
}

.light scrollbar slider {
  background-color: rgba(60, 80, 150, 0.36);
}

/* Motion is opt-in: the class is only set when the desktop allows animation. */
.motion button,
.motion .agenda-card,
.motion .reminder-row {
  transition: 180ms cubic-bezier(0.2, 0.8, 0.2, 1);
}

.motion .day-btn:hover,
.motion .icon-btn:hover,
.motion .nav-arrow-btn:hover,
.motion .add-btn:hover {
  transform: translateY(-1px) scale(1.05);
}

.motion .day-btn:active,
.motion .icon-btn:active,
.motion .nav-arrow-btn:active,
.motion .add-btn:active,
.motion .tab-btn:active {
  transform: scale(0.95);
}
"""

# Layered over LUNARIA_CSS only where the compositor can blur; without blur,
# glass this clear would leave text fighting with the wallpaper.
FROSTED_CSS = """
/* Frosted glass: GTK asks the compositor to blur whatever is behind these.
   They are separate from the glass because GTK drops the blur of anything
   that is rotated in 3D. */
.frost {
  backdrop-filter: blur(24px);
  border-radius: 30px;
}

.frost.ornament-frost {
  border-radius: 999px;
}

.lunaria-card {
  background-color: rgba(18, 22, 52, 0.56);
  border-color: rgba(226, 236, 255, 0.30);
  box-shadow:
    inset 30px 60px 90px -40px rgba(150, 168, 255, 0.22),
    inset -20px -60px 90px -40px rgba(8, 11, 32, 0.30),
    inset 0 1px 0 rgba(255, 255, 255, 0.46),
    inset 1px 0 0 rgba(255, 255, 255, 0.10),
    inset 0 -1px 0 rgba(150, 190, 255, 0.14),
    0 2px 5px rgba(3, 5, 16, 0.24),
    0 9px 20px rgba(3, 5, 16, 0.32);
}

.ornament {
  background-color: rgba(64, 76, 146, 0.66);
  border-color: rgba(226, 236, 255, 0.38);
}

.agenda-card,
.reminder-row {
  background-color: rgba(214, 226, 255, 0.11);
  border-color: rgba(226, 236, 255, 0.18);
}

.agenda-card:hover,
.reminder-row:hover {
  background-color: rgba(214, 226, 255, 0.19);
}

.header-subtitle,
.weekday-label,
.section-meta,
.event-meta,
.muted-note,
.completed-toggle-btn {
  color: rgba(222, 232, 255, 0.92);
}

.light .lunaria-card {
  background-color: rgba(241, 246, 255, 0.72);
  border-color: rgba(255, 255, 255, 0.86);
  box-shadow:
    inset 30px 60px 90px -40px rgba(255, 255, 255, 0.60),
    inset -20px -60px 90px -40px rgba(196, 210, 246, 0.34),
    inset 0 1px 0 #ffffff,
    inset 1px 0 0 rgba(255, 255, 255, 0.50),
    inset 0 -1px 0 rgba(96, 124, 190, 0.12),
    0 2px 5px rgba(24, 34, 80, 0.14),
    0 9px 20px rgba(24, 34, 80, 0.22);
}

.light .ornament {
  background-color: rgba(255, 255, 255, 0.72);
  border-color: rgba(255, 255, 255, 0.92);
}

.light .agenda-card,
.light .reminder-row {
  background-color: rgba(255, 255, 255, 0.46);
  border-color: rgba(255, 255, 255, 0.66);
}

.light .agenda-card:hover,
.light .reminder-row:hover {
  background-color: rgba(255, 255, 255, 0.72);
}

.light .icon-btn,
.light .nav-arrow-btn,
.light .due-chip-btn {
  background-color: rgba(255, 255, 255, 0.52);
}

.light .header-subtitle,
.light .weekday-label,
.light .section-meta,
.light .event-meta,
.light .muted-note,
.light .completed-toggle-btn {
  color: #2c365f;
}

.light .day-btn.day-outside {
  color: rgba(34, 44, 88, 0.66);
}
"""


@dataclass
class CalendarEvent:
    summary: str
    start_date: date
    start_dt: datetime | None
    end_dt: datetime | None
    all_day: bool
    source_name: str
    color: str


@dataclass
class ReminderItem:
    uid: str
    source_uid: str
    source_name: str
    backend: str
    summary: str
    completed: bool
    due_date: date | None


def _month_grid_bounds(year: int, month: int) -> tuple[date, date]:
    cal = calendar.Calendar(firstweekday=6)  # Sunday first
    weeks = cal.monthdatescalendar(year, month)
    return weeks[0][0], weeks[-1][-1]


def _ical_time_to_local_dt(it: ICalGLib.Time) -> datetime:
    tz = it.get_timezone()
    if tz is None:
        tz = ICalGLib.Timezone.get_utc_timezone() if it.is_utc() else None
    if tz is not None:
        ts = it.as_timet_with_zone(tz)
        return datetime.fromtimestamp(ts)
    return datetime(
        it.get_year(),
        max(1, it.get_month()),
        max(1, it.get_day()),
        it.get_hour(),
        it.get_minute(),
        it.get_second(),
    )


def _format_event_time(ev: CalendarEvent) -> str:
    if ev.all_day or ev.start_dt is None:
        return "All day"
    if ev.end_dt is not None and ev.start_dt.date() < ev.end_dt.date():
        day_end = datetime.combine(ev.start_date + timedelta(days=1), datetime.min.time())
        if ev.start_date > ev.start_dt.date():
            if ev.end_dt >= day_end:
                return "All day"
            return f"Until {ev.end_dt.strftime('%-I:%M %p')}"
    start_str = ev.start_dt.strftime("%-I:%M %p")
    if ev.end_dt is not None and ev.end_dt > ev.start_dt:
        end_str = ev.end_dt.strftime("%-I:%M %p")
        return f"{start_str} – {end_str}"
    return start_str


def _make_color_badge(
    hex_color: str, width: int, height: int, rounded: bool = False, darken: bool = False
) -> Gtk.DrawingArea:
    area = Gtk.DrawingArea()
    area.set_content_width(width)
    area.set_content_height(height)

    rgba = _parse_hex_rgba(hex_color)
    if darken:  # pastel calendar colours are too faint on light glass
        rgba = (*(channel * 0.68 for channel in rgba[:3]), rgba[3])

    def draw(_da, cr, w, h):
        r, g, b, a = rgba
        cr.set_source_rgba(r, g, b, a)
        if rounded:
            cr.arc(w / 2.0, h / 2.0, min(w, h) / 2.0, 0, 6.283185307)
            cr.fill()
        else:
            cr.rectangle(0, 0, w, h)
            cr.fill()

    area.set_draw_func(draw)
    return area


def _parse_hex_rgba(color_str: str) -> tuple[float, float, float, float]:
    s = (color_str or "").strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 6:
            try:
                return (
                    int(h[0:2], 16) / 255.0,
                    int(h[2:4], 16) / 255.0,
                    int(h[4:6], 16) / 255.0,
                    1.0,
                )
            except ValueError:
                pass
        elif len(h) == 3:
            try:
                return (
                    int(h[0] * 2, 16) / 255.0,
                    int(h[1] * 2, 16) / 255.0,
                    int(h[2] * 2, 16) / 255.0,
                    1.0,
                )
            except ValueError:
                pass
    return (0.486, 0.769, 1.0, 1.0)


class EdsBackend:
    """Thread-safe Evolution Data Server backend for Google Calendar & Google Tasks."""

    def __init__(self):
        self._lock = threading.Lock()
        self._registry = None
        self._cal_clients: dict[str, tuple[ECal.Client, str, str]] = {}
        self._task_clients: dict[str, tuple[ECal.Client, str, str]] = {}
        self._primary_task_uid: str | None = None

    def _ensure_registry(self):
        if self._registry is None:
            self._registry = EDataServer.SourceRegistry.new_sync(None)

    def _connect_calendars(self) -> list[tuple[str, ECal.Client, str, str]]:
        self._ensure_registry()
        results = []
        for src in self._registry.list_sources(EDataServer.SOURCE_EXTENSION_CALENDAR):
            if not src.get_enabled():
                continue
            uid = src.get_uid()
            ext = src.get_extension(EDataServer.SOURCE_EXTENSION_CALENDAR)
            name = src.get_display_name() or "Calendar"
            color = (ext.get_color() or "#7cc4ff") if ext else "#7cc4ff"
            client = self._cal_clients.get(uid, (None,))[0]
            if client is None:
                try:
                    client = ECal.Client.connect_sync(src, ECal.ClientSourceType.EVENTS, 5, None)
                    self._cal_clients[uid] = (client, name, color)
                except Exception:
                    continue
            else:
                self._cal_clients[uid] = (client, name, color)
            results.append((uid, client, name, color))
        return results

    def _connect_task_lists(self) -> list[tuple[str, ECal.Client, str, str]]:
        self._ensure_registry()
        results = []
        gtasks_uid = None
        fallback_uid = None
        for src in self._registry.list_sources(EDataServer.SOURCE_EXTENSION_TASK_LIST):
            if not src.get_enabled():
                continue
            uid = src.get_uid()
            ext = src.get_extension(EDataServer.SOURCE_EXTENSION_TASK_LIST)
            name = src.get_display_name() or "Tasks"
            backend = (ext.get_backend_name() or "") if ext else ""
            client = self._task_clients.get(uid, (None,))[0]
            if client is None:
                try:
                    client = ECal.Client.connect_sync(src, ECal.ClientSourceType.TASKS, 5, None)
                    self._task_clients[uid] = (client, name, backend)
                except Exception:
                    continue
            else:
                self._task_clients[uid] = (client, name, backend)
            results.append((uid, client, name, backend))
            if backend == "gtasks" and gtasks_uid is None:
                gtasks_uid = uid
            if fallback_uid is None:
                fallback_uid = uid
        self._primary_task_uid = gtasks_uid or fallback_uid
        return results

    def fetch_month_and_upcoming(
        self, year: int, month: int
    ) -> tuple[dict[date, list[CalendarEvent]], list[CalendarEvent], int]:
        with self._lock:
            calendars = self._connect_calendars()

        grid_start, grid_end = _month_grid_bounds(year, month)
        today = date.today()
        range_start = min(grid_start, today) - timedelta(days=1)
        range_end = max(grid_end, today + timedelta(days=14)) + timedelta(days=2)

        start_ts = int(time.mktime((range_start.year, range_start.month, range_start.day, 0, 0, 0, 0, 0, -1)))
        end_ts = int(time.mktime((range_end.year, range_end.month, range_end.day, 23, 59, 59, 0, 0, -1)))

        events_by_day: dict[date, list[CalendarEvent]] = {}
        upcoming: list[CalendarEvent] = []
        upcoming_end = today + timedelta(days=14)

        for _uid, client, source_name, color in calendars:
            raw_instances: list[tuple[str, bool, date, date, datetime | None, datetime | None]] = []

            def on_instance(icomp, istart, iend, _data=None):
                summary = (icomp.get_summary() or "").strip() or "(Untitled event)"
                all_day = bool(istart.is_date())
                if all_day:
                    s_date = date(istart.get_year(), max(1, istart.get_month()), max(1, istart.get_day()))
                    e_date = date(iend.get_year(), max(1, iend.get_month()), max(1, iend.get_day()))
                    if e_date <= s_date:
                        e_date = s_date + timedelta(days=1)
                    raw_instances.append((summary, True, s_date, e_date, None, None))
                else:
                    s_dt = _ical_time_to_local_dt(istart)
                    e_dt = _ical_time_to_local_dt(iend)
                    s_date = s_dt.date()
                    # Cover every day touched; ending at midnight excludes that day.
                    last = max(s_dt, e_dt - timedelta(microseconds=1))
                    e_date = last.date() + timedelta(days=1)
                    raw_instances.append((summary, False, s_date, e_date, s_dt, e_dt))
                return True

            try:
                client.generate_instances_sync(start_ts, end_ts, None, on_instance)
            except Exception:
                continue

            for summary, all_day, s_date, e_date, s_dt, e_dt in raw_instances:
                span_days = min(31, max(1, (e_date - s_date).days))
                for offset in range(span_days):
                    d = s_date + timedelta(days=offset)
                    ev = CalendarEvent(
                        summary=summary,
                        start_date=d,
                        start_dt=s_dt,
                        end_dt=e_dt,
                        all_day=all_day,
                        source_name=source_name,
                        color=color,
                    )
                    events_by_day.setdefault(d, []).append(ev)
                    if offset == 0 and today <= d <= upcoming_end:
                        upcoming.append(ev)

        for d, lst in events_by_day.items():
            lst.sort(key=lambda e: (not e.all_day, e.start_dt or datetime.min, e.summary.lower()))

        upcoming.sort(key=lambda e: (e.start_date, not e.all_day, e.start_dt or datetime.min, e.summary.lower()))
        return events_by_day, upcoming, len(calendars)

    def fetch_reminders(self) -> tuple[list[ReminderItem], str]:
        with self._lock:
            task_lists = self._connect_task_lists()

        items: list[ReminderItem] = []
        primary_label = "No task list"
        for uid, client, name, backend in task_lists:
            if uid == self._primary_task_uid:
                primary_label = f"{name} ({'Google Tasks' if backend == 'gtasks' else 'Local'})"
            try:
                _ok, comps = client.get_object_list_as_comps_sync("#t", None)
            except Exception:
                continue

            for comp in comps:
                ic = comp.get_icalcomponent()
                if ic is None:
                    continue
                t_uid = ic.get_uid()
                if not t_uid:
                    continue
                summary = (ic.get_summary() or "").strip() or "(Untitled reminder)"
                completed = ic.get_status() == ICalGLib.PropertyStatus.COMPLETED
                due_it = ic.get_due()
                due_date = None
                if due_it is not None and not due_it.is_null_time():
                    y, m, d = due_it.get_year(), due_it.get_month(), due_it.get_day()
                    if y > 0 and m > 0 and d > 0:
                        due_date = date(y, m, d)
                items.append(
                    ReminderItem(
                        uid=t_uid,
                        source_uid=uid,
                        source_name=name,
                        backend=backend,
                        summary=summary,
                        completed=completed,
                        due_date=due_date,
                    )
                )

        items.sort(key=lambda r: (r.completed, r.due_date is None, r.due_date or date.max, r.summary.lower()))
        return items, primary_label

    def refresh_remote(self):
        with self._lock:
            calendars = self._connect_calendars()
            task_lists = self._connect_task_lists()

        for _uid, client, _name, _color in calendars:
            try:
                client.refresh_sync(None)
            except Exception:
                pass
        for _uid, client, _name, _backend in task_lists:
            try:
                client.refresh_sync(None)
            except Exception:
                pass

    def add_reminder(self, summary: str, due_date: date | None) -> str:
        with self._lock:
            if not self._task_clients:
                self._connect_task_lists()
            target_uid = self._primary_task_uid
            entry = self._task_clients.get(target_uid) if target_uid else None

        if entry is None:
            raise RuntimeError("No task list configured in GNOME Online Accounts.")

        client, _name, _backend = entry
        comp = ICalGLib.Component.new(ICalGLib.ComponentKind.VTODO_COMPONENT)
        comp.set_summary(summary.strip())
        comp.set_status(ICalGLib.PropertyStatus.NEEDSACTION)
        if due_date is not None:
            t_due = ICalGLib.Time.new_null_time()
            t_due.set_date(due_date.year, due_date.month, due_date.day)
            t_due.set_is_date(True)
            comp.set_due(t_due)

        ok, out_uid = client.create_object_sync(comp, ECal.OperationFlags.NONE, None)
        if not ok:
            raise RuntimeError("Failed to create reminder in Evolution Data Server.")
        return out_uid

    def toggle_reminder(self, source_uid: str, uid: str, completed: bool):
        with self._lock:
            if source_uid not in self._task_clients:
                self._connect_task_lists()
            entry = self._task_clients.get(source_uid)

        if entry is None:
            raise RuntimeError("Task list unavailable.")

        client, _name, _backend = entry
        ok, ic = client.get_object_sync(uid, None, None)
        if not ok or ic is None:
            raise RuntimeError("Reminder no longer exists.")

        while True:
            prop = ic.get_first_property(ICalGLib.PropertyKind.COMPLETED_PROPERTY)
            if not prop:
                break
            ic.remove_property(prop)

        if completed:
            ic.set_status(ICalGLib.PropertyStatus.COMPLETED)
            t_done = ICalGLib.Time.new_current_with_zone(ICalGLib.Timezone.get_utc_timezone())
            ic.add_property(ICalGLib.Property.new_completed(t_done))
        else:
            ic.set_status(ICalGLib.PropertyStatus.NEEDSACTION)

        client.modify_object_sync(ic, ECal.ObjModType.THIS, ECal.OperationFlags.NONE, None)

    def delete_reminder(self, source_uid: str, uid: str):
        with self._lock:
            if source_uid not in self._task_clients:
                self._connect_task_lists()
            entry = self._task_clients.get(source_uid)

        if entry is None:
            raise RuntimeError("Task list unavailable.")

        client, _name, _backend = entry
        client.remove_object_sync(uid, None, ECal.ObjModType.ALL, ECal.OperationFlags.NONE, None)


def _load_theme() -> str:
    """Saved theme choice; anything missing or unreadable means "system"."""
    keyfile = GLib.KeyFile()
    try:
        keyfile.load_from_file(str(SETTINGS_FILE), GLib.KeyFileFlags.NONE)
        theme = keyfile.get_string("appearance", "theme")
    except GLib.Error:
        return "system"
    return theme if theme in THEMES else "system"


def _save_theme(theme: str):
    keyfile = GLib.KeyFile()
    keyfile.set_string("appearance", "theme", theme)
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        keyfile.save_to_file(str(SETTINGS_FILE))
    except (OSError, GLib.Error) as exc:
        # The choice still applies for this session.
        print(f"Could not save theme: {exc}", file=sys.stderr)


def _interface_settings() -> Gio.Settings | None:
    """GNOME's interface settings, or None where the schema isn't installed."""
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup("org.gnome.desktop.interface", True) if source else None
    if schema is None or not schema.has_key("color-scheme"):
        return None
    return Gio.Settings.new("org.gnome.desktop.interface")


def _motion_allowed(settings: Gtk.Settings | None) -> bool:
    """Whether the desktop's accessibility settings permit animation."""
    if settings is None or not settings.get_property("gtk-enable-animations"):
        return False
    # Only present in newer GTK releases.
    if settings.find_property("gtk-interface-reduced-motion") is not None:
        return int(settings.get_property("gtk-interface-reduced-motion")) != 1
    return True


class SpatialLayout(Gtk.LayoutManager):
    """Places the glass plate and its ornament, each at its own depth.

    Depth is applied as an allocation transform (not only while drawing), so
    GTK's hit testing always agrees with what is on screen.
    """

    def do_get_request_mode(self, _widget):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_measure(self, stage, orientation, _for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            size = PLATE_LEFT + stage.plate_width() + STAGE_RIGHT
        else:
            plate_h = stage.plate.measure(Gtk.Orientation.VERTICAL, stage.plate_width())[1]
            size = STAGE_TOP + plate_h + STAGE_BOTTOM
            if stage.ornament.should_layout():
                orn_h = stage.ornament.measure(Gtk.Orientation.VERTICAL, -1)[1]
                size = max(size, STAGE_TOP + ORNAMENT_TOP + orn_h + STAGE_BOTTOM)
        return size, size, -1, -1

    def do_allocate(self, stage, _width, height, _baseline):
        plate_w = stage.plate_width()
        plate_h = stage.plate.measure(Gtk.Orientation.VERTICAL, plate_w)[1]
        plate_h = max(plate_h, height - STAGE_TOP - STAGE_BOTTOM)
        stage.plate_rect = (PLATE_LEFT, STAGE_TOP, plate_w, plate_h)
        stage.plate.allocate(plate_w, plate_h, -1, stage.depth_transform(stage.plate_rect, 0))

        stage.ornament_rect = None
        if stage.ornament.should_layout():
            orn_w = stage.ornament.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
            orn_h = stage.ornament.measure(Gtk.Orientation.VERTICAL, orn_w)[1]
            stage.ornament_rect = (
                PLATE_LEFT + ORNAMENT_OVERLAP - orn_w, STAGE_TOP + ORNAMENT_TOP, orn_w, orn_h,
            )
            stage.ornament.allocate(
                orn_w, orn_h, -1, stage.depth_transform(stage.ornament_rect, ORNAMENT_DEPTH)
            )
        stage.allocate_frost(stage.plate_frost, stage.plate_rect, 0)
        stage.allocate_frost(stage.ornament_frost, stage.ornament_rect, ORNAMENT_DEPTH)
        stage.sync_input_region()


class SpatialStage(Gtk.Box):
    """Scene holding the plate and ornament; tilts gently towards the pointer.

    At rest every transform is a whole-pixel translation, so text stays crisp.
    """

    def __init__(self, plate: Gtk.Widget, ornament: Gtk.Widget):
        super().__init__()
        self.plate = plate
        self.ornament = ornament
        self.plate_rect = None
        self.ornament_rect = None
        self.motion_enabled = True
        self._region_key = None
        self._tick_id = 0
        self._last_frame_us = 0
        # Current and target pose: pointer x/y in -1..1, and hover amount 0..1.
        self._pose = [0.0, 0.0, 0.0]
        self._target = [0.0, 0.0, 0.0]
        # Flat blur layers that sit behind the glass and follow its outline
        self.plate_frost = Gtk.Box()
        self.ornament_frost = Gtk.Box()
        self.ornament_frost.add_css_class("ornament-frost")
        for frost in (self.plate_frost, self.ornament_frost):
            frost.add_css_class("frost")
            frost.set_can_target(False)
            self.append(frost)
        self.append(plate)
        self.append(ornament)
        self.set_layout_manager(SpatialLayout())

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._on_pointer)
        motion.connect("motion", self._on_pointer)
        motion.connect("leave", lambda _c: self._aim(0.0, 0.0, 0.0))
        self.add_controller(motion)
        self.connect("map", self._on_map)

    def set_motion_enabled(self, enabled: bool):
        self.motion_enabled = enabled
        if not enabled:
            self._pose = [0.0, 0.0, 0.0]
            self._target = [0.0, 0.0, 0.0]
            self.queue_allocate()

    def plate_width(self) -> int:
        """Design width, or more if large fonts make the content need it."""
        return max(PLATE_WIDTH, self.plate.measure(Gtk.Orientation.HORIZONTAL, -1)[0])

    def is_flat(self) -> bool:
        return not any(self._pose)

    def depth_transform(self, rect, depth: float) -> Gsk.Transform:
        x, y, _w, _h = rect
        if self.is_flat():
            return Gsk.Transform.new().translate(Graphene.Point().init(x, y))
        px, py, hover = self._pose
        _x, _y, plate_w, plate_h = self.plate_rect
        # All layers share the plate's centre as pivot, so they move as one scene.
        cx, cy = PLATE_LEFT + plate_w / 2, STAGE_TOP + plate_h / 2
        return (
            Gsk.Transform.new()
            .translate(Graphene.Point().init(cx, cy))
            .perspective(PERSPECTIVE)
            .rotate_3d(-py * MAX_TILT, Graphene.Vec3().init(1, 0, 0))
            .rotate_3d(px * MAX_TILT, Graphene.Vec3().init(0, 1, 0))
            .translate_3d(Graphene.Point3D().init(x - cx, y - cy, depth * hover))
        )

    def frost_rect(self, rect, depth: float) -> tuple[int, int, int, int]:
        """Largest upright rectangle inside a (possibly tilted) layer."""
        if self.is_flat():
            return rect
        _x, _y, w, h = rect
        transform = self.depth_transform(rect, depth)
        corners = []
        for px, py in ((0, 0), (w, 0), (0, h), (w, h)):
            b = transform.transform_bounds(Graphene.Rect().init(px, py, 0, 0))
            corners.append((b.get_x(), b.get_y()))
        tl, tr, bl, br = corners
        left, top = math.ceil(max(tl[0], bl[0])), math.ceil(max(tl[1], tr[1]))
        right, bottom = math.floor(min(tr[0], br[0])), math.floor(min(bl[1], br[1]))
        return left, top, max(1, right - left), max(1, bottom - top)

    def allocate_frost(self, frost: Gtk.Widget, rect, depth: float):
        frost.set_child_visible(rect is not None)
        if rect is None:
            return
        x, y, w, h = self.frost_rect(rect, depth)
        frost.measure(Gtk.Orientation.HORIZONTAL, -1)
        frost.allocate(w, h, -1, Gsk.Transform.new().translate(Graphene.Point().init(x, y)))

    def _on_pointer(self, _controller, x: float, y: float):
        if not self.motion_enabled or self.plate_rect is None:
            return
        left, top, w, h = self.plate_rect
        nx = max(-1.0, min(1.0, (x - left) / w * 2 - 1))
        ny = max(-1.0, min(1.0, (y - top) / h * 2 - 1))
        self._aim(nx, ny, 1.0)

    def _aim(self, x: float, y: float, hover: float):
        if not self.motion_enabled:
            return
        self._target = [x, y, hover]
        if not self._tick_id and self._target != self._pose:
            self._last_frame_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _on_tick(self, _widget, clock) -> bool:
        now = clock.get_frame_time()
        dt = min(0.05, (now - self._last_frame_us) / 1e6) if self._last_frame_us else 1 / 60
        self._last_frame_us = now
        settled = self.advance(dt)
        self.queue_allocate()
        self.queue_draw()
        if settled:
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def advance(self, dt: float) -> bool:
        """Ease the pose towards its target; returns True once it has arrived."""
        k = 1 - math.exp(-dt * TILT_SPEED)
        self._pose = [p + (t - p) * k for p, t in zip(self._pose, self._target)]
        if all(abs(t - p) < 0.004 for p, t in zip(self._pose, self._target)):
            self._pose = list(self._target)
            return True
        return False

    def do_snapshot(self, snapshot):
        self.snapshot_child(self.plate_frost, snapshot)
        self.snapshot_child(self.ornament_frost, snapshot)
        self.snapshot_child(self.plate, snapshot)
        self._draw_highlight(snapshot)
        self.snapshot_child(self.ornament, snapshot)

    def _draw_highlight(self, snapshot):
        """Soft light on the glass that follows the pointer.

        Drawn flat, within the plate's outline: see the note on the sheen in
        LUNARIA_CSS about gradients and 3D transforms.
        """
        px, py, hover = self._pose
        if hover <= 0 or self.plate_rect is None:
            return
        x, y, w, h = self.frost_rect(self.plate_rect, 0)
        bounds = Graphene.Rect().init(0, 0, w, h)
        clip = Gsk.RoundedRect()
        clip.init_from_rect(bounds, PLATE_RADIUS)
        stops = []
        for offset, alpha in ((0.0, 0.11 * hover), (1.0, 0.0)):
            stop = Gsk.ColorStop()
            stop.offset = offset
            stop.color = Gdk.RGBA(red=0.80, green=0.88, blue=1.0, alpha=alpha)
            stops.append(stop)
        snapshot.save()
        snapshot.translate(Graphene.Point().init(x, y))
        snapshot.push_rounded_clip(clip)
        centre = Graphene.Point().init((px + 1) / 2 * w, (py + 1) / 2 * h)
        snapshot.append_radial_gradient(bounds, centre, 190, 190, 0, 1, stops)
        snapshot.pop()
        snapshot.restore()

    def _on_map(self, _widget):
        self._region_key = None
        self.sync_input_region()

    def input_rects(self) -> list[tuple[int, int, int, int]]:
        return [r for r in (self.plate_rect, self.ornament_rect) if r is not None]

    def sync_input_region(self):
        """Let clicks on the transparent margins reach the desktop icons below."""
        native = self.get_native()
        surface = native.get_surface() if native is not None else None
        rects = self.input_rects()
        if surface is None or not self.get_mapped() or rects == self._region_key:
            return
        self._region_key = rects
        region = cairo.Region([
            cairo.RectangleInt(int(x) - 4, int(y) - 4, int(w) + 8, int(h) + 8) for x, y, w, h in rects
        ])
        surface.set_input_region(region)


class LunariaCalendarWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Lunaria Calendar")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(WIDGET_WIDTH, -1)
        self.add_css_class("lunaria-desktop-widget")

        self.backend = EdsBackend()
        today = date.today()
        self.view_year = today.year
        self.view_month = today.month
        self.selected_date = today
        self.events_by_day: dict[date, list[CalendarEvent]] = {}
        self.upcoming_events: list[CalendarEvent] = []
        self.reminders: list[ReminderItem] = []
        self.calendar_count = 0
        self.task_list_label = "Google Tasks"
        self.collapsed = False
        self.completed_expanded = False
        self.due_mode = 0  # 0: Today, 1: Tomorrow, 2: Selected day, 3: No date
        self._busy_refresh = False
        self._today = today
        self.theme = _load_theme()
        self.is_light = False

        self._build_ui()
        self._watch_motion_settings()
        self._watch_system_theme()
        self._reload_all_async(refresh_remote=True)

        GLib.timeout_add_seconds(AUTO_REFRESH_SECONDS, self._on_auto_refresh)
        GLib.timeout_add_seconds(CLOCK_TICK_SECONDS, self._on_clock_tick)

    def _build_ui(self):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("lunaria-card")
        card.set_size_request(PLATE_WIDTH, -1)

        # Top header bar
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        card.append(header)

        self.header_day_label = Gtk.Label()
        self.header_day_label.add_css_class("header-day")
        header.append(self.header_day_label)

        title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_col.set_hexpand(True)
        title_col.set_valign(Gtk.Align.CENTER)
        header.append(title_col)

        self.header_date_label = Gtk.Label(xalign=0)
        self.header_date_label.add_css_class("header-date")
        title_col.append(self.header_date_label)

        self.header_sub_label = Gtk.Label(xalign=0)
        self.header_sub_label.add_css_class("header-subtitle")
        self.header_sub_label.set_ellipsize(Pango.EllipsizeMode.END)
        title_col.append(self.header_sub_label)

        self.refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        self.refresh_btn.add_css_class("icon-btn")
        self.refresh_btn.set_valign(Gtk.Align.CENTER)
        self.refresh_btn.set_tooltip_text("Sync Google Calendar & Reminders")
        self.refresh_btn.connect("clicked", lambda _b: self._reload_all_async(refresh_remote=True))
        header.append(self.refresh_btn)

        self.collapse_btn = Gtk.Button.new_from_icon_name("pan-up-symbolic")
        self.collapse_btn.add_css_class("icon-btn")
        self.collapse_btn.set_valign(Gtk.Align.CENTER)
        self.collapse_btn.set_tooltip_text("Collapse / Expand widget")
        self.collapse_btn.connect("clicked", self._on_toggle_collapse)
        header.append(self.collapse_btn)

        # Collapsible body
        self.body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.append(self.body_box)

        # Tab ornament: floats in front of the plate's leading edge
        self.ornament = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.ornament.add_css_class("ornament")

        self.cal_tab_btn = self._make_tab_button("x-office-calendar-symbolic", "Calendar", "calendar")
        self.cal_tab_btn.add_css_class("active")
        self.ornament.append(self.cal_tab_btn)

        self.rem_tab_btn = self._make_tab_button("view-list-symbolic", "Reminders", "reminders")
        self.rem_badge = Gtk.Label()
        self.rem_badge.add_css_class("tab-badge")
        self.rem_badge.set_halign(Gtk.Align.END)
        self.rem_badge.set_valign(Gtk.Align.START)
        self.rem_badge.set_can_target(False)
        self.rem_badge.set_visible(False)
        rem_overlay = Gtk.Overlay()
        rem_overlay.set_child(self.rem_tab_btn)
        rem_overlay.add_overlay(self.rem_badge)
        self.ornament.append(rem_overlay)

        self.theme_btn = Gtk.Button.new_from_icon_name("weather-clear-night-symbolic")
        self.theme_btn.add_css_class("tab-btn")
        self.theme_btn.connect("clicked", self._on_toggle_theme_switch)
        self.ornament.append(self.theme_btn)

        # Theme switch: opened from the ornament
        self.theme_switch = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.theme_switch.set_homogeneous(True)
        self.theme_switch.add_css_class("theme-switch")
        self.theme_switch.set_visible(False)
        self.body_box.append(self.theme_switch)
        self.theme_choice_btns = {}
        for theme in THEMES:
            btn = Gtk.Button(label=theme.capitalize())
            btn.add_css_class("theme-btn")
            btn.connect("clicked", lambda _b, choice=theme: self._set_theme(choice))
            self.theme_switch.append(btn)
            self.theme_choice_btns[theme] = btn
        self.theme_choice_btns["system"].set_tooltip_text("Follow the GNOME light/dark setting")

        self.stage = SpatialStage(card, self.ornament)
        self.set_child(self.stage)

        # Stack
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(160)
        self.stack.set_vhomogeneous(False)
        self.body_box.append(self.stack)

        # --- TAB 1: CALENDAR ---
        cal_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.stack.add_named(cal_page, "calendar")

        month_nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        month_nav.set_margin_start(3)
        month_nav.set_margin_end(3)
        cal_page.append(month_nav)

        prev_btn = Gtk.Button.new_from_icon_name("go-previous-symbolic")
        prev_btn.add_css_class("nav-arrow-btn")
        prev_btn.set_tooltip_text("Previous month")
        prev_btn.connect("clicked", lambda _b: self._change_month(-1))
        month_nav.append(prev_btn)

        self.month_title_btn = Gtk.Button(label="December 2026")
        self.month_title_btn.set_hexpand(True)
        self.month_title_btn.add_css_class("month-title-btn")
        self.month_title_btn.set_tooltip_text("Jump to Today")
        self.month_title_btn.connect("clicked", lambda _b: self._jump_today())
        month_nav.append(self.month_title_btn)

        next_btn = Gtk.Button.new_from_icon_name("go-next-symbolic")
        next_btn.add_css_class("nav-arrow-btn")
        next_btn.set_tooltip_text("Next month")
        next_btn.connect("clicked", lambda _b: self._change_month(1))
        month_nav.append(next_btn)

        self.month_grid = Gtk.Grid()
        self.month_grid.set_column_homogeneous(True)
        self.month_grid.set_row_spacing(3)
        self.month_grid.set_column_spacing(3)
        cal_page.append(self.month_grid)

        for col, day_name in enumerate(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]):
            lbl = Gtk.Label(label=day_name)
            lbl.add_css_class("weekday-label")
            self.month_grid.attach(lbl, col, 0, 1, 1)

        divider = Gtk.Box()
        divider.add_css_class("section-divider")
        cal_page.append(divider)

        agenda_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        cal_page.append(agenda_header)

        self.agenda_title_label = Gtk.Label(xalign=0)
        self.agenda_title_label.set_hexpand(True)
        self.agenda_title_label.add_css_class("section-heading")
        agenda_header.append(self.agenda_title_label)

        self.agenda_count_label = Gtk.Label(xalign=1)
        self.agenda_count_label.add_css_class("section-meta")
        agenda_header.append(self.agenda_count_label)

        agenda_scroll = Gtk.ScrolledWindow()
        agenda_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        agenda_scroll.set_propagate_natural_height(True)
        agenda_scroll.set_max_content_height(165)
        cal_page.append(agenda_scroll)

        self.agenda_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.agenda_list.add_css_class("depth-list")
        agenda_scroll.set_child(self.agenda_list)

        # --- TAB 2: REMINDERS ---
        rem_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.stack.add_named(rem_page, "reminders")

        add_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        # Keep the glow clear of the stack's clip edge
        add_row.set_margin_start(3)
        add_row.set_margin_end(5)
        rem_page.append(add_row)

        self.reminder_entry = Gtk.Entry()
        self.reminder_entry.set_hexpand(True)
        self.reminder_entry.set_placeholder_text("Add a Google reminder...")
        self.reminder_entry.add_css_class("quick-entry")
        self.reminder_entry.connect("activate", self._on_add_reminder)
        add_row.append(self.reminder_entry)

        self.due_chip_btn = Gtk.Button(label="Today")
        self.due_chip_btn.add_css_class("due-chip-btn")
        self.due_chip_btn.set_tooltip_text("Click to cycle due date")
        self.due_chip_btn.connect("clicked", self._on_cycle_due_mode)
        add_row.append(self.due_chip_btn)

        add_btn = Gtk.Button.new_from_icon_name("list-add-symbolic")
        add_btn.add_css_class("add-btn")
        add_btn.set_tooltip_text("Add reminder to Google Tasks")
        add_btn.connect("clicked", self._on_add_reminder)
        add_row.append(add_btn)

        self.rem_status_label = Gtk.Label(xalign=0)
        self.rem_status_label.add_css_class("status-banner")
        self.rem_status_label.set_visible(False)
        self.rem_status_label.set_ellipsize(Pango.EllipsizeMode.END)
        rem_page.append(self.rem_status_label)

        rem_scroll = Gtk.ScrolledWindow()
        rem_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        rem_scroll.set_propagate_natural_height(True)
        rem_scroll.set_max_content_height(300)
        rem_page.append(rem_scroll)

        self.rem_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.rem_list.add_css_class("depth-list")
        rem_scroll.set_child(self.rem_list)

        self._update_header_date()
        self._render_calendar()
        self._render_reminders()

    def _make_tab_button(self, icon: str, name: str, page: str) -> Gtk.Button:
        btn = Gtk.Button.new_from_icon_name(icon)
        btn.add_css_class("tab-btn")
        btn.set_tooltip_text(name)
        btn.update_property([Gtk.AccessibleProperty.LABEL], [name])
        btn.connect("clicked", lambda _b: self._switch_tab(page))
        return btn

    def _watch_motion_settings(self):
        settings = Gtk.Settings.get_default()
        if settings is not None:
            for prop in ("gtk-enable-animations", "gtk-interface-reduced-motion"):
                if settings.find_property(prop) is not None:
                    settings.connect(f"notify::{prop}", lambda *_a: self._apply_motion_settings())
        self._apply_motion_settings()

    def _watch_system_theme(self):
        self._interface = _interface_settings()
        if self._interface is not None:
            self._interface.connect("changed::color-scheme", lambda *_a: self._apply_theme())
        self._apply_theme()

    def _on_toggle_theme_switch(self, _btn):
        self.theme_switch.set_visible(not self.theme_switch.get_visible())

    def _set_theme(self, theme: str):
        self.theme = theme
        _save_theme(theme)
        self._apply_theme()

    def _apply_theme(self):
        if self.theme == "system":
            # Without GNOME's setting, keep the widget's original dark look.
            self.is_light = (
                self._interface is not None
                and self._interface.get_string("color-scheme") != "prefer-dark"
            )
        else:
            self.is_light = self.theme == "light"

        if self.is_light:
            self.add_css_class("light")
        else:
            self.remove_css_class("light")

        for theme, btn in self.theme_choice_btns.items():
            chosen = theme == self.theme
            if chosen:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
            btn.update_property(
                [Gtk.AccessibleProperty.LABEL],
                [f"{theme.capitalize()} theme{', selected' if chosen else ''}"],
            )
        self.theme_btn.set_icon_name(
            "weather-clear-symbolic" if self.is_light else "weather-clear-night-symbolic"
        )
        name = f"Theme · {self.theme.capitalize()}"
        self.theme_btn.set_tooltip_text(name)
        self.theme_btn.update_property([Gtk.AccessibleProperty.LABEL], [name])
        self._render_calendar()  # event dots are coloured per theme

    def _apply_motion_settings(self):
        allowed = _motion_allowed(Gtk.Settings.get_default())
        self.stage.set_motion_enabled(allowed)
        if allowed:
            self.add_css_class("motion")
        else:
            self.remove_css_class("motion")

    def _switch_tab(self, name: str):
        self.stack.set_visible_child_name(name)
        if name == "calendar":
            self.cal_tab_btn.add_css_class("active")
            self.rem_tab_btn.remove_css_class("active")
        else:
            self.rem_tab_btn.add_css_class("active")
            self.cal_tab_btn.remove_css_class("active")

    def _on_toggle_collapse(self, _btn):
        self.collapsed = not self.collapsed
        self.body_box.set_visible(not self.collapsed)
        self.ornament.set_visible(not self.collapsed)
        self.collapse_btn.set_icon_name("pan-down-symbolic" if self.collapsed else "pan-up-symbolic")

    def _update_header_date(self):
        today = date.today()
        self.header_day_label.set_text(str(today.day))
        self.header_date_label.set_text(today.strftime("%A, %B"))

    def _on_clock_tick(self) -> bool:
        today = date.today()
        if today != self._today:
            self._on_day_changed(today)
        return GLib.SOURCE_CONTINUE

    def _on_day_changed(self, today: date):
        previous, self._today = self._today, today
        self._update_header_date()
        # Follow the new day only if the user was still looking at the old one.
        if self.selected_date == previous:
            self.selected_date = today
            if (self.view_year, self.view_month) == (previous.year, previous.month):
                self.view_year, self.view_month = today.year, today.month
        self._render_calendar()
        self._render_reminders()
        self._update_due_chip_label()
        self._reload_month_async()

    def _on_auto_refresh(self) -> bool:
        self._reload_all_async(refresh_remote=True)
        return GLib.SOURCE_CONTINUE

    def _reload_all_async(self, refresh_remote: bool = False):
        if self._busy_refresh:
            return
        self._busy_refresh = True
        self.header_sub_label.set_text("Google Calendar · Syncing…")
        target_year, target_month = self.view_year, self.view_month

        def worker():
            err_msg = None
            try:
                if refresh_remote:
                    self.backend.refresh_remote()
                events_by_day, upcoming, cal_count = self.backend.fetch_month_and_upcoming(target_year, target_month)
                reminders, task_label = self.backend.fetch_reminders()
            except Exception as exc:
                err_msg = str(exc)
                events_by_day, upcoming, cal_count = {}, [], 0
                reminders, task_label = [], "Sync error"

            def apply_ui():
                self._busy_refresh = False
                if err_msg:
                    self.header_sub_label.set_text("Offline · Cached view")
                    self._show_reminder_status(f"Sync failed: {err_msg}", error=True)
                    return False
                # The user may have changed month during the sync; that month has
                # its own reload, so don't replace it with stale events.
                if (self.view_year, self.view_month) == (target_year, target_month):
                    self.events_by_day = events_by_day
                self.upcoming_events = upcoming
                self.reminders = reminders
                self.calendar_count = cal_count
                self.task_list_label = task_label
                sync_time = datetime.now().strftime("%-I:%M %p")
                self.header_sub_label.set_text(f"Google · {cal_count} calendars · {sync_time}")
                self._render_calendar()
                self._render_reminders()
                return False

            GLib.idle_add(apply_ui)

        threading.Thread(target=worker, daemon=True).start()

    def _reload_month_async(self):
        target_year, target_month = self.view_year, self.view_month

        def worker():
            try:
                events_by_day, upcoming, cal_count = self.backend.fetch_month_and_upcoming(target_year, target_month)
            except Exception:
                return

            def apply_ui():
                if self.view_year == target_year and self.view_month == target_month:
                    self.events_by_day = events_by_day
                    self.upcoming_events = upcoming
                    self.calendar_count = cal_count
                    self._render_calendar()
                return False

            GLib.idle_add(apply_ui)

        threading.Thread(target=worker, daemon=True).start()

    def _change_month(self, delta: int):
        month = self.view_month + delta
        year = self.view_year
        if month < 1:
            month = 12
            year -= 1
        elif month > 12:
            month = 1
            year += 1
        self.view_year, self.view_month = year, month
        self._render_calendar()
        self._reload_month_async()

    def _jump_today(self):
        today = date.today()
        month_changed = (self.view_year != today.year or self.view_month != today.month)
        self.view_year = today.year
        self.view_month = today.month
        self.selected_date = today
        self._render_calendar()
        self._update_due_chip_label()
        if month_changed:
            self._reload_month_async()

    def _clear_box(self, box: Gtk.Box):
        child = box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            box.remove(child)
            child = nxt

    def _render_calendar(self):
        first_of_month = date(self.view_year, self.view_month, 1)
        self.month_title_btn.set_label(first_of_month.strftime("%B %Y"))

        # Remove old day cells (keep weekday header row 0)
        child = self.month_grid.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            _, row, _, _ = self.month_grid.query_child(child)
            if row >= 1:
                self.month_grid.remove(child)
            child = nxt

        cal = calendar.Calendar(firstweekday=6)
        weeks = cal.monthdatescalendar(self.view_year, self.view_month)
        today = date.today()

        for row_idx, week in enumerate(weeks, start=1):
            for col_idx, day in enumerate(week):
                btn = Gtk.Button()
                btn.add_css_class("day-btn")
                if day.month != self.view_month:
                    btn.add_css_class("day-outside")
                if day == today:
                    btn.add_css_class("day-today")
                if day == self.selected_date:
                    btn.add_css_class("day-selected")

                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                inner.set_halign(Gtk.Align.CENTER)
                inner.set_valign(Gtk.Align.CENTER)
                btn.set_child(inner)

                num_lbl = Gtk.Label(label=str(day.day))
                num_lbl.add_css_class("day-num")
                inner.append(num_lbl)

                dots = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
                dots.set_halign(Gtk.Align.CENTER)
                dots.add_css_class("dot-strip")
                day_events = self.events_by_day.get(day, [])
                seen_colors = []
                for ev in day_events:
                    if ev.color not in seen_colors:
                        seen_colors.append(ev.color)
                    if len(seen_colors) >= 3:
                        break
                for col in seen_colors:
                    # Event colours can vanish against the blue "today" tile.
                    dot = "#ffffff" if day == today else col
                    dots.append(_make_color_badge(dot, 4, 4, rounded=True, darken=self.is_light and day != today))
                inner.append(dots)

                count = len(day_events)
                btn.update_property(
                    [Gtk.AccessibleProperty.LABEL],
                    [f"{day.strftime('%A, %B %-d')}, {count} event{'s' if count != 1 else ''}"],
                )
                btn.connect("clicked", lambda _b, d=day: self._select_date(d))
                self.month_grid.attach(btn, col_idx, row_idx, 1, 1)

        self._render_agenda()

    def _select_date(self, day: date):
        month_changed = (day.year != self.view_year or day.month != self.view_month)
        self.selected_date = day
        if month_changed:
            self.view_year, self.view_month = day.year, day.month
        self._render_calendar()
        self._update_due_chip_label()
        if month_changed:
            self._reload_month_async()

    def _render_agenda(self):
        self._clear_box(self.agenda_list)
        today = date.today()
        d = self.selected_date
        if d == today:
            self.agenda_title_label.set_text(f"Today · {d.strftime('%b %-d')}")
        elif d == today + timedelta(days=1):
            self.agenda_title_label.set_text(f"Tomorrow · {d.strftime('%b %-d')}")
        else:
            self.agenda_title_label.set_text(d.strftime("%a, %b %-d"))

        events = self.events_by_day.get(d, [])
        self.agenda_count_label.set_text(f"{len(events)} event{'s' if len(events) != 1 else ''}")

        if events:
            for ev in events:
                self.agenda_list.append(self._make_event_row(ev))
            return

        empty = Gtk.Label(label="No events scheduled for this day", xalign=0)
        empty.add_css_class("muted-note")
        self.agenda_list.append(empty)

        if self.upcoming_events:
            up_lbl = Gtk.Label(label="Upcoming", xalign=0)
            up_lbl.add_css_class("section-heading")
            up_lbl.set_margin_top(4)
            self.agenda_list.append(up_lbl)
            for ev in self.upcoming_events[:3]:
                self.agenda_list.append(self._make_event_row(ev, show_date=True))

    def _make_event_row(self, ev: CalendarEvent, show_date: bool = False) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.add_css_class("agenda-card")

        bar = _make_color_badge(ev.color, 3, 28, rounded=False, darken=self.is_light)
        bar.set_valign(Gtk.Align.FILL)
        row.append(bar)

        text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_col.set_hexpand(True)
        row.append(text_col)

        title = Gtk.Label(label=ev.summary, xalign=0)
        title.add_css_class("event-title")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        text_col.append(title)

        time_txt = _format_event_time(ev)
        if show_date:
            time_txt = f"{ev.start_date.strftime('%a, %b %-d')} · {time_txt}"
        meta = Gtk.Label(label=f"{time_txt} · {ev.source_name}", xalign=0)
        meta.add_css_class("event-meta")
        meta.set_ellipsize(Pango.EllipsizeMode.END)
        text_col.append(meta)
        return row

    def _update_due_chip_label(self):
        labels = [
            "Today",
            "Tomorrow",
            self.selected_date.strftime("%b %-d"),
            "No date",
        ]
        self.due_chip_btn.set_label(labels[self.due_mode])

    def _on_cycle_due_mode(self, _btn):
        self.due_mode = (self.due_mode + 1) % 4
        self._update_due_chip_label()

    def _resolve_due_date(self) -> date | None:
        today = date.today()
        if self.due_mode == 0:
            return today
        if self.due_mode == 1:
            return today + timedelta(days=1)
        if self.due_mode == 2:
            return self.selected_date
        return None

    def _show_reminder_status(self, message: str, error: bool = False):
        self.rem_status_label.set_text(message)
        if error:
            self.rem_status_label.add_css_class("error")
        else:
            self.rem_status_label.remove_css_class("error")
        self.rem_status_label.set_visible(True)

    def _render_reminders(self):
        self._clear_box(self.rem_list)
        active = [r for r in self.reminders if not r.completed]
        completed = [r for r in self.reminders if r.completed]

        self.rem_badge.set_visible(bool(active))
        self.rem_badge.set_text(str(len(active)) if len(active) < 100 else "99+")
        tab_name = f"Reminders · {len(active)}" if active else "Reminders"
        self.rem_tab_btn.set_tooltip_text(tab_name)
        self.rem_tab_btn.update_property([Gtk.AccessibleProperty.LABEL], [tab_name])

        list_meta = Gtk.Label(label=f"Synced list: {self.task_list_label}", xalign=0)
        list_meta.add_css_class("section-meta")
        self.rem_list.append(list_meta)

        if not active:
            empty = Gtk.Label(
                label="All caught up! Add a reminder above — syncs to Google Tasks.",
                xalign=0,
                wrap=True,
            )
            empty.add_css_class("muted-note")
            self.rem_list.append(empty)
        else:
            for item in active:
                self.rem_list.append(self._make_reminder_row(item))

        if completed:
            arrow = "▾" if self.completed_expanded else "▸"
            toggle = Gtk.Button(label=f"{arrow} Completed ({len(completed)})")
            toggle.set_halign(Gtk.Align.START)
            toggle.add_css_class("completed-toggle-btn")
            toggle.connect("clicked", self._on_toggle_completed_section)
            self.rem_list.append(toggle)

            if self.completed_expanded:
                for item in completed:
                    self.rem_list.append(self._make_reminder_row(item))

    def _on_toggle_completed_section(self, _btn):
        self.completed_expanded = not self.completed_expanded
        self._render_reminders()

    def _make_reminder_row(self, item: ReminderItem) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.add_css_class("reminder-row")

        chk = Gtk.CheckButton()
        chk.set_active(item.completed)
        chk.set_valign(Gtk.Align.CENTER)
        chk.connect("toggled", lambda btn, it=item: self._on_toggle_reminder(it, btn.get_active()))
        row.append(chk)

        lbl = Gtk.Label(label=item.summary, xalign=0)
        lbl.set_hexpand(True)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.add_css_class("reminder-title")
        if item.completed:
            lbl.add_css_class("completed")
        row.append(lbl)

        if item.due_date is not None:
            today = date.today()
            if item.due_date == today:
                badge_txt, badge_cls = "Today", "today"
            elif item.due_date == today + timedelta(days=1):
                badge_txt, badge_cls = "Tomorrow", ""
            elif item.due_date < today and not item.completed:
                badge_txt, badge_cls = item.due_date.strftime("%b %-d"), "overdue"
            else:
                badge_txt, badge_cls = item.due_date.strftime("%b %-d"), ""

            badge = Gtk.Label(label=badge_txt)
            badge.add_css_class("due-badge")
            if badge_cls:
                badge.add_css_class(badge_cls)
            row.append(badge)

        del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
        del_btn.add_css_class("delete-btn")
        del_btn.set_tooltip_text("Delete reminder")
        del_btn.connect("clicked", lambda _b, it=item: self._on_delete_reminder(it))
        row.append(del_btn)
        return row

    def _on_add_reminder(self, _widget):
        text = self.reminder_entry.get_text().strip()
        if not text:
            return
        due = self._resolve_due_date()
        self.reminder_entry.set_sensitive(False)
        self._show_reminder_status("Saving to Google Tasks…")

        def worker():
            err = None
            try:
                self.backend.add_reminder(text, due)
                reminders, label = self.backend.fetch_reminders()
            except Exception as exc:
                err = str(exc)
                reminders, label = None, None

            def done():
                self.reminder_entry.set_sensitive(True)
                if err:
                    self._show_reminder_status(f"Could not save: {err}", error=True)
                    return False
                self.reminder_entry.set_text("")
                self.reminders = reminders
                self.task_list_label = label
                self._show_reminder_status("Added and synced to Google Tasks.")
                self._render_reminders()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_toggle_reminder(self, item: ReminderItem, new_state: bool):
        item.completed = new_state
        self._render_reminders()

        def worker():
            err = None
            try:
                self.backend.toggle_reminder(item.source_uid, item.uid, new_state)
                reminders, label = self.backend.fetch_reminders()
            except Exception as exc:
                err = str(exc)
                reminders, label = None, None

            def done():
                if err:
                    self._show_reminder_status(f"Update failed: {err}", error=True)
                    self._reload_all_async(refresh_remote=False)
                    return False
                self.reminders = reminders
                self.task_list_label = label
                self._show_reminder_status("Updated in Google Tasks.")
                self._render_reminders()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_delete_reminder(self, item: ReminderItem):
        self.reminders = [r for r in self.reminders if r.uid != item.uid]
        self._render_reminders()

        def worker():
            err = None
            try:
                self.backend.delete_reminder(item.source_uid, item.uid)
                reminders, label = self.backend.fetch_reminders()
            except Exception as exc:
                err = str(exc)
                reminders, label = None, None

            def done():
                if err:
                    self._show_reminder_status(f"Delete failed: {err}", error=True)
                    self._reload_all_async(refresh_remote=False)
                    return False
                self.reminders = reminders
                self.task_list_label = label
                self._show_reminder_status("Deleted from Google Tasks.")
                self._render_reminders()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()


def _blur_supported(display: Gdk.Display | None) -> bool:
    """Whether GTK and the compositor can both blur behind a window."""
    if display is None or (Gtk.get_major_version(), Gtk.get_minor_version()) < (4, 24):
        return False
    if display.__gtype__.name != "GdkWaylandDisplay":
        return False
    # This GDK function isn't exposed to Python, so call it directly. Any
    # surprise here just means keeping the solid glass.
    try:
        query = ctypes.CDLL("libgtk-4.so.1").gdk_wayland_display_query_registry
        query.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        query.restype = ctypes.c_int
        get_pointer = ctypes.pythonapi.PyCapsule_GetPointer
        get_pointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
        get_pointer.restype = ctypes.c_void_p
        return bool(query(get_pointer(display.__gpointer__, None), b"ext_background_effect_manager_v1"))
    except (AttributeError, OSError, ValueError):
        return False


def _install_css() -> list[str]:
    errors: list[str] = []

    def on_error(_prov, section, err):
        errors.append(f"line {section.get_start_line() + 1}: {err.message}")

    display = Gdk.Display.get_default()
    sheets = [LUNARIA_CSS]
    if _blur_supported(display):
        sheets.append(FROSTED_CSS)
    for offset, css in enumerate(sheets):
        provider = Gtk.CssProvider()
        provider.connect("parsing-error", on_error)
        provider.load_from_data(css.encode("utf-8"))
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER + 10 + offset,
            )
    return errors


def _run_self_test() -> int:
    Gtk.init()
    css_errors = _install_css()
    print(f"CSS errors: {len(css_errors)}")
    print(f"Frosted glass: {'on' if _blur_supported(Gdk.Display.get_default()) else 'off (no compositor blur)'}")
    for e in css_errors:
        print("  CSS ERROR:", e)

    backend = EdsBackend()
    today = date.today()
    events_by_day, upcoming, cal_count = backend.fetch_month_and_upcoming(today.year, today.month)
    total_events = sum(len(v) for v in events_by_day.values())
    reminders, task_label = backend.fetch_reminders()
    print(f"Calendars: {cal_count}, Events in range: {total_events}, Upcoming: {len(upcoming)}")
    print(f"Task list: {task_label}, Reminders: {len(reminders)}")
    return 1 if css_errors else 0


class LunariaCalendarApp(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="local.kevin.LunariaCalendarWidget",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )

    def do_startup(self):
        Gtk.Application.do_startup(self)
        _install_css()

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            win = LunariaCalendarWindow(self)
        win.present()


def main() -> int:
    if "--self-test" in sys.argv:
        return _run_self_test()
    app = LunariaCalendarApp()
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
