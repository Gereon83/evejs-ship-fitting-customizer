# Reverie login provider for Classic 3724492, Python 2.7.
import json
import math

TITLE = 'Customize Ship Attributes'
TABS = ('Resources & Fitting', 'Defense & Resistances', 'Capacitor & Navigation',
        'Targeting & Electronic Warfare', 'Cargo, Drones & Fighters')


def request(ship, patch=None):
    service = sm.RemoteSvc('fighterMgr')
    raw = service.SfcShipAttributes(ship, json.dumps(patch) if patch is not None else '')
    result = json.loads(raw)
    if result.get('error') or result.get('id') != ship:
        raise ValueError(result.get('error') or 'Ship changed. Reopen the editor.')
    return result


def number(value):
    if value is None:
        return ''
    return ('%.8f' % value).rstrip('0').rstrip('.')


class Changes(object):
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.original = dict((r[0], number(r[5])) for r in snapshot['rows'])
        self.text = self.original.copy()
        self.clear_hidden = False

    def patch(self):
        data = dict((k, None) for k in self.snapshot.get("hidden", [])) if self.clear_hidden else {}
        for key, label, unit, tab, base, configured, effective in self.snapshot['rows']:
            text = self.text[key].strip()
            if text == self.original[key]:
                continue
            if not text:
                data[str(key)] = None
                continue
            try:
                value = float(text.replace(',', '.'))
                if math.isnan(value) or math.isinf(value):
                    raise ValueError()
            except ValueError:
                raise ValueError('Check the number for ' + label + '.')
            if key in (14, 13, 12, 1137):
                limit = 9 if key == 1137 else 24
                if not 0 <= value <= limit or int(value) != value:
                    raise ValueError('%s requires an integer from 0 to %d.' % (label, limit))
            data[str(key)] = value
        return data


def refresh_slots(wnd, profile, patch):
    keys = set(int(k) for k in patch if k in ('14', '13', '12', '1137'))
    if not keys or wnd.destroyed:
        return
    control = wnd.controller
    if control.IsSimulated() or control.GetItemID() != profile['id']:
        return
    ship = control.GetDogmaLocation().dogmaItems.get(profile['id'])
    if not ship or ship.typeID != profile['type']:
        return
    if 14 in keys:
        keys.update((101, 102))
    if 1137 in keys:
        keys.update((1154, 1132))
    for key in keys:
        ship.attributes[key].SetBaseValue(profile['slotBases'][str(key)])
    panel = wnd.FindChild('FittingContTrue')
    if panel and not panel.destroyed:
        panel.fittingCenter.OnNewItem()
    control._UpdateSlots()
    if panel and not panel.destroyed:
        panel.UpdateStats()


def bind_simulation(cls, task, active):
    # Only the current-ship import carries an inventory identity. Never
    # propagate these bases to a saved fitting or to global type data.
    current, load = cls.LoadCurrentShip, cls.LoadShip
    if getattr(current, '_sfc_attributes', False):
        return
    pending = {}

    def importing(self, *args, **kw):
        token = task()
        ship = active()
        try:
            if ship and (session.stationid or getattr(session, 'structureid', None)):
                try:
                    pending[token] = request(ship)
                except Exception:
                    pass
            return current(self, *args, **kw)
        finally:
            pending.pop(token, None)

    def loading(self, typeID, *args, **kw):
        ghost = load(self, typeID, *args, **kw)
        profile = pending.pop(task(), None)
        if (ghost is not None and profile and profile['type'] == typeID and
                profile['id'] == active() and ghost.itemID != active()):
            for key, value in profile.get('bases', {}).items():
                try:
                    ghost.attributes[int(key)].SetBaseValue(value)
                except (KeyError, AttributeError):
                    continue
        return ghost

    importing._sfc_attributes = True
    cls.LoadCurrentShip, cls.LoadShip = importing, loading


def install_attributes():
    import stackless
    import log
    from carbonui import const as ui
    from carbonui.primitives.container import Container
    from carbonui.control.button import Button
    from carbonui.control.window import Window
    from carbonui.control.scrollContainer import ScrollContainer
    from carbonui.control.singlelineedits.singleLineEditText import SingleLineEditText
    from eve.client.script.ui.control.eveLabel import EveLabelMedium, EveLabelMediumBold
    from eve.client.script.ui.shared.fittingScreen.fittingWnd import FittingWindow
    from eve.client.script.ui.shared.fittingScreen.ghostFittingSvc import GhostFittingSvc
    from eve.common.script.sys.eveCfg import GetActiveShip
    previous = FittingWindow.ApplyAttributes
    if getattr(previous, '_sfc_attributes', False):
        return

    def allowed(wnd):
        return (not wnd.destroyed and wnd.controller and not wnd.controller.IsSimulated()
                and (session.stationid or getattr(session, 'structureid', None))
                and wnd.controller.GetItemID() == GetActiveShip())

    def label(parent, text, left, bold=False):
        return (EveLabelMediumBold if bold else EveLabelMedium)(
            parent=parent, text=text, align=ui.CENTERLEFT, left=left, state=ui.UI_DISABLED)

    class ShipEditor(Window):
        __guid__ = 'form.SfcShipAttributes'
        default_windowID = 'SfcShipAttributes'
        default_width = 930
        default_height = 552
        default_minSize = (930, 430)

        def ApplyAttributes(self, attributes):
            Window.ApplyAttributes(self, attributes)
            self.SetCaption(TITLE)
            self.fitWindow = attributes.fitWindow
            self.model = Changes(attributes.profile)
            self.ship = self.model.snapshot['id']
            self.edits = {}
            self.busy = False
            body = self.sr.main
            top = Container(parent=body, align=ui.TOTOP, height=36)
            self.heading = label(top, '', 4, True)
            label(top, 'Ship #%s' % self.ship, 225)
            foot = Container(parent=body, align=ui.TOBOTTOM, height=42)
            Button(parent=foot, align=ui.CENTERLEFT, label='Reset All', func=self.reset_all)
            Button(parent=foot, align=ui.CENTERRIGHT, left=100, width=90, label='Cancel', func=self.cancel)
            Button(parent=foot, align=ui.CENTERRIGHT, width=90, label='Apply', func=self.apply_changes)
            status = Container(parent=body, align=ui.TOBOTTOM, height=32)
            self.status = label(status, 'Blank uses the original base. Effective values refresh after Apply.', 4)
            nav = Container(parent=body, align=ui.TOLEFT, width=220)
            for i, title in enumerate(TABS):
                row = Container(parent=nav, align=ui.TOTOP, height=38)
                Button(parent=row, align=ui.CENTERLEFT, width=212, label=title, func=self.select, args=(i,))
            columns = Container(parent=body, align=ui.TOTOP, height=28)
            for x, title in [(3,'Attribute'), (201,'Original'), (310,'Custom'), (438,'Effective')]:
                label(columns, title, x, True)
            self.listbox = ScrollContainer(parent=body, align=ui.TOALL)
            self.select(0)

        def remember(self):
            for k, edit in self.edits.items():
                self.model.text[k] = edit.GetValue()

        def select(self, tab, *args):
            self.remember()
            self.tab = tab
            self.heading.text = TABS[tab]
            self.edits = {}
            self.listbox.Flush()
            for k, title, unit, page, base, custom, effective in self.model.snapshot['rows']:
                if page != tab:
                    continue
                row = Container(parent=self.listbox, align=ui.TOTOP, height=35)
                label(row, title + (' (' + unit + ')' if unit else ''), 3)
                label(row, number(base), 201)
                edit = SingleLineEditText(parent=row, align=ui.CENTERLEFT, left=307, width=118, maxLength=24)
                edit.SetValue(self.model.text[k])
                self.edits[k] = edit
                label(row, number(effective), 438, True)
                Button(parent=row, align=ui.CENTERLEFT, left=548, label='Reset Attribute', func=self.reset_one, args=(k,))

        def reset_one(self, key, *args):
            self.edits[key].SetValue('')
            self.status.text = 'Reset pending. Apply to save or Cancel to discard.'

        def reset_all(self, *args):
            self.edits = {}
            self.model.clear_hidden = True
            for k in self.model.text:
                self.model.text[k] = ''
            self.select(self.tab)
            self.status.text = 'All five sections reset. Apply to save or Cancel to discard.'

        def cancel(self, *args):
            if not self.busy:
                self.Close()

        def apply_changes(self, *args):
            if self.busy:
                return
            self.busy = True
            try:
                if not allowed(self.fitWindow) or self.ship != GetActiveShip():
                    raise ValueError('Return to the docked ship and reopen the editor.')
                self.remember()
                patch = self.model.patch()
                saved = request(self.ship, patch or None)
                refresh_slots(self.fitWindow, saved, patch)
                if not self.destroyed:
                    self.edits = {}
                    self.model = Changes(saved)
                    self.select(self.tab)
                    self.status.text = 'Saved. Effective values updated.' if patch else 'Values refreshed.'
            except ValueError as error:
                self.status.text = str(error)
            except Exception:
                log.LogException('SFC attributes request failed')
                self.status.text = 'Could not verify the result. Reopen the editor.'
            finally:
                self.busy = False

    def launch(wnd, *args):
        if not allowed(wnd):
            return eve.Message('CustomNotify', {'notify': 'Select your active ship while docked. Exit simulation first.'})
        try:
            profile = request(GetActiveShip())
            if allowed(wnd) and profile['id'] == GetActiveShip():
                ShipEditor.CloseIfOpen()
                ShipEditor.Open(fitWindow=wnd, profile=profile)
        except ValueError as error:
            eve.Message('CustomNotify', {'notify': str(error)})
        except Exception:
            log.LogException('SFC attributes window failed')
            eve.Message('CustomNotify', {'notify': 'Could not open ship attributes.'})

    def attach(wnd, *args, **kw):
        result = previous(wnd, *args, **kw)
        try:
            Button(parent=wnd.header.extra_content, align=ui.CENTERRIGHT, label=TITLE,
                   func=launch, args=(wnd,))
        except Exception:
            log.LogException('SFC fitting header unavailable')
        return result

    menu = FittingWindow.GetMenu

    def with_editor(wnd, *args):
        return list(menu(wnd, *args) or []) + [(TITLE, launch, (wnd,))]

    bind_simulation(GhostFittingSvc, stackless.getcurrent, GetActiveShip)
    attach._sfc_attributes = True
    FittingWindow.ApplyAttributes = attach
    FittingWindow.GetMenu = with_editor


def start_attributes():
    import log
    import blue
    for attempt in range(12):
        try:
            install_attributes()
            log.LogInfo('Ship Fitting Customizer 0.9.2 attributes ready')
            return
        except Exception:
            if attempt in (0, 11):
                log.LogException('SFC attributes could not install')
            blue.pyos.synchro.SleepWallclock(1500)


if globals().get('REVERIE_MOD') == 'local-ibis-slot-sync':
    import uthread
    uthread.new(start_attributes)
