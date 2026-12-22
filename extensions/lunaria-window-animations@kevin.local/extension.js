import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const GENIE_EFFECT_NAME = 'lunaria-genie-effect';
const RWC_EFFECT_NAME = 'Rounded Corners Effect';
const MINIMIZE_DURATION_MS = 400;
const UNMINIMIZE_DURATION_MS = 380;
const MAXIMIZE_DURATION_MS = 360;
const SHADOW_FADE_MS = 140;

function clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
}

function easeInOut(t) {
    return t * t * (3.0 - 2.0 * t);
}

const MacGenieEffect = GObject.registerClass(
class MacGenieEffect extends Clutter.DeformEffect {
    _init({actor, iconRect, monitorRect, isUnminimize, duration, onComplete}) {
        super._init();
        this.set_n_tiles(32, 32);

        this._actor = actor;
        this._isUnminimize = Boolean(isUnminimize);
        this._onComplete = onComplete;
        this._finished = false;
        this._progress = this._isUnminimize ? 1.0 : 0.0;

        this._edge = this._detectDockEdge(iconRect, monitorRect);

        // Convert icon geometry to actor-local coordinates
        this._iconLocalX = iconRect.x - actor.x;
        this._iconLocalY = iconRect.y - actor.y;
        this._iconWidth = Math.max(24, iconRect.width);
        this._iconHeight = Math.max(24, iconRect.height);

        this._timeline = Clutter.Timeline.new_for_actor(actor, duration);
        this.timerId = this._timeline;
        this._timelineSignals = [
            this._timeline.connect('new-frame', timeline => {
                const raw = timeline.get_progress();
                this._progress = this._isUnminimize ? 1.0 - raw : raw;
                this.invalidate();
            }),
            this._timeline.connect('completed', () => this._finish()),
            this._timeline.connect('stopped', (_tl, isFinished) => {
                if (!isFinished)
                    this._finish();
            }),
        ];

        this._timeline.start();
    }

    _detectDockEdge(iconRect, monitorRect) {
        const iconCenterX = iconRect.x + iconRect.width / 2;
        const iconCenterY = iconRect.y + iconRect.height / 2;

        const dBottom = Math.abs((monitorRect.y + monitorRect.height) - iconCenterY);
        const dTop = Math.abs(iconCenterY - monitorRect.y);
        const dLeft = Math.abs(iconCenterX - monitorRect.x);
        const dRight = Math.abs((monitorRect.x + monitorRect.width) - iconCenterX);

        const minDist = Math.min(dBottom, dTop, dLeft, dRight);
        if (minDist === dTop)
            return 'top';
        if (minDist === dLeft)
            return 'left';
        if (minDist === dRight)
            return 'right';
        return 'bottom';
    }

    vfunc_modify_paint_volume(_pv) {
        // Returning false prevents clipping when vertices warp outside actor bounds toward the dock
        return false;
    }

    vfunc_deform_vertex(width, height, vertex) {
        if (width <= 0 || height <= 0)
            return;

        const p = clamp(this._progress, 0.0, 1.0);
        const bend = easeInOut(clamp(p / 0.38, 0.0, 1.0));
        const slide = easeInOut(clamp((p - 0.22) / 0.78, 0.0, 1.0));
        const funnel = Math.max(bend, slide);

        const u = clamp(vertex.x / width, 0.0, 1.0);
        const v = clamp(vertex.y / height, 0.0, 1.0);

        if (this._edge === 'bottom') {
            const destLeft = this._iconLocalX;
            const destRight = this._iconLocalX + this._iconWidth;
            const destEdge = Math.max(height * 0.5, this._iconLocalY + this._iconHeight * 0.5);

            const topY = slide * destEdge;
            const bottomY = height + slide * (destEdge - height);
            const newY = topY + v * (bottomY - topY);

            const dropNorm = destEdge > 0 ? clamp(newY / destEdge, 0.0, 1.0) : v;
            const curve = 0.5 * (1.0 - Math.cos(Math.PI * dropNorm));
            const factor = funnel * curve;

            const leftX = factor * destLeft;
            const rightX = width + factor * (destRight - width);

            vertex.x = leftX + u * (rightX - leftX);
            vertex.y = newY;
        } else if (this._edge === 'top') {
            const destLeft = this._iconLocalX;
            const destRight = this._iconLocalX + this._iconWidth;
            const destEdge = Math.min(height * 0.5, this._iconLocalY + this._iconHeight * 0.5);

            const topY = slide * destEdge;
            const bottomY = height + slide * (destEdge - height);
            const newY = topY + v * (bottomY - topY);

            const span = height - destEdge;
            const dropNorm = span > 0 ? clamp((height - newY) / span, 0.0, 1.0) : 1.0 - v;
            const curve = 0.5 * (1.0 - Math.cos(Math.PI * dropNorm));
            const factor = funnel * curve;

            const leftX = factor * destLeft;
            const rightX = width + factor * (destRight - width);

            vertex.x = leftX + u * (rightX - leftX);
            vertex.y = newY;
        } else if (this._edge === 'left') {
            const destTop = this._iconLocalY;
            const destBottom = this._iconLocalY + this._iconHeight;
            const destEdge = Math.min(width * 0.5, this._iconLocalX + this._iconWidth * 0.5);

            const leftX = slide * destEdge;
            const rightX = width + slide * (destEdge - width);
            const newX = leftX + u * (rightX - leftX);

            const span = width - destEdge;
            const dropNorm = span > 0 ? clamp((width - newX) / span, 0.0, 1.0) : 1.0 - u;
            const curve = 0.5 * (1.0 - Math.cos(Math.PI * dropNorm));
            const factor = funnel * curve;

            const topY = factor * destTop;
            const bottomY = height + factor * (destBottom - height);

            vertex.x = newX;
            vertex.y = topY + v * (bottomY - topY);
        } else {
            // right edge
            const destTop = this._iconLocalY;
            const destBottom = this._iconLocalY + this._iconHeight;
            const destEdge = Math.max(width * 0.5, this._iconLocalX + this._iconWidth * 0.5);

            const leftX = slide * destEdge;
            const rightX = width + slide * (destEdge - width);
            const newX = leftX + u * (rightX - leftX);

            const dropNorm = destEdge > 0 ? clamp(newX / destEdge, 0.0, 1.0) : u;
            const curve = 0.5 * (1.0 - Math.cos(Math.PI * dropNorm));
            const factor = funnel * curve;

            const topY = factor * destTop;
            const bottomY = height + factor * (destBottom - height);

            vertex.x = newX;
            vertex.y = topY + v * (bottomY - topY);
        }
    }

    stop() {
        if (this._timeline) {
            for (const id of this._timelineSignals) {
                try {
                    this._timeline.disconnect(id);
                } catch {
                    // Ignore already disconnected signal
                }
            }
            this._timelineSignals = [];
            try {
                this._timeline.stop();
            } catch {
                // Ignore if actor already disposed
            }
            this._timeline = null;
        }
    }

    _finish() {
        if (this._finished)
            return;
        this._finished = true;

        this.stop();

        const cb = this._onComplete;
        this._onComplete = null;
        if (cb)
            cb();
    }
});

export default class LunariaWindowAnimationsExtension extends Extension {
    enable() {
        this._minimizing = new Map();
        this._unminimizing = new Map();
        this._sizeChanging = new Set();
        this._destroySignals = new Map();
        this._wmSignals = [];

        const wm = Main.wm;
        this._origMinimizeDone = wm._minimizeWindowDone;
        this._origUnminimizeDone = wm._unminimizeWindowDone;
        this._origSizeChangeDone = wm._sizeChangeWindowDone;

        const self = this;
        wm._minimizeWindowDone = function (shellwm, actor) {
            if (actor && self._minimizing.has(actor))
                return;
            self._origMinimizeDone.call(this, shellwm, actor);
        };
        wm._unminimizeWindowDone = function (shellwm, actor) {
            if (actor && self._unminimizing.has(actor))
                return;
            self._origUnminimizeDone.call(this, shellwm, actor);
        };
        wm._sizeChangeWindowDone = function (shellwm, actor) {
            if (actor && self._sizeChanging.has(actor))
                return;
            self._origSizeChangeDone.call(this, shellwm, actor);
        };

        this._wmSignals.push(
            global.window_manager.connect('minimize', (shellwm, actor) =>
                this._onMinimize(shellwm, actor)),
            global.window_manager.connect('unminimize', (shellwm, actor) =>
                this._onUnminimize(shellwm, actor)),
            global.window_manager.connect('size-changed', (shellwm, actor) =>
                this._onSizeChanged(shellwm, actor)),
            global.window_manager.connect('map', (_shellwm, actor) =>
                this._onMap(actor)),
            global.window_manager.connect('destroy', (_shellwm, actor) =>
                this._onDestroy(actor))
        );
    }

    disable() {
        for (const id of this._wmSignals) {
            try {
                global.window_manager.disconnect(id);
            } catch {
                // Ignore if already disconnected
            }
        }
        this._wmSignals = [];

        for (const [actor, sigId] of this._destroySignals.entries()) {
            try {
                actor.disconnect(sigId);
            } catch {
                // Actor may already be destroyed
            }
        }
        this._destroySignals.clear();

        // Restore WindowManager completion handlers before finishing any active effects
        if (this._origMinimizeDone)
            Main.wm._minimizeWindowDone = this._origMinimizeDone;
        if (this._origUnminimizeDone)
            Main.wm._unminimizeWindowDone = this._origUnminimizeDone;
        if (this._origSizeChangeDone)
            Main.wm._sizeChangeWindowDone = this._origSizeChangeDone;

        for (const [actor, effect] of this._minimizing.entries()) {
            effect?.stop();
            try {
                if (effect)
                    actor.remove_effect(effect);
                this._restoreShadow(actor, false);
                Main.wm._minimizeWindowDone(global.window_manager, actor);
            } catch {
                // Actor may already be destroyed
            }
        }
        this._minimizing.clear();

        for (const [actor, effect] of this._unminimizing.entries()) {
            effect?.stop();
            try {
                if (effect)
                    actor.remove_effect(effect);
                this._restoreShadow(actor, false);
                Main.wm._unminimizeWindowDone(global.window_manager, actor);
            } catch {
                // Actor may already be destroyed
            }
        }
        this._unminimizing.clear();

        for (const actor of this._sizeChanging) {
            try {
                Main.wm._sizeChangeWindowDone(global.window_manager, actor);
            } catch {
                // Actor may already be destroyed
            }
        }
        this._sizeChanging.clear();

        this._origMinimizeDone = null;
        this._origUnminimizeDone = null;
        this._origSizeChangeDone = null;
    }

    _isReducedMotion() {
        return St.Settings.get().reduced_motion === St.ReducedMotion.REDUCE;
    }

    _getIconAndMonitorRect(actor) {
        const monitorIndex = actor.meta_window.get_monitor();
        const monitor = Main.layoutManager.monitors[monitorIndex] ?? Main.layoutManager.primaryMonitor;
        const monitorRect = monitor
            ? {x: monitor.x, y: monitor.y, width: monitor.width, height: monitor.height}
            : {x: 0, y: 0, width: 1920, height: 1080};

        const [hasIcon, geom] = actor.meta_window.get_icon_geometry();
        if (hasIcon && geom.width > 0 && geom.height > 0) {
            return {
                iconRect: {x: geom.x, y: geom.y, width: geom.width, height: geom.height},
                monitorRect,
            };
        }

        // Fallback to bottom-center dock area if window has no icon geometry
        return {
            iconRect: {
                x: monitorRect.x + monitorRect.width / 2 - 24,
                y: monitorRect.y + monitorRect.height - 56,
                width: 48,
                height: 48,
            },
            monitorRect,
        };
    }

    _cancelGenieOnActor(actor) {
        const minEffect = this._minimizing.get(actor);
        if (minEffect) {
            minEffect.stop();
            this._minimizing.delete(actor);
            try {
                actor.remove_effect(minEffect);
            } catch {
                // Ignore
            }
        }

        const unminEffect = this._unminimizing.get(actor);
        if (unminEffect) {
            unminEffect.stop();
            this._unminimizing.delete(actor);
            try {
                actor.remove_effect(unminEffect);
            } catch {
                // Ignore
            }
        }

        const destroySig = this._destroySignals.get(actor);
        if (destroySig) {
            this._destroySignals.delete(actor);
            try {
                actor.disconnect(destroySig);
            } catch {
                // Ignore
            }
        }
    }

    _attachGenieOutermost(actor, effect) {
        const rwcOnActor = actor.get_effect(RWC_EFFECT_NAME);
        if (rwcOnActor)
            actor.remove_effect(rwcOnActor);

        actor.add_effect_with_name(GENIE_EFFECT_NAME, effect);

        if (rwcOnActor) {
            actor.add_effect_with_name(RWC_EFFECT_NAME, rwcOnActor);
            rwcOnActor.enabled = true;
            rwcOnActor.queue_repaint();
        } else {
            const rwcOnChild = actor.get_first_child()?.get_effect(RWC_EFFECT_NAME);
            if (rwcOnChild) {
                rwcOnChild.enabled = true;
                rwcOnChild.queue_repaint();
            }
        }
    }

    _hideShadow(actor) {
        const shadow = actor?.rwcCustomData?.shadow;
        if (!shadow)
            return;
        shadow.remove_all_transitions();
        shadow.opacity = 0;
    }

    _restoreShadow(actor, animate) {
        const shadow = actor?.rwcCustomData?.shadow;
        if (!shadow)
            return;
        shadow.remove_all_transitions();
        if (animate) {
            shadow.ease({
                opacity: 255,
                duration: SHADOW_FADE_MS,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
        } else {
            shadow.opacity = 255;
        }
    }

    _watchDestroy(actor, effect) {
        const sigId = actor.connect('destroy', () => {
            this._destroySignals.delete(actor);
            effect.stop();
            this._minimizing.delete(actor);
            this._unminimizing.delete(actor);
            this._sizeChanging.delete(actor);
        });
        this._destroySignals.set(actor, sigId);
    }

    _onMap(actor) {
        if (!actor || this._isReducedMotion())
            return;
        const shadow = actor.rwcCustomData?.shadow;
        if (!shadow)
            return;

        shadow.remove_all_transitions();
        shadow.opacity = 0;
        shadow.ease({
            opacity: 255,
            duration: 250,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
        });
    }

    _onDestroy(actor) {
        const shadow = actor?.rwcCustomData?.shadow;
        if (!shadow)
            return;
        shadow.remove_all_transitions();
        shadow.ease({
            opacity: 0,
            duration: 180,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
        });
    }

    _onMinimize(shellwm, actor) {
        if (!actor || !Main.wm._minimizing.has(actor))
            return;
        if (this._isReducedMotion() || actor.width <= 0 || actor.height <= 0)
            return;

        this._cancelGenieOnActor(actor);

        // Register before remove_all_transitions so GNOME's onStopped handler doesn't complete early
        this._minimizing.set(actor, null);
        actor.remove_all_transitions();
        this._hideShadow(actor);

        const rect = actor.meta_window.get_buffer_rect();
        actor.set_position(rect.x, rect.y);
        actor.set_scale(1.0, 1.0);
        actor.set_opacity(255);
        actor.set_pivot_point(0, 0);

        const {iconRect, monitorRect} = this._getIconAndMonitorRect(actor);
        const effect = new MacGenieEffect({
            actor,
            iconRect,
            monitorRect,
            isUnminimize: false,
            duration: MINIMIZE_DURATION_MS,
            onComplete: () => {
                if (this._minimizing.get(actor) !== effect)
                    return;
                this._minimizing.delete(actor);

                const sigId = this._destroySignals.get(actor);
                if (sigId) {
                    this._destroySignals.delete(actor);
                    try {
                        actor.disconnect(sigId);
                    } catch {
                        // Ignore
                    }
                }

                try {
                    actor.remove_effect(effect);
                } catch {
                    // Ignore
                }
                this._origMinimizeDone.call(Main.wm, shellwm, actor);
                this._restoreShadow(actor, false);
            },
        });

        this._minimizing.set(actor, effect);
        this._watchDestroy(actor, effect);
        this._attachGenieOutermost(actor, effect);
    }

    _onUnminimize(shellwm, actor) {
        if (!actor || !Main.wm._unminimizing.has(actor))
            return;
        if (this._isReducedMotion() || actor.width <= 0 || actor.height <= 0)
            return;

        this._cancelGenieOnActor(actor);

        // Register before remove_all_transitions so GNOME's onStopped handler doesn't complete early
        this._unminimizing.set(actor, null);
        actor.remove_all_transitions();
        this._hideShadow(actor);

        const rect = actor.meta_window.get_buffer_rect();
        actor.set_position(rect.x, rect.y);
        actor.set_scale(1.0, 1.0);
        actor.set_opacity(255);
        actor.set_pivot_point(0, 0);
        actor.show();

        const {iconRect, monitorRect} = this._getIconAndMonitorRect(actor);
        const effect = new MacGenieEffect({
            actor,
            iconRect,
            monitorRect,
            isUnminimize: true,
            duration: UNMINIMIZE_DURATION_MS,
            onComplete: () => {
                if (this._unminimizing.get(actor) !== effect)
                    return;
                this._unminimizing.delete(actor);

                const sigId = this._destroySignals.get(actor);
                if (sigId) {
                    this._destroySignals.delete(actor);
                    try {
                        actor.disconnect(sigId);
                    } catch {
                        // Ignore
                    }
                }

                try {
                    actor.remove_effect(effect);
                } catch {
                    // Ignore
                }
                this._origUnminimizeDone.call(Main.wm, shellwm, actor);
                this._restoreShadow(actor, true);
            },
        });

        this._unminimizing.set(actor, effect);
        this._watchDestroy(actor, effect);
        this._attachGenieOutermost(actor, effect);
    }

    _onSizeChanged(shellwm, actor) {
        if (!actor || !actor.__animationInfo?.clone || !Main.wm._resizing.has(actor))
            return;
        if (this._isReducedMotion())
            return;
        if (actor.meta_window.get_window_type() !== Meta.WindowType.NORMAL)
            return;

        const actorClone = actor.__animationInfo.clone;
        const sourceRect = actor.__animationInfo.oldRect;
        const targetRect = actor.meta_window.get_frame_rect();
        if (sourceRect.width <= 0 || sourceRect.height <= 0 ||
            targetRect.width <= 0 || targetRect.height <= 0)
            return;

        const scaleX = targetRect.width / sourceRect.width;
        const scaleY = targetRect.height / sourceRect.height;

        // Register before remove_all_transitions so GNOME's onStopped handler doesn't finish early
        this._sizeChanging.add(actor);
        actorClone.remove_all_transitions();
        actor.remove_all_transitions();

        actorClone.set_position(sourceRect.x, sourceRect.y);
        actorClone.set_scale(1.0, 1.0);
        actorClone.set_opacity(255);

        actor.translation_x = -targetRect.x + sourceRect.x;
        actor.translation_y = -targetRect.y + sourceRect.y;
        actor.scale_x = 1.0 / scaleX;
        actor.scale_y = 1.0 / scaleY;
        actor.opacity = 255;

        actorClone.ease({
            x: targetRect.x,
            y: targetRect.y,
            scale_x: scaleX,
            scale_y: scaleY,
            opacity: 0,
            duration: MAXIMIZE_DURATION_MS,
            mode: Clutter.AnimationMode.EASE_OUT_EXPO,
        });

        actor.ease({
            scale_x: 1.0,
            scale_y: 1.0,
            translation_x: 0,
            translation_y: 0,
            opacity: 255,
            duration: MAXIMIZE_DURATION_MS,
            mode: Clutter.AnimationMode.EASE_OUT_EXPO,
            onStopped: () => {
                if (!this._sizeChanging.delete(actor))
                    return;
                this._origSizeChangeDone.call(Main.wm, shellwm, actor);
            },
        });
    }
}
