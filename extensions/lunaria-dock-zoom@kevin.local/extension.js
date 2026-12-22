import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Graphene from 'gi://Graphene';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PEAK_SCALE = 1.42;
const PEAK_LIFT = 12;
const HOVER_DURATION_MS = 95;
const LEAVE_DURATION_MS = 180;
const NEIGHBOR_RADIUS_FACTOR = 2.35;

export default class LunariaDockZoomExtension extends Extension {
    enable() {
        this._hooks = new Map();
        this._clipStates = new Map();
        this._animatedTargets = new Set();
        this._uiSignals = [];
        this._rescanIdleId = 0;

        this._rescan();

        if (Main.layoutManager?.uiGroup) {
            this._uiSignals.push(
                Main.layoutManager.uiGroup.connect('child-added', () => this._scheduleRescan()),
                Main.layoutManager.uiGroup.connect('child-removed', () => this._scheduleRescan())
            );
        }
    }

    disable() {
        if (this._rescanIdleId) {
            GLib.source_remove(this._rescanIdleId);
            this._rescanIdleId = 0;
        }

        if (Main.layoutManager?.uiGroup) {
            for (const id of this._uiSignals)
                Main.layoutManager.uiGroup.disconnect(id);
        }
        this._uiSignals = [];

        for (const [actor, data] of this._hooks.entries()) {
            for (const id of data.signalIds) {
                try {
                    actor.disconnect(id);
                } catch {
                    // Actor may already be destroyed
                }
            }
        }
        this._hooks.clear();

        for (const target of this._animatedTargets) {
            try {
                target.remove_all_transitions();
                target.scale_x = 1.0;
                target.scale_y = 1.0;
                target.translation_x = 0;
                target.translation_y = 0;
            } catch {
                // Target may already be destroyed
            }
        }
        this._animatedTargets.clear();

        for (const [actor, prevClip] of this._clipStates.entries()) {
            try {
                actor.clip_to_allocation = prevClip;
            } catch {
                // Actor may already be destroyed
            }
        }
        this._clipStates.clear();
    }

    _scheduleRescan() {
        if (this._rescanIdleId)
            return;

        this._rescanIdleId = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._rescanIdleId = 0;
            this._rescan();
            return GLib.SOURCE_REMOVE;
        });
    }

    _rescan() {
        const uiGroup = Main.layoutManager?.uiGroup;
        if (uiGroup) {
            const containers = [];
            this._findByName(uiGroup, 'dashtodockContainer', containers);

            for (const container of containers) {
                const dashContainers = [];
                this._findByName(container, 'dashtodockDashContainer', dashContainers);
                const eventActor = dashContainers[0] ?? container;
                this._hookDock(eventActor, container);
            }
        }

        const overviewDash = Main.overview?.dash;
        if (overviewDash && !this._hooks.has(overviewDash))
            this._hookDock(overviewDash, overviewDash);

        // Prune destroyed actors
        for (const actor of [...this._hooks.keys()]) {
            if (!actor.get_parent())
                this._hooks.delete(actor);
        }
    }

    _findByName(root, name, results) {
        if (!root)
            return;

        if (root.name === name)
            results.push(root);

        for (const child of root.get_children())
            this._findByName(child, name, results);
    }

    _findDockItems(root, results) {
        if (!root)
            return;

        if (root.has_style_class_name?.('dash-item-container')) {
            results.push(root);
            return;
        }

        for (const child of root.get_children())
            this._findDockItems(child, results);
    }

    _unclipHierarchy(root) {
        const namesToUnclip = new Set([
            'dashtodockContainer',
            'dash',
            'dashtodockDashContainer',
            'dashtodockDashScrollview',
            'dashtodockBoxContainer',
        ]);

        const visit = actor => {
            if (!actor)
                return;

            if (namesToUnclip.has(actor.name) ||
                actor.has_style_class_name?.('dash-item-container') ||
                actor.get_parent()?.name === 'dashtodockBoxContainer') {
                if (!this._clipStates.has(actor))
                    this._clipStates.set(actor, actor.clip_to_allocation);
                actor.clip_to_allocation = false;
            }

            for (const child of actor.get_children())
                visit(child);
        };

        visit(root);
    }

    _getPosition(container) {
        for (const pos of ['bottom', 'top', 'left', 'right']) {
            if (container.has_style_class_name?.(pos))
                return pos;
        }
        return 'bottom';
    }

    _getPivot(position) {
        switch (position) {
        case 'top':
            return new Graphene.Point({x: 0.5, y: 0.0});
        case 'left':
            return new Graphene.Point({x: 0.0, y: 0.5});
        case 'right':
            return new Graphene.Point({x: 1.0, y: 0.5});
        case 'bottom':
        default:
            return new Graphene.Point({x: 0.5, y: 1.0});
        }
    }

    _resolveTarget(item) {
        return item.icon ?? item.child?.icon ?? item.child ?? null;
    }

    _hookDock(eventActor, layoutRoot) {
        if (this._hooks.has(eventActor))
            return;

        this._unclipHierarchy(layoutRoot);

        const signalIds = [
            eventActor.connect('captured-event', (_actor, event) => {
                const type = event.type();
                if (type === Clutter.EventType.MOTION || type === Clutter.EventType.ENTER) {
                    const [x, y] = event.get_coords();
                    this._applyWave(eventActor, layoutRoot, x, y);
                } else if (type === Clutter.EventType.LEAVE) {
                    const related = event.get_related();
                    if (!related || !eventActor.contains(related))
                        this._resetWave(layoutRoot);
                }
                return Clutter.EVENT_PROPAGATE;
            }),
            eventActor.connect('destroy', () => {
                this._hooks.delete(eventActor);
            }),
        ];

        this._hooks.set(eventActor, {layoutRoot, signalIds});
    }

    _applyWave(eventActor, layoutRoot, pointerX, pointerY) {
        this._unclipHierarchy(layoutRoot);

        const position = this._getPosition(layoutRoot);
        const horizontal = position === 'bottom' || position === 'top';
        const pivot = this._getPivot(position);

        const items = [];
        this._findDockItems(eventActor, items);

        for (const item of items) {
            if (!item.visible)
                continue;

            const target = this._resolveTarget(item);
            if (!target)
                continue;

            const [ix, iy] = item.get_transformed_position();
            const iw = item.width;
            const ih = item.height;
            if (iw <= 0 || ih <= 0)
                continue;

            const center = horizontal ? ix + iw / 2 : iy + ih / 2;
            const pointer = horizontal ? pointerX : pointerY;
            const dist = Math.abs(pointer - center);
            const itemSize = horizontal ? iw : ih;
            const radius = Math.max(itemSize, 40) * NEIGHBOR_RADIUS_FACTOR;

            let scale = 1.0;
            let lift = 0;
            if (dist < radius) {
                const t = 0.5 * (1.0 + Math.cos((Math.PI * dist) / radius));
                scale = 1.0 + (PEAK_SCALE - 1.0) * t;
                lift = PEAK_LIFT * t;
            }

            let tx = 0;
            let ty = 0;
            if (position === 'bottom')
                ty = -lift;
            else if (position === 'top')
                ty = lift;
            else if (position === 'left')
                tx = lift;
            else if (position === 'right')
                tx = -lift;

            target.pivot_point = pivot;
            this._animatedTargets.add(target);

            target.ease({
                scale_x: scale,
                scale_y: scale,
                translation_x: tx,
                translation_y: ty,
                duration: HOVER_DURATION_MS,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
        }
    }

    _resetWave(layoutRoot) {
        const items = [];
        this._findDockItems(layoutRoot, items);

        for (const item of items) {
            const target = this._resolveTarget(item);
            if (!target || !this._animatedTargets.has(target))
                continue;

            target.ease({
                scale_x: 1.0,
                scale_y: 1.0,
                translation_x: 0,
                translation_y: 0,
                duration: LEAVE_DURATION_MS,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
        }
    }
}
