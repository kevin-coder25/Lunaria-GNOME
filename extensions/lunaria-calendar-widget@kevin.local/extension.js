'use strict';

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

// The widget window carries its own transparent margins for shadows.
const EDGE_MARGIN_RIGHT = 0;
const EDGE_MARGIN_TOP = 2;
const DEFAULT_WIDGET_WIDTH = 426;
const MAX_RESTART_DELAY_MS = 60_000;
const HEARTBEAT = '@heartbeat';
const HEARTBEAT_CHECK_SECONDS = 15;
const HEARTBEAT_LIMIT_US = 45_000_000;
const CRASH_RESET_US = 10_000_000;
const RESTART_DELAY_MS = 1500;

export default class LunariaCalendarWidgetExtension extends Extension {
    enable() {
        this._enabled = true;
        this._crashCount = 0;
        this._raising = false;
        this._widgetWindow = null;
        this._windowSignals = [];
        this._timers = new Set();
        this._sizeTimerId = 0;
        this._relaunchTimerId = 0;
        this._waylandClient = null;
        this._subprocess = null;
        this._cancellable = null;
        this._stdoutStream = null;
        this._launchTimeUs = 0;
        this._lastHeartbeatUs = 0;

        global.display.connectObject(
            'window-created', (_display, window) => this._onWindowCreated(window),
            'restacked', () => this._keepAboveDesktopIcons(),
            'notify::focus-window', () => this._keepAboveDesktopIcons(),
            'workareas-changed', () => this._positionWindow(),
            this
        );

        Main.layoutManager.connectObject(
            'monitors-changed', () => {
                this._positionWindow();
                this._keepAboveDesktopIcons();
            },
            this
        );

        this._watchdogId = GLib.timeout_add_seconds(
            GLib.PRIORITY_DEFAULT, HEARTBEAT_CHECK_SECONDS, () => {
                this._restartIfFrozen();
                return GLib.SOURCE_CONTINUE;
            });

        this._launchWidget();
    }

    _restartIfFrozen() {
        // Zero until this widget process has sent its first heartbeat.
        if (!this._subprocess || !this._lastHeartbeatUs)
            return;
        if (GLib.get_monotonic_time() - this._lastHeartbeatUs < HEARTBEAT_LIMIT_US)
            return;
        console.warn('LunariaCalendarWidget: widget stopped responding, restarting it');
        this._lastHeartbeatUs = 0;
        this._subprocess.force_exit();
    }

    disable() {
        this._enabled = false;

        if (this._watchdogId) {
            GLib.source_remove(this._watchdogId);
            this._watchdogId = 0;
        }

        if (this._sizeTimerId) {
            GLib.source_remove(this._sizeTimerId);
            this._sizeTimerId = 0;
        }
        if (this._relaunchTimerId) {
            GLib.source_remove(this._relaunchTimerId);
            this._relaunchTimerId = 0;
        }
        for (const id of this._timers)
            GLib.source_remove(id);
        this._timers.clear();

        global.display.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);

        this._disconnectWindowSignals();
        this._widgetWindow = null;

        if (this._cancellable) {
            this._cancellable.cancel();
            this._cancellable = null;
        }
        this._stdoutStream = null;

        if (this._subprocess) {
            try {
                this._subprocess.send_signal(15);
            } catch (_e) {
                // Process may already have exited
            }
            this._subprocess = null;
        }
        this._waylandClient = null;
    }

    _scheduleTimeout(delayMs, callback) {
        let id = 0;
        id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, delayMs, () => {
            this._timers.delete(id);
            if (this._enabled)
                callback();
            return GLib.SOURCE_REMOVE;
        });
        this._timers.add(id);
        return id;
    }

    _launchWidget() {
        if (!this._enabled)
            return;

        const scriptPath = GLib.build_filenamev([this.path, 'widget.py']);
        const argv = ['/usr/bin/python3', scriptPath];

        const launcher = new Gio.SubprocessLauncher({
            flags: Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE,
        });
        launcher.set_cwd(GLib.get_home_dir());

        this._cancellable = new Gio.Cancellable();

        try {
            this._waylandClient = Meta.WaylandClient.new_subprocess(global.context, launcher, argv);
            this._subprocess = this._waylandClient.get_subprocess();
        } catch (e) {
            console.error(e, 'LunariaCalendarWidget: failed to launch widget subprocess');
            this._waylandClient = null;
            this._subprocess = null;
            launcher.close();
            return;
        }
        launcher.close();

        if (!this._subprocess)
            return;

        this._launchTimeUs = GLib.get_monotonic_time();
        this._lastHeartbeatUs = 0;
        this._stdoutStream = Gio.DataInputStream.new(this._subprocess.get_stdout_pipe());
        this._readOutput();

        const proc = this._subprocess;
        proc.wait_async(null, (obj, res) => {
            try {
                obj.wait_finish(res);
            } catch (_e) {
                // Ignore wait cancellation
            }

            if (this._subprocess !== proc)
                return;

            const elapsed = GLib.get_monotonic_time() - this._launchTimeUs;
            if (elapsed > CRASH_RESET_US)
                this._crashCount = 0;
            else
                this._crashCount++;

            if (this._cancellable) {
                this._cancellable.cancel();
                this._cancellable = null;
            }
            this._stdoutStream = null;
            this._subprocess = null;
            this._waylandClient = null;

            if (!this._enabled)
                return;

            // Never give up, but wait longer each time it fails right away.
            const delay = Math.min(MAX_RESTART_DELAY_MS, RESTART_DELAY_MS * 2 ** Math.min(this._crashCount, 10));
            if (this._relaunchTimerId)
                GLib.source_remove(this._relaunchTimerId);
            this._relaunchTimerId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, delay, () => {
                this._relaunchTimerId = 0;
                this._launchWidget();
                return GLib.SOURCE_REMOVE;
            });
        });
    }

    _readOutput() {
        const stream = this._stdoutStream;
        const cancellable = this._cancellable;
        if (!stream || !cancellable || cancellable.is_cancelled())
            return;

        stream.read_line_async(GLib.PRIORITY_DEFAULT, cancellable, (obj, res) => {
            try {
                // Decode here: a bad byte must not stop the reading, because the
                // widget freezes once its output pipe is full.
                const [bytes] = obj.read_line_finish(res);
                if (bytes === null)
                    return;
                const line = new TextDecoder().decode(bytes);
                if (line === HEARTBEAT)
                    this._lastHeartbeatUs = GLib.get_monotonic_time();
                else if (line)
                    console.log(`LunariaCalendarWidget: ${line}`);
            } catch (e) {
                if (e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                    return;
                console.error(e, 'LunariaCalendarWidget: output read error');
                return;
            }
            this._readOutput();
        });
    }

    _disconnectWindowSignals() {
        if (this._widgetWindow && this._windowSignals.length > 0) {
            for (const sigId of this._windowSignals) {
                try {
                    this._widgetWindow.disconnect(sigId);
                } catch (_e) {
                    // Window may already be gone
                }
            }
        }
        this._windowSignals = [];
    }

    _onWindowCreated(window) {
        if (!this._enabled || !this._waylandClient || !window)
            return;

        let belongs = false;
        try {
            belongs = this._waylandClient.owns_window(window);
        } catch (_e) {
            belongs = false;
        }
        if (!belongs)
            return;

        this._disconnectWindowSignals();
        this._widgetWindow = window;

        try {
            window.set_type(Meta.WindowType.DESKTOP);
            window.stick();
        } catch (e) {
            console.error(e, 'LunariaCalendarWidget: failed setting desktop window type');
        }

        this._windowSignals.push(
            window.connect('size-changed', () => {
                if (this._sizeTimerId)
                    GLib.source_remove(this._sizeTimerId);
                this._sizeTimerId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 50, () => {
                    this._sizeTimerId = 0;
                    if (this._enabled)
                        this._positionWindow();
                    return GLib.SOURCE_REMOVE;
                });
            }),
            window.connect('unmanaged', () => {
                if (this._sizeTimerId) {
                    GLib.source_remove(this._sizeTimerId);
                    this._sizeTimerId = 0;
                }
                this._disconnectWindowSignals();
                if (this._widgetWindow === window)
                    this._widgetWindow = null;
            })
        );

        this._positionWindow();
        this._keepAboveDesktopIcons();

        this._scheduleTimeout(250, () => {
            this._positionWindow();
            this._keepAboveDesktopIcons();
        });
        this._scheduleTimeout(800, () => {
            this._positionWindow();
            this._keepAboveDesktopIcons();
        });
    }

    _positionWindow() {
        if (!this._enabled || !this._widgetWindow)
            return;

        let monitorIndex = Main.layoutManager.primaryIndex;
        if (monitorIndex < 0 || monitorIndex >= Main.layoutManager.monitors.length)
            monitorIndex = 0;

        const workArea = Main.layoutManager.getWorkAreaForMonitor(monitorIndex);
        if (!workArea)
            return;

        const rect = this._widgetWindow.get_frame_rect();
        const w = rect.width > 50 ? rect.width : DEFAULT_WIDGET_WIDTH;
        const targetX = Math.round(workArea.x + workArea.width - w - EDGE_MARGIN_RIGHT);
        const targetY = Math.round(workArea.y + EDGE_MARGIN_TOP);

        if (Math.abs(rect.x - targetX) > 2 || Math.abs(rect.y - targetY) > 2) {
            try {
                this._widgetWindow.move_frame(true, targetX, targetY);
            } catch (_e) {
                // Ignore transient move errors during map/unmap
            }
        }
    }

    _keepAboveDesktopIcons() {
        if (!this._enabled || !this._widgetWindow || this._raising)
            return;

        const actors = global.get_window_actors();
        let seenWidget = false;
        let desktopAboveWidget = false;

        for (const actor of actors) {
            const metaWin = actor.get_meta_window?.();
            if (!metaWin)
                continue;
            if (metaWin === this._widgetWindow) {
                seenWidget = true;
                continue;
            }
            if (seenWidget && metaWin.get_window_type() === Meta.WindowType.DESKTOP) {
                desktopAboveWidget = true;
                break;
            }
        }

        if (!desktopAboveWidget)
            return;

        this._raising = true;
        try {
            this._widgetWindow.raise();
        } catch (_e) {
            // Ignore transient raise errors
        } finally {
            this._raising = false;
        }
    }
}
