# Ship Fitting Customizer. Reverie login provider for client 3724492 (Python 2.7).
# Keep the native eight-wide hotkey maps and the structure slot lists intact.
PERSONAL = globals().get('REVERIE_MOD') == 'local-ibis-slot-sync'
SHIPS = {}
RIGS = {}
RIG_FLAGS = (92, 93, 94, 95, 96, 97, 98, 99, 30063)
RACKS = ((27, 28, 29, 30, 31, 32, 33, 34, 189, 30000, 30001, 30002, 30003, 30004, 30005, 30006, 30007, 30008, 30009, 30010, 30011, 30012, 30013, 30014), (19, 20, 21, 22, 23, 24, 25, 26, 30016, 30017, 30018, 30019, 30020, 30021, 30022, 30023, 30024, 30025, 30026, 30027, 30028, 30029, 30030, 30031), (11, 12, 13, 14, 15, 16, 17, 18, 30032, 30033, 30034, 30035, 30036, 30037, 30038, 30039, 30040, 30041, 30042, 30043, 30044, 30045, 30046, 30047))
ATTRS = (14, 13, 12)
EXTRA = dict((flag, (row, i)) for row, rack in enumerate(RACKS)
             for i, flag in enumerate(rack) if i >= 8)
KEYS = ('hiSlot', 'medSlot', 'loSlot')


def wrap(owner, name, hook):
    original = getattr(owner, name)
    if getattr(original, '_ibis_slots', False):
        return

    def dispatch(*args, **kwargs):
        return hook(original, *args, **kwargs)
    dispatch._ibis_slots = True
    setattr(owner, name, dispatch)


def hull(item):
    return PERSONAL and getattr(item, 'categoryID', None) == 6


def live_counts(control):
    if PERSONAL and hasattr(control, 'GetDogmaLocation'):
        loc, key = control.GetDogmaLocation(), control.GetItemID()
        if loc and hull(loc.dogmaItems.get(key)):
            return tuple(int(loc.GetAttributeValue(key, a) or 0) for a in ATTRS + (1137,))


def rig_plan(control):
    live = live_counts(control)
    return live[3:] if live else RIGS.get(control.GetTypeID())


def exists(original, location, shipID, flagID):
    if PERSONAL and (flagID in EXTRA or flagID in RIG_FLAGS[3:]):
        if not hull(location.dogmaItems.get(shipID)):
            return False if flagID in EXTRA or flagID == RIG_FLAGS[-1] else original(location, shipID, flagID)
        if flagID in EXTRA:
            row, index = EXTRA[flagID]
            return index < (location.GetAttributeValue(shipID, ATTRS[row]) or 0) <= 24
        return RIG_FLAGS.index(flagID) < (location.GetAttributeValue(shipID, 1137) or 0) <= 9
    if flagID in RIG_FLAGS[3:]:
        plan = RIGS.get(getattr(location.dogmaItems.get(shipID), 'typeID', None))
        if plan:
            return RIG_FLAGS.index(flagID) < (location.GetAttributeValue(shipID, 1137) or 0) == plan[0]
        if flagID == RIG_FLAGS[-1]:
            return False
    if flagID not in EXTRA:
        return original(location, shipID, flagID)
    row, index = EXTRA[flagID]
    ship = location.dogmaItems.get(shipID)
    return (getattr(ship, 'typeID', None) in SHIPS and
            index < (location.GetAttributeValue(shipID, ATTRS[row]) or 0) <= 24)


def native(flag):
    if flag == RIG_FLAGS[-1]:
        return RIG_FLAGS[-2]
    return RACKS[EXTRA[flag][0]][7] if flag in EXTRA else flag


class HardwareView(object):
    # Only the native hardware counter sees a contiguous flag.
    def __init__(self, item):
        self.flagID = native(item.flagID)
        self.typeID = item.typeID
        self.groupID = item.groupID


def fitted_ship(items, type_id):
    # ShipDogmaItem.SetLocation registers the hull in its own fittedItems.
    # This preserves the distinction between a ghost and the real ship.
    if PERSONAL:
        for item in items:
            if item.typeID == type_id and hull(item):
                return item


def layout(original, moduleTypeID, shipTypeID, dogmaStaticMgr, currentModuleList):
    ship = fitted_ship(currentModuleList, shipTypeID)
    if ship or shipTypeID in SHIPS or shipTypeID in RIGS:
        currentModuleList = [HardwareView(i) if native(i.flagID) != i.flagID else i
                             for i in currentModuleList]
    result = original(moduleTypeID, shipTypeID, dogmaStaticMgr, currentModuleList)
    if ship:
        attrs = result[0]
        for attr in ATTRS + (1137,):
            if attr in attrs:
                n = int(ship.dogmaLocation.GetAttributeValue(ship.itemID, attr) or 0)
                if attr == 14 and (shipTypeID in SHIPS or n != attrs[attr]):
                    for key in (101, 102):
                        if key in attrs:
                            attrs[key] = n
                attrs[attr] = n
    return result


def hardware(original, dogmaStaticMgr, shipTypeID, moduleTypeID, flagID, currentModuleList):
    ship = fitted_ship(currentModuleList, shipTypeID)
    if ship and (flagID in EXTRA or flagID == RIG_FLAGS[-1]):
        if ship.dogmaLocation.SlotExists(ship.itemID, flagID):
            flagID = native(flagID)
    elif flagID == RIG_FLAGS[-1] and RIGS.get(shipTypeID, (0,))[0] == 9:
        flagID = native(flagID)
    elif flagID in EXTRA and shipTypeID in SHIPS:
        row, index = EXTRA[flagID]
        if index < (dogmaStaticMgr.GetTypeAttribute2(shipTypeID, ATTRS[row]) or 0) <= 24:
            flagID = native(flagID)
    return original(dogmaStaticMgr, shipTypeID, moduleTypeID, flagID, currentModuleList)


def inventory(original, container):
    items = original(container)
    type_id = getattr(container.item, 'typeID', None)
    extra = (tuple(EXTRA) + RIG_FLAGS[3:] if hull(container.item)
             else enabled_flags(type_id) + rig_extras(type_id))
    if extra:
        return list(items) + [i for i in container.List() if i.flagID in extra and i not in items]
    return items


def enabled_flags(type_id, counts=None):
    counts = counts or SHIPS.get(type_id, (0, 0, 0))
    return tuple(flag for row, rack in enumerate(RACKS) for flag in rack[8:int(counts[row])])


def rig_extras(type_id, control=None):
    plan = rig_plan(control) if control else RIGS.get(type_id)
    return RIG_FLAGS[3:plan[0]] if plan else ()


def sync_controller(controller, flags):
    slots = controller.slotsByFlagID
    flags = flags + rig_extras(controller.GetTypeID(), controller)
    for flag in tuple(EXTRA) + RIG_FLAGS[3:]:
        if flag in flags:
            if flag not in slots:
                factory = controller.GetSlotClass(flag)
                slots[flag] = factory(flagID=flag, parentController=controller)
                controller.slotsByGroups[-flag] = [slots[flag]]
        elif flag in slots:
            controller.slotsByGroups.pop(-flag, None)
            slots.pop(flag).Close()


# Shared palette for the three racks. Decoration is behind native state overlays.
COLORS = ((0.42, 0.84, 1.0, 0.94), (1.0, 0.76, 0.34, 0.94), (0.48, 0.94, 0.74, 0.94), (0.86, 0.70, 1.0, 0.97))
FAMILIES = dict((flag, row) for row, rack in enumerate(RACKS) for flag in rack)
FACTORS = (1.0, 0.70, 0.50)


def decorate(slot, row, inset=1):
    from carbonui import uiconst
    from carbonui.primitives.fill import Fill
    from carbonui.primitives.frame import Frame
    if getattr(slot, '_ibis_back', None) is None:
        slot._ibis_back = Fill(bgParent=slot, state=uiconst.UI_DISABLED, padding=inset,
                               color=(0.012, 0.024, 0.045, 0.91))
        slot._ibis_edge = Frame(bgParent=slot, state=uiconst.UI_DISABLED, padding=inset,
                                fillCenter=False, color=COLORS[row], idx=0)
    slot._ibis_edge.display = slot._ibis_back.display = True


def fit_art(slot):
    from eve.client.script.ui.shared.fitting.fittingUtil import GetScaleFactor
    if slot.destroyed:
        return
    flag = slot.controller.GetFlagID()
    if flag in RIG_FLAGS:
        plan = rig_plan(slot.controller.parentController)
        if plan:
            slot.display = RIG_FLAGS.index(flag) < plan[0]
            slot._rig_display = True
            if plan[0] > 3:
                slot.flagIcon.SetSize(slot.width, slot.width)
                slot.sr.underlay.padding = (0, 0, 0, 0)
                for name in ('moduleSlotFill', 'warningFill', 'skillSprite'):
                    sprite = getattr(slot, name, None)
                    if sprite is not None:
                        sprite.padding = (0, 0, 0, 0)
        elif getattr(slot, '_rig_display', False):
            slot.display = True
            slot._rig_display = False
        return
    if flag in FAMILIES and flag not in EXTRA:
        owner = slot.controller.parentController
        if (owner.GetTypeID() in SHIPS or live_counts(owner)) and slot.controller.CurrentShipIsLoaded():
            slot.display = bool(slot.controller.SlotExists())
            slot._rack_display = True
        elif getattr(slot, '_rack_display', False):
            slot.display = True
            slot._rack_display = False
        return
    if flag not in EXTRA:
        return
    factor = FACTORS[EXTRA[flag][1] // 8]
    side = int(round(int(48 * GetScaleFactor()) * factor))
    slot.flagIcon.SetSize(side, side)
    padding = tuple(int(round(v * factor)) for v in (-8, -4, -8, -4))
    for name in ('moduleSlotFill', 'warningFill', 'skillSprite'):
        sprite = getattr(slot, name, None)
        if sprite is not None:
            sprite.padding = padding
    slot.sr.underlay.padding = padding


def sync_ring(view, center, flags):
    controller = view.controller
    if not hasattr(controller, 'slotsByFlagID'):
        return
    configured = controller.GetTypeID() in SHIPS or live_counts(controller)
    for rack in RACKS:
        for flag in rack[:8]:
            slot = view.slots.get(flag)
            if slot is None:
                continue
            if configured:
                decorate(slot, FAMILIES[flag])
            elif getattr(slot, '_ibis_back', None) is not None:
                slot._ibis_edge.display = slot._ibis_back.display = False
    rig_flags = rig_extras(controller.GetTypeID(), controller)
    for flag in tuple(EXTRA) + RIG_FLAGS[3:]:
        if flag not in flags and flag not in rig_flags:
            slot = view.slots.pop(flag, None)
            if slot is not None:
                if slot in view.slotList:
                    view.slotList.remove(slot)
                slot.Close()
    sync_controller(controller, flags)
    for flag in flags:
        if flag in view.slots and view.slots[flag] in view.slotList:
            continue
        row, index = EXTRA[flag]
        ring, column = divmod(index, 8)
        arc, length = controller.SLOTGROUP_LAYOUT_ARCS[row]
        adder = center.SlotAdder(controller, center.FittingSlot)
        # SlotAdder computes left/top from these dimensions. Keep the transform
        # at unit scale so icon, tooltip anchor and native mouse target agree.
        factor = FACTORS[ring]
        adder.width = int(round(adder.width * factor))
        adder.height = int(round(adder.height * factor))
        adder.rad = int(adder.rad * (1.0, 0.77, 0.59)[ring])
        adder.StartGroup(arc + length * column / 8.0, length, 8)
        slot = adder.AddSlot(view.slotCont, flag)
        slot.pickRadius = slot.width / 2.0
        decorate(slot, row)
        slot.opacity = 1.0
        view.slots[flag] = slot
        view.slotList.append(slot)
    sync_rigs(view, center)
    # FittingCont takes a snapshot during initial construction.
    parent = getattr(view, 'parent', None)
    if getattr(parent, 'fittingCenter', None) is view:
        for flag in tuple(EXTRA) + RIG_FLAGS[3:]:
            if flag in view.slots:
                parent.slots[flag] = view.slots[flag]
            else:
                parent.slots.pop(flag, None)


def sync_rigs(view, center):
    # Reuse native slot controllers and picking. Keep the subsystem arc free.
    import math
    count = (rig_plan(view.controller) or (0,))[0]
    for i, flag in enumerate(RIG_FLAGS[:max(3, count)]):
        slot = view.slots.get(flag)
        if count <= 3:
            if slot is not None:
                if getattr(slot, '_rig_origin', None):
                    (slot.left, slot.top, slot.width, slot.height, slot.rotation, slot.radCosSin,
                     slot.pickRadius, slot.sr.underlay.padding, icon_size) = slot._rig_origin
                    slot.flagIcon.SetSize(*icon_size)
                    slot._rig_origin = None
                    for name in ('moduleSlotFill', 'warningFill', 'skillSprite'):
                        sprite = getattr(slot, name, None)
                        if sprite is not None:
                            sprite.padding = slot.sr.underlay.padding
                    slot._ibis_edge.display = slot._ibis_back.display = False
                fit_art(slot)
            continue
        adder = center.SlotAdder(view.controller, center.FittingSlot)
        adder.width = adder.height = int(adder.rad * 0.123)
        adder.rad = int(adder.rad * 0.79)
        angle = 270.0 + (i - (count - 1) / 2.0) * 10.5
        adder.StartGroup(angle, 10.5, 1)
        if slot is None or slot not in view.slotList:
            slot = adder.AddSlot(view.slotCont, flag)
            view.slots[flag] = slot
            view.slotList.append(slot)
            slot.opacity = 1.0
        else:
            if i < 3 and not getattr(slot, '_rig_origin', None):
                slot._rig_origin = (slot.left, slot.top, slot.width, slot.height, slot.rotation,
                                    slot.radCosSin, slot.pickRadius, slot.sr.underlay.padding,
                                    (slot.flagIcon.width, slot.flagIcon.height))
            slot.left, slot.top, cos, sin = adder.GetPositionNumbers(angle)
            slot.width, slot.height = adder.width, adder.height
            slot.rotation = -math.radians(angle)
            slot.radCosSin = (adder.rad, cos, sin, adder.center, adder.center)
        slot.pickRadius = slot.width / 2.0
        decorate(slot, 3)
        fit_art(slot)


def counter(markers, used, capacity, centered=False):
    # Reuse native icons and tooltip owners. Only replace the row of dots.
    from carbonui import uiconst
    from eve.client.script.ui.control.eveLabel import EveLabelMedium
    for marker in markers:
        marker.display = False
    ref = markers[len(markers) // 2]
    label = getattr(ref, '_sfc_count', None)
    if label is None or label.destroyed:
        label = ref._sfc_count = EveLabelMedium(parent=ref.parent, idx=0, bold=True,
                                               align=uiconst.CENTER if centered else uiconst.TOPLEFT,
                                               state=uiconst.UI_DISABLED)
    label.text = '%d/%d' % (used, capacity)
    if not centered:
        label.left = int(ref.left + (ref.width - label.textwidth) // 2)
        label.top = int(ref.top + (ref.height - label.textheight) // 2)
    label.display = True


def restore_counters(rows):
    for markers in rows:
        for marker in markers:
            label = getattr(marker, '_sfc_count', None)
            if label is not None and not label.destroyed:
                label.display = False


def fitting_counts(original, view):
    control = view.controller
    live = live_counts(control)
    if control.GetTypeID() not in SHIPS and (not live or live[0] <= 8):
        restore_counters((view.turretSlots, view.launcherSlots))
        return original(view)
    # The controller iterates fitted items, including every member of a bank.
    launchers, turrets = control.GetNumTurretsAndLaunchersFitted()
    capacity = int(control.GetNumHiSlots() or 0)
    counter(view.turretSlots, turrets, capacity)
    counter(view.launcherSlots, launchers, capacity)


def info_load(original, entry, node):
    rows = entry.sr
    if not node.get('sfcCounts'):
        restore_counters((rows.turretBubbles, rows.launcherBubbles))
        return original(entry, node)
    rows.node = node
    counter(rows.turretBubbles, node['turretSlotsUsed'], node['turretSlotCount'], True)
    counter(rows.launcherBubbles, node['launcherSlotsUsed'], node['launcherSlotCount'], True)


def rack_bounds(width, height, left, top, anchor_height, positions, full, above, fighter):
    # The middle row is offset by one third of a cell. Test exact integer
    # widths for asymmetric racks so a short mid row costs no extra space.
    columns = [0, 0, 0]
    for row, col in positions:
        columns[row] = max(columns[row], col + 1)
    gap = 4 if full else 0
    def span(side):
        return max(n * side + ((n - 1) // 8) * gap + (side // 3 if row == 1 else 0)
                   for row, n in enumerate(columns) if n)
    def largest(space):
        return next((n for n in range(64, 0, -1) if span(n) <= space and 3*n <= height), 1)
    side = largest(width - left - 4)
    if side < 32:
        # A narrow or displaced HUD uses a separate band clear of the controls.
        side = largest(width - 8)
        left = max(0, min(left, width - span(side) - 4))
        top += anchor_height + 4 if above else -3 * side - 4
    else:
        top += (anchor_height - 3 * side) // 2
    top = max(0, min(top, height - 3 * side))
    if fighter:
        fx, fy, fw, fh = fighter
        if (left < fx + fw and fx < left + span(side) and top < fy + fh and fy < top + 3 * side):
            choices = [t for t in (fy - 3 * side - 4, fy + fh + 4) if 0 <= t <= height - 3 * side]
            if choices:
                top = min(choices, key=lambda t: abs(t - top))
            else:
                # Preserve fighter picking even on small, scaled desktops.
                room = max(fy, height - fy - fh)
                side = min(side, max(1, int((room - 4) // 3)))
                top = 0 if fy >= room else height - 3 * side
    return left, top, side, span(side), gap


def command_hint(position):
    from carbonui.uicore import uicore
    if position is not None:
        row, col = position
        if 0 <= row < 3 and 0 <= col < 8:
            rack = ('High', 'Medium', 'Low')[row]
            return uicore.cmd.GetShortcutStringByFuncName('CmdActivate%sPowerSlot%d' % (rack, col + 1))


def tooltip_shortcut(original, tooltip, moduleInfoItem):
    owner = tooltip.owner
    slot = owner if hasattr(owner, '_sfc_position') else getattr(owner, 'parent', None)
    if getattr(slot, '_sfc_compact', False):
        return command_hint(slot._sfc_position)
    return original(tooltip, moduleInfoItem)


def tray_position(original, view, row, col):
    panel = getattr(view, '_ibis_panel', None)
    if panel is not None and not panel.full:
        return panel.keys.get((row, col))
    return original(view, row, col)


def refresh_shortcuts(original, view):
    result = original(view)
    panel = getattr(view, '_ibis_panel', None)
    if panel is not None and not panel.full:
        panel.shortcuts()
    return result


class RackPanel(object):
    """Keep the native buttons under a pickable, screen-sized HUD ancestor."""
    def __init__(self, view, preview, counts):
        from carbonui import uiconst
        from carbonui.primitives.container import Container
        self.view = view
        self.preview = preview
        self.anchor = view.parent.parent if preview else view.parent
        self.root = self.anchor.parent
        self.panel = Container(parent=self.root, name='ibisRacks', idx=0,
                               align=uiconst.TOPLEFT, state=uiconst.UI_PICKCHILDREN)
        self.signals = []
        self.fighter = None
        self.fighter_signals = []
        self.slots = {}
        self.full = True
        self.keys = {}
        self.native_order = None if preview else view.slotsByOrder
        self.order = []
        self.counts = counts
        self.positions = {}
        self.cells = {}
        self.hidden = uiconst.UI_HIDDEN
        self.busy = False
        node = view
        while node is not None:
            for signal in (node.on_position_changed, node.on_size_changed, node.on_display_changed):
                signal.connect(self.place)
                self.signals.append(signal)
            if node is self.root:
                break
            node = node.parent

    def attach(self, flag, slot):
        # Reuse the actual registered button. A physical cell bounds picking,
        # while a top-left transform scales its complete native artwork.
        from carbonui import uiconst
        from carbonui.primitives.container import Container
        from carbonui.primitives.transform import Transform
        size = slot.width
        cell = Container(parent=self.panel, align=uiconst.TOPLEFT, state=uiconst.UI_PICKCHILDREN, clipChildren=True)
        face = Transform(parent=cell, align=uiconst.TOPLEFT, state=uiconst.UI_PICKCHILDREN,
                         width=size, height=size, scalingCenter=(0, 0))
        slot.SetParent(face)
        slot.left = slot.top = 0
        self.slots[flag] = slot
        self.cells[flag] = (cell, face, size)

    def watch_fighter(self, fighter):
        if fighter is self.fighter:
            return
        for signal in self.fighter_signals:
            signal.disconnect(self.place)
        self.fighter_signals = []
        self.fighter = fighter
        if fighter is not None:
            for signal in (fighter.on_position_changed, fighter.on_size_changed, fighter.on_display_changed):
                signal.connect(self.place)
                self.fighter_signals.append(signal)

    def place(self, *args):
        from eve.client.script.util.settings import IsShipHudTopAligned
        if self.busy or self.panel.destroyed or self.view.destroyed:
            return
        self.busy = True
        try:
            panel = self.panel
            panel.display = bool(self.positions and self.view.IsVisible() and self.view.IsClickable())
            if not panel.display:
                return
            x, y, w, h = self.root.GetAbsolute()
            # Classic overload controls extend 40 px into the native tray.
            # In the new HUD use the utility column's actual right edge.
            left = self.view.GetAbsoluteLeft() - x + (4 if self.preview else 48)
            for name in ('moduleToggleCont', 'stanceButtons', 'trayUtilities', 'centerParent'):
                widget = getattr(self.root, name, None)
                if widget is not None and not widget.destroyed and widget.IsVisible():
                    left = max(left, widget.GetAbsoluteRight() - x + 4)
            fighter = getattr(self.root, 'fighterCont', None)
            self.watch_fighter(fighter if fighter is not None and not fighter.destroyed else None)
            obstacle = None
            if self.fighter is not None and self.fighter.IsVisible():
                fx, fy, fw, fh = self.fighter.GetAbsolute()
                obstacle = (fx - x, fy - y, fw, fh)
            top, height = self.anchor.GetAbsolute()[1::2]
            left, top, pitch, span, gap = rack_bounds(w, h, max(0, left), top - y, height,
                                                       self.positions.values(), self.full,
                                                       IsShipHudTopAligned(), obstacle)
            panel.width, panel.height = span, 3 * pitch
            panel.left, panel.top = left, top
            for flag, (row, col) in self.positions.items():
                cell, face, size = self.cells[flag]
                cell.left = col * pitch + col // 8 * gap + (pitch // 3 if row == 1 else 0)
                cell.top = row * pitch
                cell.width = cell.height = pitch
                factor = float(pitch) / size
                face.scale = (factor, factor)
                slot = self.slots[flag]
                slot.left = slot.top = 0
                # Expand only the non-interactive artwork. The native ring,
                # button, shortcuts and the physical picking cell stay put.
                button = slot if self.preview else slot.sr.module
                icon = getattr(button, 'icon', None)
                if icon is not None and not icon.destroyed:
                    # Round inward so even a scaled cell retains a pixel per edge.
                    inset = int(-(-size // pitch))
                    if self.preview:
                        if not hasattr(slot, '_sfc_icon_size'):
                            slot._sfc_icon_size = (icon.width, icon.height)
                        icon.width = icon.height = max(1, size - 2 * inset)
                    else:
                        pad = inset - (size - button.width) // 2
                        icon.padding = (pad, pad, pad, pad)
        finally:
            self.busy = False

    def shortcuts(self):
        self.keys = {}
        for flag, slot in self.slots.items():
            slot._sfc_compact = not self.full
            pos = self.positions.get(flag)
            slot._sfc_position = pos if pos and pos[1] < 8 else None
            if self.full:
                if not self.preview and hasattr(slot, '_sfc_hint_state'):
                    slot.sr.shortcutHint.state = slot._sfc_hint_state
                    del slot._sfc_hint_state
                if self.preview and flag in EXTRA:
                    slot.SetShortcut('')
                continue
            if slot._sfc_position is not None:
                self.keys[pos] = slot
            key = command_hint(slot._sfc_position)
            if self.preview:
                slot.SetShortcut(key or '')
            else:
                from carbonui import uiconst
                hint = slot.sr.shortcutHint
                if not hasattr(slot, '_sfc_hint_state'):
                    slot._sfc_hint_state = getattr(hint, 'state', uiconst.UI_HIDDEN)
                hint.text = '<center>' + (key or '')
                hint.state = uiconst.UI_DISABLED if key else uiconst.UI_HIDDEN
                if key and hasattr(hint, 'SetOrder'):
                    hint.SetOrder(0)
        if not self.preview:
            self.view.slotsByOrder = self.native_order if self.full else self.keys

    def arrange(self, full):
        self.full = full
        self.positions = {}
        for row, rack in enumerate(RACKS):
            compact = 0
            order = [f for f in self.order if f in rack[:8]]
            if full or sorted(order) != list(rack[:8]):
                order = list(rack[:8])
            for flag in order + list(rack[8:]):
                index = rack.index(flag)
                if flag not in self.slots:
                    continue
                slot = self.slots[flag]
                shown = slot.IsShown() if self.preview else slot.state != self.hidden
                if index >= self.counts[row]:
                    shown = False
                self.cells[flag][0].display = shown
                if shown:
                    self.positions[flag] = (row, index if full else compact)
                    compact += 1
        self.shortcuts()
        if full:
            self.view.RefreshShortcuts()
        self.place()

    def close(self):
        self.watch_fighter(None)
        for signal in self.signals:
            signal.disconnect(self.place)
        self.signals = []
        view = self.view
        if not self.preview:
            view.slotsByOrder = self.native_order
        mapping = view.slots_by_flag if self.preview else view.slotsByFlag
        for flag, slot in self.slots.items():
            slot._sfc_compact = False
            if self.preview and slot in view._revealing:
                view._revealing.remove(slot)
            if self.preview and flag not in EXTRA:
                if not slot.destroyed:
                    if hasattr(slot, '_sfc_icon_size'):
                        slot.icon.width, slot.icon.height = slot._sfc_icon_size
                    slot.SetParent(view)
            elif mapping.get(flag) is slot:
                mapping.pop(flag)
        self.panel.Close()
        view._ibis_panel = None


def clear_panel(view):
    panel = getattr(view, '_ibis_panel', None)
    if panel is not None:
        panel.close()


def classic(view, hud):
    pilot = view.controller
    if pilot.IsControllingStructure() or (not PERSONAL and pilot.GetTypeID() not in SHIPS):
        return
    counts = (pilot.GetNumHiSlots(), pilot.GetNumMedSlots(), pilot.GetNumLowSlots())
    if pilot.GetTypeID() not in SHIPS and max(counts) <= 8:
        return
    panel = view._ibis_panel = RackPanel(view, False, counts)
    for rack in RACKS:
        for flag in rack[:8]:
            panel.attach(flag, view.slotsByFlag[flag])
    for flag in enabled_flags(pilot.GetTypeID(), counts if PERSONAL else None):
        row, col = EXTRA[flag]
        slot = hud.ShipSlot(parent=panel.panel, pos=(0, 0, 64, 64), name='rack%d' % flag,
                            align=hud.uiconst.TOPLEFT, state=hud.uiconst.UI_HIDDEN)
        slot.sr.module = None
        slot.sr.slotFlag = flag
        slot.sr.slotPos = (row, col)
        slot.sr.shortcutHint = hud.EveLabelSmall(parent=slot, text='', width=64, top=30, state=hud.uiconst.UI_HIDDEN)
        view.slotsByFlag[flag] = slot
        panel.attach(flag, slot)


def classic_visibility(view, hud):
    panel = getattr(view, '_ibis_panel', None)
    if panel is None:
        return
    show = settings.user.ui.Get('showEmptySlots', 0)
    labels = ('EmptyHighSlot', 'EmptyMediumSlot', 'EmptyLowSlot')
    icons = ('ui_8_64_11', 'ui_8_64_10', 'ui_8_64_9')
    for flag, slot in panel.slots.items():
        if flag not in EXTRA:
            continue
        row = EXTRA[flag][0]
        empty = slot.sr.module is None
        slot.showAsEmpty = bool(empty and show and flag not in view.passiveFiltered)
        slot.state = hud.uiconst.UI_NORMAL if not empty or slot.showAsEmpty else hud.uiconst.UI_HIDDEN
        if slot.showAsEmpty and not hasattr(slot, '_ibis_icon'):
            slot.hint = hud.GetByLabel('UI/Inflight/' + labels[row])
            slot._ibis_icon = hud.Icon(parent=slot, icon=icons[row], align=hud.uiconst.TOPLEFT,
                                       pos=(20, 20, 24, 24), state=hud.uiconst.UI_DISABLED,
                                       ignoreSize=True, idx=0)
            slot._ibis_icon.opacity = 0.65
        if hasattr(slot, '_ibis_icon'):
            slot._ibis_icon.display = slot.showAsEmpty
    panel.arrange(show)


def preview(view, hud, ship_type):
    owner = view.owner
    if owner is None or (not PERSONAL and ship_type not in SHIPS):
        return
    counts = tuple(sum(1 for f in rack if owner.SlotExists(f)) for rack in RACKS)
    if ship_type not in SHIPS and max(counts) <= 8:
        return
    panel = getattr(view, '_ibis_panel', None)
    if panel is None:
        panel = view._ibis_panel = RackPanel(view, True, counts)
        for rack in RACKS:
            for flag in rack[:8]:
                panel.attach(flag, view.slots_by_flag[flag])
    panel.counts = counts
    for flag in enabled_flags(ship_type, counts if PERSONAL else None):
        controller = owner.GetControllerByFlag(flag)
        if controller is not None and not view.ShowsPassiveModules() and not controller.HasActivatibleEffect():
            controller = None
        if flag not in panel.slots:
            slot = hud.ModuleSlot(parent=panel.panel, flag_id=flag, tray=view)
            slot.SetShortcut('')
            view.slots_by_flag[flag] = slot
            panel.attach(flag, slot)
        panel.slots[flag].BindController(controller)


def regroup(original, service, fitting):
    if getattr(fitting, 'shipTypeID', None) not in SHIPS and not (PERSONAL and any(f in EXTRA or f == RIG_FLAGS[-1] for t, f, q in fitting.fitData)):
        return original(service, fitting)
    from copy import copy
    view = copy(fitting)
    view.fitData = [(t, native(f), qty) for t, f, qty in fitting.fitData]
    return original(service, view)


def unpack_fit(fitting, powers, counts, cargo):
    # Compact strings carry types and quantities, not absolute positions.
    cursors = [0] * len(powers)
    rows = []
    for t, flag, qty in fitting.fitData:
        power = sm.GetService('godma').GetPowerEffectForType(t)
        if power in powers and flag != cargo:
            rack = powers.index(power)
            index = cursors[rack]
            if index >= counts[rack]:
                raise ValueError('Too many modules in ship fitting')
            flag = (RACKS + (RIG_FLAGS,))[rack][index]
            cursors[rack] += 1
        rows.append((t, flag, qty))
    fitting.fitData = rows


class SimulationFlags(object):
    # Keep the HUD and structure rack constants native. Only GhostFittingSvc
    # reads these two private views for offline-all and load-matching-ammo.
    def __init__(self, source, limits):
        self.source = source
        for index, key in enumerate(KEYS):
            setattr(self, key + 'Flags', list(RACKS[index][:max(8, limits[index])]))

    def __getattr__(self, name):
        return getattr(self.source, name)


def install_simulation(ghost, snapshot, limits, enabled, rig_flags):
    # Both modules cache independent concatenations at import time.
    for target in (ghost.allModuleSlots, snapshot.allModuleSlots, ghost.allSlots):
        target.extend(f for f in enabled if f not in target)
    ghost.allSlots.extend(f for f in rig_flags if f not in ghost.allSlots)
    if enabled:
        ghost.invConst = SimulationFlags(ghost.invConst, limits)
        ghost.const = SimulationFlags(ghost.const, limits)


def install():
    from dogma import data
    from inventorycommon import const as flags
    from shipfitting import fittingStuff, hardpointUtil
    from eve.common.script.dogma.baseDogmaLocation import BaseDogmaLocation
    from eve.client.script.environment.invCache import invCacheContainer
    from eve.client.script.ui.shared.fitting.fittingController import ShipFittingController
    from eve.client.script.ui.shared.fitting.fittingSlotController import FittingSlotController
    from eve.client.script.ui.shared.fitting.baseSlot import FittingSlotBase
    from eve.client.script.ui.shared.fittingScreen import fittingCenter
    from eve.client.script.ui.shared.info.panels import panelFitting
    from eve.client.script.ui.shared.info.shipInfoPanels import panelFitting as shipInfo
    from eve.client.script.ui.shared.fittingScreen.baseFitting import FittingCont
    from eve.client.script.ui.inflight.shipHud.shipUI import ShipUI
    from hud.client.hudLayer import ShipHud
    from eve.client.script.ui.inflight.shipHud import slotsContainer
    from hud.client.moduleTray import moduleTray
    from hud.client.modulesCollectionOwner import ModulesCollectionOwner
    from eve.client.script.environment.fittingSvc import fittingSvc
    from eve.client.script.ui.shared.fittingScreen.slot import FittingSlot
    from eve.client.script.ui.shared.fittingScreen.serviceCont import FittingServiceSlot
    from eve.client.script.ui.shared.fittingScreen.fittingSlotController import ShipFittingSlotController

    if getattr(flags, '_ibis_slots', False):
        return
    ships = {}
    for key, values in REVERIE_DATA['ships'].items():
        type_id = int(key)
        counts = tuple(values[:3])
        if len(counts) != 3 or tuple(values[3:]) != (counts[0], counts[0]) or any(int(n) != n or not 0 <= n <= 24 for n in counts):
            raise ValueError('Invalid rack size')
        if any((data.get_type_attribute(type_id, attr) or 0) != n
               for attr, n in zip(ATTRS + (102, 101), values)):
            raise ValueError('Ship Fitting Customizer: client data mismatch %s' % key)
        ships[type_id] = counts
    rigs = {}
    for key, values in REVERIE_DATA.get('rigs', {}).items():
        type_id = int(key)
        count, capacity = values
        if not 0 <= count <= 9 or count != int(count) or capacity <= 0:
            raise ValueError('Invalid rig configuration')
        if any((data.get_type_attribute(type_id, attr) or 0) != n
               for attr, n in ((1137, count), (1154, count), (1132, capacity))):
            raise ValueError('Ship Fitting Customizer: rig data mismatch %s' % key)
        rigs[type_id] = (count, capacity)
    used = [v for k, v in vars(flags).items() if k.startswith('flag') and isinstance(v, (int, float))]
    if (PERSONAL or ships or rigs) and any(f in used or f in flags.fittingFlags or f in flags.structureFittingFlags for f in tuple(EXTRA) + RIG_FLAGS[8:]):
        raise ValueError('Inventory flag conflict')

    def no_hover_actions(original, slot):
        # Native preparation still closes stale buttons, then creates no hit targets.
        return []

    def fitting_actions(original, controller):
        options = original(controller)
        if not isinstance(controller, ShipFittingSlotController) or controller.IsSubsystemSlot():
            return options
        from menu import MenuLabel
        from inventoryrestrictions import can_be_unfitted
        # Native Unfit prioritizes the charge. Keep direct module removal and info.
        charged = controller.GetCharge()
        extra = []
        if charged:
            extra.append((MenuLabel('UI/Fitting/ShowChargeInfo'), controller.ShowChargeInfo))
        if (charged or not options) and can_be_unfitted(type_id=controller.GetModuleTypeID()):
            if not options:
                label = 'UI/Fitting/RemoveCharge' if charged else 'UI/Fitting/Unfit'
                extra.append((MenuLabel(label), controller.Unfit))
            if charged and not controller.IsRigSlot():
                extra.append((MenuLabel('UI/Fitting/UnfitModule'), controller.UnfitModule))
        return options + extra

    wrap(FittingSlot, 'GetUtilBtns', no_hover_actions)
    wrap(FittingServiceSlot, 'GetUtilBtns', no_hover_actions)
    wrap(FittingSlotController, 'TryGetUnfitOption', fitting_actions)
    if not PERSONAL and not ships and not rigs:
        return
    SHIPS.update(ships)
    RIGS.update(rigs)
    limits = [24, 24, 24] if PERSONAL else [max([counts[row] for counts in ships.values()] or [0]) for row in range(3)]
    enabled = tuple(f for row, rack in enumerate(RACKS) for f in rack[8:limits[row]])
    dogma = fittingStuff.dogmaConst
    powers = (dogma.effectHiPower, dogma.effectMedPower, dogma.effectLoPower)

    def parse(original, service, fittingString, name=None):
        fitting, truncated = original(service, fittingString, name)
        type_id = getattr(fitting, 'shipTypeID', None)
        if PERSONAL and type_id:
            import evetypes
            if evetypes.GetCategoryID(type_id) == 6:
                unpack_fit(fitting, powers + (dogma.effectRigSlot,), (24, 24, 24, 9), flags.flagCargo)
        elif type_id in RIGS:
            counts = SHIPS.get(type_id, (8, 8, 8)) + (RIGS[type_id][0],)
            unpack_fit(fitting, powers + (dogma.effectRigSlot,), counts, flags.flagCargo)
        elif type_id in SHIPS:
            unpack_fit(fitting, powers, SHIPS[type_id], flags.flagCargo)
        return fitting, truncated

    def high_modules(original, dogma_location, ship_id):
        if not dogma_location.SlotExists(ship_id, RACKS[0][8]):
            return original(dogma_location, ship_id)
        slots = hardpointUtil.get_all_slots_and_modules(dogma_location, ship_id)
        return dict((flag, value) for flag, value in slots.items() if flag in RACKS[0][:limits[0]])

    def power(original, slot):
        return powers[EXTRA[slot.flagID][0]] if slot.flagID in EXTRA else original(slot)

    def hint(original, slot, flagID):
        return KEYS[EXTRA[flagID][0]] if flagID in EXTRA else original(slot, flagID)

    def update_slots(original, controller):
        sync_controller(controller, enabled_flags(controller.GetTypeID(), live_counts(controller)))
        return original(controller)

    def ring(original, view, *args, **kwargs):
        result = original(view, *args, **kwargs)
        sync_ring(view, fittingCenter, enabled_flags(view.controller.GetTypeID(), live_counts(view.controller)))
        return result

    def draw(original, view, xstep, ystep, vgridrange, hgridrange, grid, myOrder, slotType=None):
        clear_panel(view)
        result = original(view, xstep, ystep, vgridrange, hgridrange, grid, myOrder, slotType)
        if slotType == 'shipslot':
            classic(view, slotsContainer)
            if getattr(view, '_ibis_panel', None) is not None:
                view._ibis_panel.order = list(myOrder or ())
        return result

    def swap(original, view, slotFlag1, slotFlag2):
        if slotFlag1 not in EXTRA and slotFlag2 not in EXTRA:
            return original(view, slotFlag1, slotFlag2)

    def tray(original, view, order):
        location = sm.GetService('clientDogmaIM').GetDogmaLocation()
        ship_type = getattr(location.dogmaItems.get(session.shipid), 'typeID', None)
        key = (ship_type, session.shipid) if PERSONAL else ship_type
        if getattr(view, '_rack_type', None) != key:
            clear_panel(view)
        view._rack_type = key
        result = original(view, order)
        preview(view, moduleTray, ship_type)
        if getattr(view, '_ibis_panel', None) is not None:
            view._ibis_panel.order = list(order or ())
        return result

    def tray_exists(original, owner, flag_id):
        if flag_id in EXTRA:
            location = sm.GetService('clientDogmaIM').GetDogmaLocation()
            return location.SlotExists(session.shipid, flag_id)
        return original(owner, flag_id)

    def refresh(original, slot, *args, **kwargs):
        result = original(slot, *args, **kwargs)
        fit_art(slot)
        return result

    def visibility(original, view, *args, **kwargs):
        result = original(view, *args, **kwargs)
        classic_visibility(view, slotsContainer)
        return result

    def tray_width(original, view, *args, **kwargs):
        # Keep the native tray width independent of the extra cells.
        if getattr(view, '_ibis_panel', None) is None:
            return original(view, *args, **kwargs)
        mapping = view.slots_by_flag
        view.slots_by_flag = dict((f, s) for f, s in mapping.items() if f not in EXTRA)
        try:
            return original(view, *args, **kwargs)
        finally:
            view.slots_by_flag = mapping

    def tray_visibility(original, view, *args, **kwargs):
        result = original(view, *args, **kwargs)
        panel = getattr(view, '_ibis_panel', None)
        if panel is not None:
            # The native tray animates its own width. The detached panel has
            # independent bounds and must not stay masked by that reveal.
            for slot in panel.slots.values():
                if slot in view._revealing:
                    view._revealing.remove(slot)
                    slot.SetRevealed(1.0)
            panel.arrange(view._dragging or view.ShowsEmptySlots())
        return result

    def close(original, view, *args, **kwargs):
        clear_panel(view)
        return original(view, *args, **kwargs)

    def legacy_info(original, view, turretSlotsUsed, launcherSlotsUsed):
        if view.typeID not in SHIPS:
            return original(view, turretSlotsUsed, launcherSlotsUsed)
        capacity = int(view.GetAttributeValue(ATTRS[0]) or 0)
        return panelFitting.GetFromClass(panelFitting.TurretAndLauncherSlotEntry,
            dict(sfcCounts=True, turretSlotsUsed=turretSlotsUsed, launcherSlotsUsed=launcherSlotsUsed,
                 turretSlotCount=capacity, launcherSlotCount=capacity))

    def ship_info(original, view, turretSlotsUsed, launcherSlotsUsed, parent, *args, **kwargs):
        if view.typeID not in SHIPS:
            return original(view, turretSlotsUsed, launcherSlotsUsed, parent, *args, **kwargs)
        capacity = int(view.GetAttributeValue(ATTRS[0]) or 0)
        align = args[0] if args else kwargs.get('align', shipInfo.Align.TOTOP)
        entry = shipInfo.ListEntryWeaponSlots(parent=parent, align=align, turretSlots=capacity,
            turretSlotsUsed=turretSlotsUsed, launcherSlots=capacity, launcherSlotsUsed=launcherSlotsUsed)
        counter(entry.turretBubbles, turretSlotsUsed, capacity, True)
        counter(entry.launcherBubbles, launcherSlotsUsed, capacity, True)
        return entry

    def fighters(original, host, *args, **kwargs):
        result = original(host, *args, **kwargs)
        for name in ('slotsContainer', 'moduleTray'):
            panel = getattr(getattr(host, name, None), '_ibis_panel', None)
            if panel is not None:
                panel.place()
        return result

    from eve.client.script.ui.shared.fittingScreen import ghostFittingSvc, fittingSnapshot
    rig_flags = []
    if PERSONAL or rigs:
        from eve.common.lib import appConst
        from eve.common.script.sys import eveCfg
        from inventorycommon import util as invUtil
        from shipfitting.fitting import Fitting
        from eve.client.script.dogma.clientDogmaLocation import DogmaLocation
        # Keep the native ship/structure layout tables on the original list.
        rig_flags = list(RIG_FLAGS) if PERSONAL else list(RIG_FLAGS[:max([3] + [v[0] for v in rigs.values()])])
        flags.rigSlotFlags = appConst.rigSlotFlags = rig_flags
        fittingStuff.POWER_TO_FLAG_DICT[dogma.effectRigSlot] = rig_flags
        for aggregate in (flags.shipFittingFlags, flags.fittingFlags):
            aggregate.extend(f for f in rig_flags if f not in aggregate)

        def fitted_rigs(original, service):
            result = original(service)
            ship = service.invCache.GetInventoryFromId(eveCfg.GetActiveShip(), locationID=session.stationid)
            for item in ship.List():
                if item.flagID == RIG_FLAGS[-1]:
                    result[item.flagID] = item.typeID
            return result

        def missing_skills(original, location):
            # The native skill-warning list excludes rigs via a range ending at 99.
            return [item_id for item_id in original(location)
                    if getattr(location.dogmaItems.get(item_id), 'flagID', None) != RIG_FLAGS[-1]]

        def is_rig(original, flagID):
            return flagID == RIG_FLAGS[-1] or original(flagID)

        def saved_rig(original, obj, flag):
            return flag == RIG_FLAGS[-1] or original(obj, flag)

        wrap(DogmaLocation, 'GetModulesLackingSkills', missing_skills)
        wrap(invUtil, 'IsRigFlag', is_rig)
        wrap(Fitting, '_IsRig', saved_rig)
        wrap(fittingSvc, 'GetFittedRigsByFlagID', fitted_rigs)

    install_simulation(ghostFittingSvc, fittingSnapshot, limits, enabled, rig_flags)
    from eve.client.script.ui.inflight.shipModuleButton.moduleButtonTooltip import ModuleButtonTooltip
    wrap(ModuleButtonTooltip, 'GetModuleShortcut', tooltip_shortcut)
    wrap(moduleTray.ModuleTray, 'GetSlotAtPosition', tray_position)
    wrap(slotsContainer.SlotsContainer, 'RefreshShortcuts', refresh_shortcuts)
    wrap(moduleTray.ModuleTray, 'RefreshShortcuts', refresh_shortcuts)
    wrap(ShipUI, 'DrawFighters', fighters)
    wrap(ShipHud, '_ConstructFighters', fighters)
    wrap(FittingCont, 'UpdateShipHardpoints', fitting_counts)
    wrap(panelFitting.PanelFitting, 'GetHardpointsEntry', legacy_info)
    wrap(panelFitting.TurretAndLauncherSlotEntry, 'Load', info_load)
    wrap(shipInfo.PanelFitting, 'GetHardpointsEntry', ship_info)
    wrap(FittingSlot, 'UpdateFitting', refresh)
    wrap(slotsContainer.SlotsContainer, 'Close', close)
    wrap(slotsContainer.SlotsContainer, 'CheckButtonVisibility', visibility)
    wrap(moduleTray.ModuleTray, 'Close', close)
    wrap(moduleTray.ModuleTray, '_WrapWidth', tray_width)
    wrap(moduleTray.ModuleTray, '_ApplyEmptySlotVisibility', tray_visibility)
    wrap(fittingSvc, 'GetFittingFromString', parse)
    wrap(fittingSvc, 'GetTypesByRack', regroup)
    wrap(BaseDogmaLocation, 'SlotExists', exists)
    wrap(invCacheContainer, 'ListHardware', inventory)
    wrap(fittingStuff, 'GetHardwareLayoutForShip', layout)
    wrap(fittingStuff, 'GetErrorInfoFromHardware', hardware)
    wrap(hardpointUtil, 'get_all_high_slots_and_modules', high_modules)
    wrap(FittingSlotController, 'GetPowerType', power)
    wrap(FittingSlotBase, 'GetSlotKey', hint)
    wrap(ShipFittingController, '_UpdateSlots', update_slots)
    wrap(fittingCenter.FittingCenter, 'AddSlots', ring)
    wrap(fittingCenter.FittingCenter, 'OnNewItem', ring)
    wrap(slotsContainer.SlotsContainer, 'InitDrawSlots', draw)
    wrap(slotsContainer.SlotsContainer, 'SwapSlots', swap)
    wrap(ModulesCollectionOwner, 'SlotExists', tray_exists)
    wrap(moduleTray.ModuleTray, '_LayoutSlots', tray)
    for aggregate in (flags.moduleSlotFlags, flags.shipFittingFlags, flags.fittingFlags):
        aggregate.extend(f for f in enabled if f not in aggregate)
    mapping = fittingStuff.POWER_TO_FLAG_DICT
    for row, effect in enumerate(powers):
        mapping[effect] = list(mapping[effect]) + list(RACKS[row][8:limits[row]])
    for row in list(panelFitting.FITTING_SLOT_INFO) + list(shipInfo.FITTING_SLOT_INFO):
        if (PERSONAL or rigs) and row['attributeID'] == 1154:
            row['flags'] = rig_flags
        if row['attributeID'] in ATTRS:
            rack = RACKS[ATTRS.index(row['attributeID'])]
            row['flags'] = list(row['flags']) + list(rack[8:limits[ATTRS.index(row['attributeID'])]])
    flags._ibis_slots = True

def start_slots():
    import log
    import blue
    for attempt in range(12):
        try:
            install()
            log.LogInfo('Ship Fitting Customizer 0.9.2 ready')
            return
        except Exception:
            if attempt in (0, 11):
                log.LogException('Ship Fitting Customizer 0.9.2 could not install')
            blue.pyos.synchro.SleepWallclock(1500)


if globals().get('REVERIE_MOD') == 'local-ibis-slot-sync':
    import uthread
    uthread.new(start_slots)
