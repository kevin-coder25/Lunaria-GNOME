"""Tests for the calendar widget. Uses a fake backend: no real account is touched."""

import importlib.util
from datetime import date, datetime, timedelta
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

WIDGET = Path(__file__).parents[1] / "extensions/lunaria-calendar-widget@kevin.local/widget.py"
spec = importlib.util.spec_from_file_location("lunaria_widget", WIDGET)
w = importlib.util.module_from_spec(spec)
sys.modules["lunaria_widget"] = w
spec.loader.exec_module(w)
from gi.repository import GLib, Graphene, Gtk, ICalGLib  # noqa: E402

TODAY = date.today()


def event(day=TODAY, name="Standup"):
    start = datetime(day.year, day.month, day.day, 9)
    return w.CalendarEvent(name, day, start, start + timedelta(hours=1), False, "Work", "#7cc4ff")


class FakeBackend:
    def __init__(self):
        self.items = [
            w.ReminderItem("a", "l", "My Tasks", "gtasks", "Pay rent", False, TODAY - timedelta(days=2)),
            w.ReminderItem("b", "l", "My Tasks", "gtasks", "Call dentist", False, TODAY),
            w.ReminderItem("c", "l", "My Tasks", "gtasks", "Buy milk", True, None),
        ]
        self.gate = threading.Event()
        self.gate.set()
        self.fail = False
        self.requested = []

    def refresh_remote(self):
        self.gate.wait(5)
        if self.fail:
            raise RuntimeError("offline")

    def fetch_month_and_upcoming(self, year, month):
        self.requested.append((year, month))
        ev = event(date(year, month, 15), f"{year}-{month}")
        return {TODAY: [event()], ev.start_date: [ev]}, [event()], 2

    def fetch_reminders(self):
        return [w.ReminderItem(**vars(i)) for i in self.items], "My Tasks (Google Tasks)"

    def add_reminder(self, summary, due):
        if self.fail:
            raise RuntimeError("offline")
        self.items.insert(0, w.ReminderItem("n", "l", "My Tasks", "gtasks", summary, False, due))

    def toggle_reminder(self, _source, uid, done):
        next(i for i in self.items if i.uid == uid).completed = done

    def delete_reminder(self, _source, uid):
        self.items = [i for i in self.items if i.uid != uid]


def spin(until=None, timeout=3.0):
    ctx, end = GLib.MainContext.default(), time.monotonic() + timeout
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        if until is not None and until():
            return True
        time.sleep(0.005)
    return until is None


def walk(widget):
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from walk(child)
        child = child.get_next_sibling()


class PureLogic(unittest.TestCase):
    def test_grid_bounds_are_whole_sunday_first_weeks(self):
        for month in range(1, 13):
            start, end = w._month_grid_bounds(2026, month)
            self.assertEqual((start.weekday(), end.weekday()), (6, 5))
            self.assertLessEqual(start, date(2026, month, 1))

    def test_colors(self):
        self.assertEqual(w._parse_hex_rgba("#ff0000"), (1, 0, 0, 1))
        self.assertEqual(w._parse_hex_rgba("#0f0"), (0, 1, 0, 1))
        for bad in (None, "", "#zzzzzz", "red"):
            self.assertEqual(w._parse_hex_rgba(bad), (0.486, 0.769, 1.0, 1.0))

    def fetch(self, start, end):
        class Client:
            def generate_instances_sync(self, _s, _e, _c, callback):
                comp = ICalGLib.Component.new_vevent()
                comp.set_summary("Trip")
                callback(comp, ICalGLib.Time.new_from_string(start), ICalGLib.Time.new_from_string(end))

        backend = w.EdsBackend()
        backend._connect_calendars = lambda: [("u", Client(), "Work", "#fff")]
        return backend.fetch_month_and_upcoming(2026, 3)[0]

    def test_multi_day_timed_event_shows_on_every_day(self):
        days = self.fetch("20260310T220000", "20260312T150000")
        self.assertEqual(sorted(days), [date(2026, 3, d) for d in (10, 11, 12)])
        text = [w._format_event_time(days[d][0]) for d in sorted(days)]
        self.assertTrue(text[0].startswith("10:00 PM"))
        self.assertEqual(text[1:], ["All day", "Until 3:00 PM"])

    def test_event_ending_at_midnight_stays_on_its_day(self):
        self.assertEqual(sorted(self.fetch("20260310T220000", "20260311T000000")), [date(2026, 3, 10)])

    def test_zero_length_and_single_day_events(self):
        for end in ("20260310T220000", "20260310T230000"):
            self.assertEqual(sorted(self.fetch("20260310T220000", end)), [date(2026, 3, 10)])

    def test_all_day_event_end_is_exclusive(self):
        self.assertEqual(sorted(self.fetch("20260310", "20260312")), [date(2026, 3, 10), date(2026, 3, 11)])


class WindowCase(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        if WindowCase.app is None:
            Gtk.init()
            WindowCase.css_errors = w._install_css()
            WindowCase.app = w.LunariaCalendarApp()
            WindowCase.app.register(None)

    def setUp(self):
        with mock.patch.object(w, "EdsBackend", FakeBackend):
            self.win = w.LunariaCalendarWindow(self.app)
        self.win.present()
        self.assertTrue(spin(lambda: not self.win._busy_refresh and self.win.stage.plate_rect))
        spin(timeout=0.3)  # let the freshly loaded data be laid out
        self.stage = self.win.stage

    def tearDown(self):
        self.win.destroy()
        spin(timeout=0.05)

    def day_buttons(self):
        return [b for b in walk(self.win.month_grid) if isinstance(b, Gtk.Button)]


class Behaviour(WindowCase):
    def test_css_is_valid(self):
        self.assertEqual(self.css_errors, [])

    def test_month_navigation_wraps_the_year(self):
        self.win.view_year, self.win.view_month = 2026, 12
        self.win._change_month(1)
        self.assertEqual((self.win.view_year, self.win.view_month), (2027, 1))
        self.win._change_month(-1)
        self.assertEqual((self.win.view_year, self.win.view_month), (2026, 12))

    def test_sync_does_not_overwrite_a_newly_chosen_month(self):
        self.win.backend.gate.clear()
        self.win._reload_all_async(refresh_remote=True)
        self.win._change_month(1)
        want = (self.win.view_year, self.win.view_month)
        key = date(*want, 15)
        self.assertTrue(spin(lambda: key in self.win.events_by_day))
        self.win.backend.gate.set()
        self.assertTrue(spin(lambda: not self.win._busy_refresh))
        self.assertIn(key, self.win.events_by_day)

    def test_failed_sync_keeps_existing_data(self):
        self.win.backend.fail = True
        before = self.win.events_by_day
        self.win._reload_all_async(refresh_remote=True)
        self.assertTrue(spin(lambda: not self.win._busy_refresh))
        self.assertIs(self.win.events_by_day, before)
        self.assertIn("Offline", self.win.header_sub_label.get_text())

    def test_midnight_rollover_moves_today(self):
        tomorrow = TODAY + timedelta(days=1)
        fake = mock.Mock(wraps=date, side_effect=date)
        fake.today.return_value = tomorrow
        with mock.patch.object(w, "date", fake):
            self.win._on_clock_tick()
            marked = [b for b in self.day_buttons() if b.has_css_class("day-today")]
        self.assertEqual(self.win.selected_date, tomorrow)
        self.assertEqual(self.win.header_day_label.get_text(), str(tomorrow.day))
        self.assertEqual(len(marked), 1)
        self.assertTrue(marked[0].has_css_class("day-selected"))

    def test_midnight_rollover_keeps_users_selection(self):
        chosen = TODAY - timedelta(days=40)
        self.win._select_date(chosen)
        self.win._on_day_changed(TODAY + timedelta(days=1))
        self.assertEqual(self.win.selected_date, chosen)
        self.assertEqual((self.win.view_year, self.win.view_month), (chosen.year, chosen.month))

    def test_tabs_and_badge(self):
        self.assertEqual(self.win.rem_badge.get_text(), "2")
        self.win.rem_tab_btn.emit("clicked")
        self.assertEqual(self.win.stack.get_visible_child_name(), "reminders")
        self.assertTrue(self.win.rem_tab_btn.has_css_class("active"))
        self.assertFalse(self.win.cal_tab_btn.has_css_class("active"))

    def test_add_toggle_delete_reminder(self):
        self.win.reminder_entry.set_text("  Water plants ")
        self.win.reminder_entry.emit("activate")
        self.assertTrue(spin(lambda: self.win.rem_badge.get_text() == "3"))
        added = self.win.reminders[0]
        self.assertEqual((added.summary, added.due_date), ("Water plants", TODAY))
        check = next(c for c in walk(self.win.rem_list) if isinstance(c, Gtk.CheckButton))
        check.set_active(True)
        self.assertTrue(spin(lambda: self.win.backend.items[0].completed))
        self.win._on_delete_reminder(added)
        self.assertTrue(spin(lambda: all(i.uid != "n" for i in self.win.backend.items)))

    def test_failed_add_keeps_the_text(self):
        self.win.backend.fail = True
        self.win.reminder_entry.set_text("Keep me")
        self.win.reminder_entry.emit("activate")
        self.assertTrue(spin(self.win.reminder_entry.get_sensitive))
        self.assertEqual(self.win.reminder_entry.get_text(), "Keep me")
        self.assertTrue(self.win.rem_status_label.has_css_class("error"))

    def test_due_modes(self):
        got = []
        for _ in range(4):
            got.append(self.win._resolve_due_date())
            self.win.due_chip_btn.emit("clicked")
        self.assertEqual(got, [TODAY, TODAY + timedelta(days=1), self.win.selected_date, None])


class Spatial(WindowCase):
    def tilt(self, x, y):
        self.stage.set_motion_enabled(True)
        self.stage._on_pointer(None, x, y)
        self.assertTrue(spin(lambda: self.stage._tick_id == 0))

    def test_window_size_matches_scene(self):
        self.assertEqual(self.win.get_width(), w.WIDGET_WIDTH)
        left, top, width, height = self.stage.plate_rect
        self.assertEqual(width, w.PLATE_WIDTH, "content must not be wider than the plate")
        self.assertLessEqual(self.stage.plate.measure(Gtk.Orientation.HORIZONTAL, -1)[0], w.PLATE_WIDTH)
        self.assertEqual(self.win.get_height(), top + height + w.STAGE_BOTTOM)

    def test_plate_grows_for_large_fonts(self):
        settings = Gtk.Settings.get_default()
        dpi = settings.get_property("gtk-xft-dpi")
        settings.set_property("gtk-xft-dpi", 96 * 1024 * 2)
        try:
            spin(timeout=0.3)
            need = self.stage.plate.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
            self.assertGreaterEqual(self.stage.plate_rect[2], need)
        finally:
            settings.set_property("gtk-xft-dpi", dpi)
            spin(timeout=0.1)

    def test_flat_at_rest_and_after_leave(self):
        self.assertTrue(self.stage.is_flat())
        self.tilt(380, 60)
        self.assertFalse(self.stage.is_flat())
        self.stage._aim(0.0, 0.0, 0.0)
        self.assertTrue(spin(lambda: self.stage._tick_id == 0))
        self.assertTrue(self.stage.is_flat())

    def test_clicks_land_on_the_right_day_while_tilted(self):
        for corner in ((60, 20), (400, 20), (60, 420), (400, 420)):
            self.tilt(*corner)
            for btn in self.day_buttons():
                centre = Graphene.Point().init(btn.get_width() / 2, btn.get_height() / 2)
                ok, p = btn.compute_point(self.win, centre)
                self.assertTrue(ok)
                hit = self.win.pick(p.x, p.y, Gtk.PickFlags.DEFAULT)
                self.assertTrue(hit is btn or hit.is_ancestor(btn))

    def test_scene_stays_inside_the_window_at_full_tilt(self):
        for corner in ((0, 0), (900, 0), (0, 900), (900, 900)):
            self.tilt(*corner)
            for layer in (self.stage.plate, self.stage.ornament):
                ok, b = layer.compute_bounds(self.win)
                self.assertTrue(ok)
                self.assertGreaterEqual(min(b.get_x(), b.get_y()), 0)
                self.assertLessEqual(b.get_x() + b.get_width(), self.win.get_width())
                self.assertLessEqual(b.get_y() + b.get_height(), self.win.get_height())

    def test_reduced_motion_disables_tilt(self):
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-enable-animations", False)
        try:
            self.assertFalse(self.win.has_css_class("motion"))
            self.stage._on_pointer(None, 380, 60)
            self.assertEqual(self.stage._tick_id, 0)
            self.assertTrue(self.stage.is_flat())
        finally:
            settings.set_property("gtk-enable-animations", True)
        self.assertTrue(self.win.has_css_class("motion"))

    def test_collapse_hides_ornament_and_shrinks(self):
        full = self.win.get_height()
        self.win.collapse_btn.emit("clicked")
        self.assertTrue(spin(lambda: self.win.get_height() < full))
        self.assertEqual(len(self.stage.input_rects()), 1)
        self.win.collapse_btn.emit("clicked")
        spin(lambda: self.win.get_height() == full)
        self.assertEqual(self.win.get_height(), full)
        self.assertEqual(len(self.stage.input_rects()), 2)

    def test_tab_ornament_does_not_move_between_tabs(self):
        before = self.stage.ornament_rect
        self.win._switch_tab("reminders")
        spin(timeout=0.4)
        self.assertEqual(self.stage.ornament_rect, before)


if __name__ == "__main__":
    unittest.main()
