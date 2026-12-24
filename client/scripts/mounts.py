# Build 3724492. Only the local renderer's temporary module list is filtered.
SFC_HIGH_FLAGS = tuple(range(27, 35)) + (189,) + tuple(range(30000, 30015))


SFC_PREFIXES = ('locator_turret_', 'locator_launcher_', 'locator_xl_')


def sfc_assign(rows, groups, gaps, cap):
    # Group keys include the locator family. The fitting animation only sees
    # the last digit, so never reuse a slot number across families.
    rows = sorted(rows)
    plan = dict((r[1], None) for r in rows)
    rows = [r for r in rows if r[2] and r[3] in groups]
    if not rows:
        return plan

    def place(order, allowed):
        result = {}
        used = {}
        numbers = set()
        for high, item_id, radius, family in order:
            if len(used) >= cap:
                break
            choices = []
            for key in allowed[family]:
                number = key % 10
                if number in numbers:
                    continue
                clearance = min([gaps[tuple(sorted((key, other)))] - radius - size
                                 for other, size in used.items()] or [100000000])
                if clearance > 0:
                    choices.append((number == high, clearance, key))
            if choices:
                chosen = max(choices)[2]
                used[chosen] = radius
                numbers.add(chosen % 10)
                result[item_id] = chosen % 10
        return result

    best = place(rows, groups)
    limit = min(len(rows), cap, len(set(k % 10 for keys in groups.values() for k in keys)))
    if len(best) < limit:
        if len(set(r[2:] for r in rows)) == 1:
            # Exact for identical models. At most 8 authored numbers per family.
            from itertools import combinations
            radius, family = rows[0][2:]
            for size in range(min(limit, len(groups[family])), len(best), -1):
                subset = next((seq for seq in combinations(groups[family], size)
                               if all(gaps[pair] > 2 * radius for pair in combinations(seq, 2))), None)
                if subset:
                    best = place(rows, {family: subset})
                    break
        else:
            for order in (sorted(rows, key=lambda r: (len(groups[r[3]]), r[2])),
                          sorted(rows, key=lambda r: r[2])):
                alternative = place(order, groups)
                if len(alternative) > len(best):
                    best = alternative
    plan.update(best)
    return plan


def sfc_layout(hull, names=None):
    from itertools import combinations
    sides, distances = SFC_CLEARANCE[hull]
    keys = [key for key, count in sides]
    gaps = dict(zip(combinations(keys, 2), distances))
    groups = {}
    for key, count in sides:
        family, number = divmod(key, 10)
        base = SFC_PREFIXES[family] + str(number)
        if count and (names is None or sorted(n[len(base):] for n in names if n.startswith(base)) ==
                      list('abcdefghijklmnopqrstuvwxyz'[:count])):
            groups.setdefault(family, []).append(key)
    return groups, gaps


def sfc_select(hull, cap, entries, names=None):
    groups, gaps = sfc_layout(hull, names)
    rows = []
    for high, item_id, graphic in entries:
        family = SFC_FAMILY.get(graphic, 0)
        # The client uses turret sockets on hulls without launcher sockets.
        # Do not redirect XL models or partially loaded dedicated families.
        if family == 1 and not any(key // 10 == 1 for key, count in SFC_CLEARANCE[hull][0]):
            family = 0
        rows.append((high, item_id, SFC_RADII.get(graphic), family))
    return sfc_assign(rows, groups, gaps, cap)


def sfc_pair_key(number, prefix=SFC_PREFIXES[0]):
    return prefix, number


def sfc_pair_names(number, prefix=SFC_PREFIXES[0]):
    prefix, slot = sfc_pair_key(number, prefix)
    return tuple('%s%d%s' % (prefix, slot, side) for side in 'ab')


class SfcPendingPair(object):
    # Keep staged native nodes out of the active scene.
    def __init__(self, dna):
        self.dna = dna
        self.turretSets = []


def sfc_matrix(frame):
    return tuple(row + (float(i == 3),) for i, row in enumerate(frame))


def sfc_own_locator(loc, matrix):
    current = getattr(loc, 'transform', None)
    return current is not None and all(abs(current[i][j] - matrix[i][j]) < .0001
                                       for i in range(4) for j in range(4))


# Only these uniform loads passed the two-LOD test at all eight owner points.
SFC_ORTH_GRAPHICS = {10678: 11138, 570: 11137}


# The eight authored Rokh groups use 23 sockets, including third sides.
SFC_ROKH_NAMES = sorted('locator_turret_%d%s' % (n, side)
                        for n in range(1, 9) for side in ('ab' if n == 7 else 'abc'))


def sfc_trace(lines, hull='Orthrus'):
    # LogInfo is not persisted in Gamelogs. Keep the local trace independent
    # of the renderer and omit pilot, session and network identifiers. Phoenix logs module IDs.
    try:
        import blue
        import time
        path = blue.sysinfo.GetUserDocumentsDirectory() + '/EVE/logs/SFC-%s-%s.log' % (hull, '0818' if hull == 'Rokh' else '0815')
        stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ ', time.gmtime())
        with open(path, 'a') as stream:
            for line in lines:
                stream.write(stamp + 'SFC ' + hull + ' ' + line + '\n')
    except Exception:
        try:
            import log
            log.LogInfo('SFC %s trace unavailable: ' % hull + ' | '.join(lines))
        except Exception:
            pass


# AP1 uses isolated ships. Only a verified simultaneous mapping is usable.
SFC_NATIVE = {}
SFC_ORDER = tuple(range(1, 11))
SFC_SWAP = SFC_ORDER[:8] + (10, 9)


def sfc_locator(model, name, matrix):
    import trinity
    loc = trinity.EveLocator2()
    loc.name = name
    loc.transform = matrix
    model.locators.append(loc)
    if not sfc_own_locator(loc, matrix):
        raise ValueError('locator transform rejected')
    return loc


def sfc_node(dna, type_id, slot, faction, online, fit_one):
    pending = SfcPendingPair(dna)
    entry = fit_one(pending, type_id, slot, faction, online=online, count=1)
    if (not entry or len(pending.turretSets) != 1 or entry.GetTurretSet() is not pending.turretSets[0]
            or entry.turretTypeID != type_id):
        raise ValueError('unexpected model')
    return entry


# Build 3724492. Keep the three native pairs and exactly one trial pair.
# Only the XL socket names occur on the local cdn1_t1 skeleton.
SFC_PHOENIX_LIMIT = 24
SFC_PHOENIX_BONES = ((16, 17), (8, 5), (7, 6))
SFC_PHOENIX_LAYOUT = tuple(prefix + str(number) + side
                           for prefix, count in ((SFC_PREFIXES[2], 3), (SFC_PREFIXES[0], 8))
                           for number in range(1, count + 1) for side in 'ab')


def sfc_weapon_names(names):
    return tuple(name for name in names if name.startswith(SFC_PREFIXES))


# All eight local LOD meshes bind 29 bones. The six XL sockets are
# skeleton-only entries. Their ordinals are not mesh palette offsets.
SFC_PHOENIX_BINDINGS = 29


def sfc_phoenix_bound(model):
    positions = []
    for name in SFC_PHOENIX_LAYOUT[:6]:
        row = model.GetLocatorTransform(name)[3]
        pos = tuple(float(row[i]) for i in range(3))
        if (not all(abs(v) < float('inf') for v in pos)
                or any(max(abs(a-b) for a, b in zip(pos, p)) < .0001 for p in positions)):
            raise ValueError('invalid bound XL positions')
        positions.append(pos)
    return positions


def sfc_phoenix_observe(model, trace, phase):
    # Read only. No extra rebuild, scene attachment or changes to native sockets.
    try:
        raw = [loc.name for loc in model.locators]
        weapons = sfc_weapon_names(raw)
        other = [(i, name) for i, name in enumerate(raw) if not name.startswith(SFC_PREFIXES)]
        trace.append('probe=%s raw=%d weapons=%d exact=%d layout=%d other=%s nodes=%s' % (
            phase, len(raw), len(weapons), tuple(raw) == SFC_PHOENIX_LAYOUT,
            weapons == SFC_PHOENIX_LAYOUT, other[:32],
            [(node.slotNumber, node.locatorName) for node in model.turretSets]))
        if phase != 'after':
            return
        poses = []
        for name in SFC_PHOENIX_LAYOUT[:6]:
            try:
                matrix = model.GetLocatorTransform(name)
                poses.append(tuple(round(float(matrix[3][i]), 3) for i in range(3)))
            except Exception as error:
                poses.append(type(error).__name__)
        trace.append('probe=bound xl1ab/2ab/3ab=%s' % poses)
    except Exception as error:
        trace.append('probe=%s unavailable=%s' % (phase, type(error).__name__))


def sfc_rack_limits(hull):
    if hull == 'Rokh':
        return (8, 3)
    return (3, 4) if hull == 'Phoenix' else SFC_BATCH[hull][1:3]


def sfc_batch_frames(hull):
    if hull == 'Rokh':
        return SFC_ROKH
    base, _, _, _, _, changes = SFC_BATCH[hull]
    points = SFC_BATCH_POINTS[base]
    frames = []
    for i, point in enumerate(points):
        data = changes.get(i, point)
        position = tuple(v/1000. for v in data[:3])
        x, y, z = normal = tuple(v/100000. for v in data[3:])
        length = (x*x+y*y)**.5
        across = (y/length, -x/length, 0.) if length > .000001 else (1., 0., 0.)
        a, b, c = across
        forward = (b*z, -a*z, a*y-b*x)
        frames.append((across, normal, forward, position))
    return tuple(zip(frames[::2], frames[1::2]))


def sfc_rack(hull):
    return hull in ('Phoenix', 'Chimera', 'Rokh') or hull in SFC_BATCH


def sfc_read_order(model, order, trace, label, prefixes=None):
    if len(model.turretSets) != len(order):
        raise ValueError('unexpected turret count')
    names = [loc.name for loc in model.locators]
    batch = SFC_BATCH.get((getattr(model, 'dna', '') or '').lower().split(':')[0])
    phoenix = (0 < len(order) <= 3 and prefixes == (SFC_PREFIXES[2],) * len(order)
               and tuple(order) == SFC_ORDER[:len(order)]
               and (getattr(model, 'dna', '') or '').lower().split(':')[0] == 'cdn1_t1')
    if batch and not sfc_batch_ready(model.dna.lower().split(':')[0], model, (), set(names)):
        return False
    if phoenix:
        # Snapshot and validation must use exactly the same weapon projection.
        # Keep raw list offsets for the independent list-index readback.
        layout = sfc_weapon_names(names)
        try:
            bones = int(model.GetBoneCount())
        except Exception:
            bones = None
        trace.append('%s model=%s state=%s' % (label, id(model),
                     'unbound' if bones == 0 else 'bound' if bones == SFC_PHOENIX_BINDINGS else 'unknown'))
        trace.append('%s raw=%d weapons=%d layout=%d bones=%s' % (
            label, len(names), len(layout), layout == SFC_PHOENIX_LAYOUT, bones))
    seen = set()
    readings = []
    source = 'locator'
    for index, number in enumerate(order):
        node = model.turretSets[index]
        prefix = SFC_PREFIXES[0] if prefixes is None else prefixes[index]
        if (node.locatorName, node.slotNumber) != sfc_pair_key(number, prefix):
            raise ValueError('unexpected slot')
        pair = sfc_pair_names(number, prefix)
        if any(names.count(name) != 1 for name in pair):
            raise ValueError('missing or duplicate locator')
        wanted = [names.index(name) for name in pair]
        actual = [model.GetTurretLocatorIndex(index, side) for side in (0, 1)]
        if phoenix:
            trace.append('%s slot=%d rawWanted=%s read=%s rawNames=%s' % (
                label, number, wanted, actual, [names[i] if 0 <= i < len(names) else '?' for i in actual]))
        if (phoenix and index == 0 and layout == SFC_PHOENIX_LAYOUT
                and names[:6] == list(SFC_PHOENIX_LAYOUT[:6])
                and sorted(actual) == sorted(SFC_PHOENIX_BONES[0])):
            source = 'GR2'
        if source == 'GR2':
            wanted = SFC_PHOENIX_BONES[index]
        # Some ships bind only a subset of the native locators to bones.
        # Accept a second index space only with the exact palette and live poses.
        if batch and sorted(wanted) != sorted(actual):
            expected = batch[4][number-1]
            if (min(expected) >= 0 and sorted(actual) == sorted(expected)
                    and model.GetBoneCount() == batch[3]):
                positions = [tuple(model.GetLocatorTransform(key)[3][:3]) for key in pair]
                if positions[0] != positions[1] and all(abs(v)<float('inf') for p in positions for v in p):
                    wanted = expected
        match = sorted(wanted) == sorted(actual)
        if match:
            seen.update(actual)
        if (label.startswith('AP2 attached ') or label == 'Chimera native') and match:
            readings.append('%d wanted=%s got=%s' % (number, ','.join(map(str, wanted)), ','.join(map(str, actual))))
        elif number >= 9 or not match or len(order) == 1 or phoenix:
            if source == 'GR2':
                got = [pair[wanted.index(i)] if i in wanted else '?' for i in actual]
            else:
                got = [names[i] if 0 <= i < len(names) else '?' for i in actual]
            readings.append('set%d=%d wanted=%s got=%s names=%s' % (
                index + 1, number, ','.join(map(str, wanted)), ','.join(map(str, actual)), ','.join(got)))
    if phoenix:
        # Read all pairs before rejecting, so a failed check is diagnosable.
        if source == 'GR2':
            if bones != SFC_PHOENIX_BINDINGS:
                trace.append('reject unexpected Phoenix binding count=%s' % bones)
                return False
            try:
                sfc_phoenix_bound(model)
            except Exception as error:
                trace.append('reject bound XL poses=' + type(error).__name__)
                return False
        readings.insert(0, 'source=' + source)
    trace.append('%s pairs=%d uniqueMatched=%d %s' % (label, len(order), len(seen), ' '.join(readings)))
    return len(seen) == len(order) * 2


def sfc_check_pairs(model, count, trace, order=None):
    order = order or tuple(range(1, count + 1))
    if len(order) != count or set(order) != set(range(1, count + 1)):
        raise ValueError('invalid order')
    model.RebuildTurretPositions()
    if not sfc_read_order(model, order, trace, 'live'):
        raise ValueError('remapped pair')


def sfc_frames_valid(model, rows):
    return len(model.locators) == len(rows) and all(
        loc.name == name and sfc_own_locator(loc, matrix)
        for loc, (name, matrix) in zip(model.locators, rows))


def sfc_native_probe(model, type_id, faction, fit_one, trace):
    import trinity
    import time
    key = (model.dna, type_id)
    if key in SFC_NATIVE:
        return SFC_NATIVE[key]
    # An incomplete or re-entrant test never selects the secondary path.
    SFC_NATIVE[key] = None
    start = time.time()
    rows = [(loc.name, tuple(tuple(loc.transform[i][j] for j in range(4))
                             for i in range(4))) for loc in model.locators]
    rows.extend(zip(sfc_pair_names(10), map(sfc_matrix, SFC_ORTHRUS[3])))
    passed = {}
    for case, order in (('solo9', (9,)), ('solo10', (10,)), ('all', SFC_ORDER), ('swap', SFC_SWAP)):
        ship = trinity.EveShip2()
        for name, matrix in rows:
            sfc_locator(ship, name, matrix)
        entries = [sfc_node(model.dna, type_id, n, faction, True, fit_one) for n in order]
        for entry in entries:
            ship.turretSets.append(entry.GetTurretSet())
        checks = []
        for step in (1, 2):
            ship.RebuildTurretPositions()
            label = 'AP1 type=%s case=%s rebuild=%d' % (type_id, case, step)
            if not sfc_frames_valid(ship, rows):
                raise ValueError('probe transforms changed')
            checks.append(sfc_read_order(ship, order, trace, label + ' matrices=ok'))
        passed[case] = all(checks)
    if passed['solo9']:
        SFC_NATIVE[key] = SFC_ORDER if passed['all'] else SFC_SWAP if passed['swap'] else ()
    trace.append('AP1 type=%s decision=%s ms=%d' % (
        type_id, 'stop' if not passed['solo9'] else 'native' if SFC_NATIVE[key] else 'separate',
        (time.time() - start) * 1000))
    return SFC_NATIVE[key]


def sfc_native_tenth(model, type_id, online, faction, fit_one, order, trace):
    # Stage the last node off-ship. Restore the same ninth object on failure.
    ninth = model.turretSets[8]
    size = len(model.locators)
    try:
        entry = sfc_node(model.dna, type_id, 10, faction, online, fit_one)
        for name, frame in zip(sfc_pair_names(10), SFC_ORTHRUS[3]):
            sfc_locator(model, name, sfc_matrix(frame))
        if order == SFC_SWAP:
            del model.turretSets[8:]
        model.turretSets.append(entry.GetTurretSet())
        if order == SFC_SWAP:
            model.turretSets.append(ninth)
        sfc_check_pairs(model, 10, trace, order)
        for number in (9, 10):
            for name, frame in zip(sfc_pair_names(number), SFC_ORTHRUS[number - 7]):
                loc = next(p for p in model.locators if p.name == name)
                if not sfc_own_locator(loc, sfc_matrix(frame)):
                    raise ValueError('live transform changed')
        return entry
    except Exception:
        del model.turretSets[8:]
        model.turretSets.append(ninth)
        while len(model.locators) > size:
            model.locators.remove(model.locators[-1])
        sfc_check_pairs(model, 9, trace)
        raise


# Only the current fitting scene and the player's space model may own a
# secondary ship. Keep the attachment out of Dogma and out of the ballpark.
SFC_EXTRA = {}


class SfcAttachment(object):
    # Keep one set of lifecycle hooks per parent, irrespective of module count.
    def __init__(self, model, ship, scene, owner, space, entries, hull):
        self.ship = ship
        self.scene = scene
        self.owner = owner
        self.space = space
        self.entries = entries
        self.by_id = dict(entries)
        self.parent_token = id(model)
        self.parents = tuple(model.turretSets)
        self.hull = hull

    def log(self, lines):
        sfc_trace(lines, self.hull)

    def current(self, model):
        if len(model.turretSets) != len(self.parents) or len(self.ship.turretSets) != len(self.entries):
            return False
        if any(a is not b for a, b in zip(model.turretSets, self.parents)):
            return False
        for i, (item_id, entry) in enumerate(self.entries):
            if self.ship.turretSets[i] is not entry.GetTurretSet():
                return False
            if self.space and self.owner.modules.get(item_id) is not entry:
                return False
        return True


def sfc_drop(model, reason):
    state = SFC_EXTRA.pop(id(model), None)
    if state is None:
        return
    for part in state.sections:
        sfc_detach(part, reason)


def sfc_detach(state, reason):
    partner, scene, owner, space = state.ship, state.scene, state.owner, state.space
    try:
        partner.display = False
        while partner in scene.objects:
            scene.objects.remove(partner)
    except Exception as error:
        state.log(['AP2 scene already released or unavailable=' + type(error).__name__])
    try:
        if isinstance(owner, SfcHangarOwner):
            for item_id, entry in state.entries:
                if owner.result.get(item_id) is entry:
                    del owner.result[item_id]
        if space:
            while partner in owner.additionalModels:
                owner.additionalModels.remove(partner)
            for item_id, entry in state.entries:
                if owner.modules.get(item_id) is entry:
                    del owner.modules[item_id]
                if entry in owner.turrets:
                    owner.turrets.remove(entry)
    except Exception as error:
        state.log(['AP2 owner already released or unavailable=' + type(error).__name__])
    try:
        partner.translationCurve = None
        partner.rotationCurve = None
        del partner.turretSets[:]
        state.log(['AP2 detached reason=' + reason])
        if sfc_rack(state.hull):
            state.log(['cleanup model=%s extra=%s scene=%s module=%s present=%d sets=%d' %
                       (state.parent_token, id(partner), id(scene), ','.join(str(k) for k, entry in state.entries),
                        partner in scene.objects, len(partner.turretSets))])
    except Exception as error:
        state.log(['AP2 cleanup error=' + type(error).__name__])


def sfc_phoenix_scene(model, root, trace, phase):
    # Read back all objects in the live scene, independently of the plan.
    scene, owner = root.scene, root.owner
    live = owner.spaceMgr.GetScene() if root.space else owner.scene
    children = [part.ship for part in root.sections]
    targets = [model] + children
    counts = [sum(obj == target for obj in scene.objects) for target in targets]
    groups = [len(target.turretSets) for target in targets]
    n = len(root.by_id)
    expected = [len(root.parents)] + [min(8, n - i) for i in range(0, n, 8)]
    active = (live is scene and owner.model is model and not getattr(owner, 'destroyed', False)
              and (not root.space or all(sum(obj == child for obj in owner.additionalModels) == 1
                                         for child in children)))
    trace.append('sceneCheck=%s model=%s extra=%s scene=%s active=%d objects=%d parent=%d child=%d sets=%s total=%d' %
                 (phase, id(model), ','.join(str(id(child)) for child in children), id(scene), active,
                  sum(counts), counts[0], sum(counts[1:]), '+'.join(map(str, groups)), sum(groups)))
    if not active or counts != [1] * len(targets) or groups != expected:
        trace.append('reject scene membership=%s expectedSets=%s' % (counts, expected))
        return False
    return True


def sfc_follow(parent, child):
    # Let Trinity evaluate both objects on the same curves every frame.
    for attr in ('translationCurve', 'rotationCurve'):
        curve = getattr(parent, attr, None)
        if getattr(child, attr, None) is not curve:
            setattr(child, attr, curve)
        if getattr(child, attr, None) is not curve:
            raise ValueError('curve mismatch')
    if hasattr(parent, 'scaling') and hasattr(child, 'scaling'):
        if tuple(child.scaling) != tuple(parent.scaling):
            child.scaling = parent.scaling
    child.display = parent.display


def sfc_watch(model, root):
    scene, owner, space = root.scene, root.owner, root.space
    parent_order = SFC_ORDER[:len(root.parents)]
    try:
        import blue
        tick = 0
        while SFC_EXTRA.get(id(model)) is root:
            blue.pyos.synchro.SleepWallclock(250)
            if SFC_EXTRA.get(id(model)) is not root:
                return
            if (getattr(owner, 'destroyed', False) or owner.model is not model
                    or (space and (not owner.fitted or owner.spaceMgr.GetScene() is not scene))
                    or (not space and owner.scene is not scene) or model not in scene.objects):
                sfc_drop(model, 'owner-change')
                return
            tick += 1
            verify = tick in (2, 6) or not tick % 8
            detail = []
            for part in root.sections:
                partner = part.ship
                if (partner not in scene.objects or (space and partner not in owner.additionalModels)
                        or not part.current(model)):
                    sfc_drop(model, 'owner-change')
                    return
                sfc_follow(model, partner)
                if not verify:
                    continue
                if sfc_rack(root.hull):
                    detail.append(partner.name)
                if (not sfc_frames_valid(partner, part.rows) or not sfc_read_order(
                        partner, SFC_ORDER[:len(part.entries)], detail, 'AP2 delayed', part.prefixes)):
                    root.log(detail)
                    sfc_drop(model, 'invalid-pair')
                    return
                world = 'unavailable'
                if hasattr(model, 'worldTransform') and hasattr(partner, 'worldTransform'):
                    a, b = model.worldTransform, partner.worldTransform
                    delta = max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4))
                    world = '%.6g' % delta
                    if not delta <= .001:
                        root.log([partner.name + ' AP2 worldDelta=' + world])
                        sfc_drop(model, 'world-mismatch')
                        return
                if tick in (2, 6, 24):
                    detail.append('AP2 ms=%d curves=shared worldDelta=%s visible=%s display=%d' % (
                        tick * 250, world, ','.join(str(getattr(node, 'visibleCount', '?')) for node in partner.turretSets), bool(partner.display)))
            if not verify:
                continue
            if root.hull == 'Chimera' and not sfc_chimera_current(model):
                sfc_drop(model, 'changed-native-frame')
                return
            if not sfc_read_order(model, parent_order, detail, 'AP2 parent', root.parent_prefixes):
                root.log(detail)
                sfc_drop(model, 'invalid-pair')
                return
            if sfc_rack(root.hull) and not sfc_phoenix_scene(model, root, detail, 'delayed'):
                root.log(detail)
                sfc_drop(model, 'scene-mismatch')
                return
            if tick in (2, 6, 24):
                root.log(detail)
    except Exception as error:
        if SFC_EXTRA.get(id(model)) is root:
            sfc_drop(model, type(error).__name__)


def sfc_stage(model, modules, frames, hull, faction, fit_one, trace, owner, scene, space,
              prefixes, parent_count, parent_prefixes, start, positions):
    import trinity
    ship = trinity.EveShip2()
    if len(ship.locators) or len(ship.turretSets):
        raise ValueError('nonempty secondary')
    ship.name = 'SFC-' + hull + '-extra-' + str(start // 8 + 1)
    ship.display = False
    rows, entries = [], []
    order = SFC_ORDER[:len(modules)]
    parent_order = SFC_ORDER[:parent_count]
    if sfc_rack(hull):
        trace.append('created model=%s extra=%s object=%s module=%s stations=%d-%d prefix=%s' %
                     (id(model), id(ship), 'ABC'[start // 8], modules[0][1], modules[0][0], modules[-1][0], prefixes[0]))
    for local, (number, item_id, type_id, online) in enumerate(modules, 1):
        if number != parent_count + start + local:
            raise ValueError('noncontiguous group')
        for name, frame in zip(sfc_pair_names(local, prefixes[local - 1]), frames[local - 1]):
            matrix = sfc_matrix(frame)
            sfc_locator(ship, name, matrix)
            rows.append((name, matrix))
        entry = sfc_node(model.dna, type_id, local, faction, online, fit_one)
        node = entry.GetTurretSet()
        if (any(node is other for other in model.turretSets)
                or any(node is other for other in ship.turretSets)
                or getattr(node, 'firingEffect', None) is None):
            raise ValueError('invalid secondary node')
        if sfc_rack(hull):
            profile = sfc_phoenix_profile(type_id) if hull != 'Chimera' else SFC_PHOENIX_MODELS[type_id]
            family, size, graphic_prefix = profile[2:]
            source, target = node.locatorName, prefixes[local - 1]
            if len(modules) == 1:
                trace.append('trial module=%s family=%s size=%d slot=%d sourcePrefix=%s targetPrefix=%s effect=1' %
                             (item_id, family, size, node.slotNumber, source, target))
            if source != SFC_PREFIXES[graphic_prefix] or target != SFC_PREFIXES[0]:
                raise ValueError('unexpected %s socket family' % hull)
            # Only retarget the private launcher node, before its first rebuild.
            # Keep the original module, graphic, firing effect and both frames.
            if family == 'M' and source == SFC_PREFIXES[1]:
                node.locatorName = target
            if node.locatorName != target:
                raise ValueError('%s socket prefix not applied' % hull)
        ship.turretSets.append(node)
        entries.append((item_id, entry))
    if hull in ('Rokh', 'Phoenix', 'Chimera'):
        trace.append('local groups=%s types=%s online=%s' % (
            [m[0] for m in modules], [m[2] for m in modules], [int(m[3]) for m in modules]))
    for step in (1, 2):
        ship.RebuildTurretPositions()
        if (not sfc_frames_valid(ship, rows) or
                not sfc_read_order(ship, order, trace, 'AP2 local rebuild=%d' % step, prefixes)):
            raise ValueError('invalid local pair')
    # Preserve the check for every stage, retain detailed parent data only on failure.
    check = [] if sfc_rack(hull) else trace
    if not sfc_read_order(model, parent_order, check, 'AP2 parent', parent_prefixes):
        if check is not trace:
            trace.extend(check)
        raise ValueError('parent changed')
    for name, matrix in rows:
        if any(all(abs(pos[i] - matrix[3][i]) < .0001 for i in range(3)) for pos in positions):
            raise ValueError('coincident secondary')
        positions.append(matrix[3])
    state = SfcAttachment(model, ship, scene, owner, space, entries, hull)
    state.rows, state.prefixes, state.parent_prefixes = rows, prefixes, parent_prefixes
    return state


def sfc_secondary(model, modules, frames, hull, faction, fit_one, trace, caller, owner, prefixes=None):
    # Stage all batches privately. One failed batch invalidates the whole attachment.
    import uthread
    space = caller == '_FitHardpoints'
    if caller not in ('UpdateHardpoints', '_FitHardpoints', 'hangar') or getattr(owner, 'model', None) is not model:
        trace.append('AP2 skip no matching scene owner')
        return
    scene = owner.spaceMgr.GetScene() if space else owner.scene
    if (scene is None or model not in scene.objects or getattr(owner, 'destroyed', False)
            or (space and not hasattr(owner, 'additionalModels'))):
        trace.append('AP2 skip inactive scene')
        return
    parent_count = SFC_BATCH[hull][1] if hull in SFC_BATCH else {'Chimera': 6, 'Phoenix': 3, 'Rokh': 8, 'Orthrus': 9}[hull]
    parent_prefixes = (SFC_PREFIXES[2],) * 3 if hull == 'Phoenix' or (hull in SFC_BATCH and parent_count == 3) else None
    if prefixes is None:
        prefixes = (SFC_PREFIXES[0],) * len(modules)
    if (not modules or len(modules) > len(frames) or len(model.turretSets) != parent_count
            or len(prefixes) != len(modules) or len(set(row[1] for row in modules)) != len(modules)):
        raise ValueError('invalid secondary plan')
    positions = [loc.transform[3] for loc in model.locators if loc.name.startswith(SFC_PREFIXES)]
    parents = tuple(model.turretSets)
    parts = []
    for start in range(0, len(modules), 8):
        batch = slice(start, start + 8)
        part = sfc_stage(model, modules[batch], frames[batch], hull, faction, fit_one, trace,
                         owner, scene, space, prefixes[batch], parent_count, parent_prefixes, start, positions)
        parts.append(part)
    root = parts[0]
    root.sections = parts
    root.by_id = dict(pair for part in parts for pair in part.entries)
    if len(set(id(entry.GetTurretSet()) for entry in root.by_id.values())) != len(modules):
        raise ValueError('duplicate secondary node')
    if hull == 'Chimera' and not sfc_chimera_current(model):
        raise ValueError('changed native frames before attachment')
    if sfc_rack(hull):
        if len(set(id(part.ship) for part in parts)) != len(parts):
            raise ValueError('duplicate secondary model')
        # Loading a turret may yield. Recheck ownership before touching the scene.
        current_scene = owner.spaceMgr.GetScene() if space else owner.scene
        if (id(model) in SFC_EXTRA or owner.model is not model or current_scene is not scene
                or tuple(model.turretSets) != parents
                or model not in scene.objects or getattr(owner, 'destroyed', False)):
            trace.append('skip replaced %s before attachment' % hull)
            return
    SFC_EXTRA[id(model)] = root
    try:
        for part in parts:
            ship = part.ship
            sfc_follow(model, ship)
            if caller == 'hangar':
                # ClearScene removes the last scene object. Keep the original ordering intact.
                scene.objects.insert(0, ship)
            else:
                scene.objects.append(ship)
            if space:
                owner.additionalModels.append(ship)
            if (ship not in scene.objects or not sfc_read_order(ship, SFC_ORDER[:len(part.entries)],
                    trace, 'AP2 attached ' + ship.name if sfc_rack(hull) else 'AP2 attached', part.prefixes) or not sfc_frames_valid(ship, part.rows)):
                raise ValueError('attachment failed')
        if sfc_rack(hull) and not sfc_phoenix_scene(model, root, trace, 'attached'):
            raise ValueError('invalid %s scene' % hull)
        uthread.new(sfc_watch, model, root)
        if SFC_EXTRA.get(id(model)) is not root:
            raise ValueError('attachment lost')
        trace.append('AP2 scene=%s type=%d groups=%d+%s online=%d effect=1' % (
            'space' if space else 'hangar' if caller == 'hangar' else 'fitting', modules[0][2], parent_count,
            '+'.join(str(len(part.entries)) for part in parts), modules[0][3]))
        return root.by_id
    except Exception:
        sfc_drop(model, 'attach-error')
        raise


def sfc_tenth(model, item_id, type_id, online, faction, fit_one, trace, caller, owner):
    order = sfc_native_probe(model, type_id, faction, fit_one, trace)
    if order is None:
        trace.append('AP1 inconclusive, keeping nine')
        return
    if order:
        trace.append('AP1 live order=%s' % ('normal' if order == SFC_ORDER else 'swap'))
        return sfc_native_tenth(model, type_id, online, faction, fit_one, order, trace)
    attached = sfc_secondary(model, [(10, item_id, type_id, online)], SFC_ORTHRUS[3:],
                             'Orthrus', faction, fit_one, trace, caller, owner)
    if attached:
        return attached[item_id]


def sfc_snapshot(model):
    try:
        names = sfc_weapon_names(loc.name for loc in model.locators)
        slots = [str(node.slotNumber) for node in model.turretSets]
        summary = 'locators=%d names=%s sets=%d slots=%s' % (
            len(names), ','.join(names), len(slots), ','.join(slots))
        if len(slots) == 10:
            try:
                indices = [model.GetTurretLocatorIndex(slots.index('10'), side) for side in (0, 1)]
                pair = [model.locators[i].name if 0 <= i < len(model.locators) else '?' for i in indices]
                summary += ' pair10=%s indices10=%s' % (','.join(pair), ','.join(map(str, indices)))
            except Exception:
                summary += ' pair10=unavailable'
        return summary
    except Exception as error:
        return 'readback=' + type(error).__name__


def sfc_orth_plan(rows, plan, extra, type_id):
    # The family encoding in the native planner cannot represent group 10.
    # Keep its first six decisions and assign literal numbers to the surplus.
    if (type_id not in SFC_ORTH_GRAPHICS
            or sorted(n for n in plan.values() if n is not None) != list(range(1, 7))
            or any(graphic != SFC_ORTH_GRAPHICS[type_id] for high, item_id, graphic in rows)):
        return
    surplus = [item_id for high, item_id, graphic in sorted(rows) if plan[item_id] is None]
    extra.update((item_id, i + 7) for i, item_id in enumerate(surplus[:4]))


def sfc_orth_fit(model, faction, result, modules, fit_one, log, trace, caller, owner):
    # Only remove our transforms after the client rebuilt the six stock sets.
    trace.append('native returned=%d %s' % (len(result), sfc_snapshot(model)))
    custom = {}
    for number, pair in enumerate(SFC_ORTHRUS, 7):
        custom.update(zip(sfc_pair_names(number), map(sfc_matrix, pair)))
    old = []
    for loc in model.locators:
        if loc.name in custom:
            if not sfc_own_locator(loc, custom[loc.name]):
                if loc.name in sfc_pair_names(10):
                    trace.append('skip group=10 occupied=' + loc.name)
                    modules = [row for row in modules if row[0] != 10]
                    continue
                trace.append('stop occupied=' + loc.name)
                log.LogInfo('SFC Orthrus occupied name: %s' % loc.name)
                return
            old.append(loc)
    for loc in old:
        model.locators.remove(loc)
    if not modules or len(result) != 6 or len(model.turretSets) != 6:
        trace.append('stop no extras or incomplete native sets')
        return
    actual = sorted(loc.name for loc in model.locators
                    if loc.name.startswith(SFC_PREFIXES) and loc.name not in sfc_pair_names(10))
    if actual != sorted(name for n in range(1, 7) for name in sfc_pair_names(n)):
        trace.append('stop unexpected native locators')
        return
    sfc_check_pairs(model, 6, trace)
    for number, item_id, type_id, online in modules:
        if number != len(model.turretSets) + 1:
            break
        trace.append('attempt group=%d type=%d online=%d' % (number, type_id, bool(online)))
        if number == 10:
            try:
                entry = sfc_tenth(model, item_id, type_id, online, faction, fit_one, trace, caller, owner)
                if entry is not None:
                    result[item_id] = entry
            except Exception as error:
                trace.append('reject group=10 error=%s %s' % (type(error).__name__, sfc_snapshot(model)))
            break
        size = len(model.locators)
        try:
            stage = 'locator'
            for name in sfc_pair_names(number):
                sfc_locator(model, name, custom[name])
                trace.append('appended=%s total=%d' % (name, len(model.locators)))
            stage = 'FitTurret'
            entry = fit_one(model, type_id, number, faction, online=online, count=1)
            if entry is None:
                raise ValueError('missing turret set')
            stage = 'rebuild/index'
            sfc_check_pairs(model, number, trace)
            result[item_id] = entry
            try:
                node = entry.GetTurretSet()
                trace.append('mapped group=%d slot=%s attached=%d effect=%d' %
                             (number, node.slotNumber, node is model.turretSets[number - 1],
                              getattr(node, 'firingEffect', None) is not None))
            except Exception:
                trace.append('object readback unavailable')
        except Exception as error:
            log.LogInfo('SFC Orthrus rejected group=%d reason=%s' % (number, error))
            trace.append('reject group=%d stage=%s error=%s %s' %
                         (number, stage, type(error).__name__, sfc_snapshot(model)))
            del model.turretSets[number - 1:]
            while len(model.locators) > size:
                model.locators.remove(model.locators[-1])
            sfc_check_pairs(model, number - 1, trace)
            break


# Group 54 uses standard_t1 and its own beam, with no charge-size attribute.
# Keep these tools out of the weapon catalogue shared with Chimera.
SFC_PHOENIX_MINERS = {483: (54, 11146, 'D', 0, 0), 482: (54, 11273, 'D', 0, 0)}


def sfc_phoenix_profile(type_id):
    return SFC_PHOENIX_MINERS.get(type_id) or SFC_PHOENIX_MODELS.get(type_id)


def sfc_phoenix_plan(items, names, extra, evetypes, batch=None):
    limit, size = sfc_rack_limits(batch or 'Phoenix')
    prefix = SFC_PREFIXES[2 if limit == 3 else 0]
    if batch == 'Rokh':
        capacity = limit + len(SFC_ROKH)
    else:
        capacity = SFC_PHOENIX_LIMIT if batch is None else limit + len(SFC_BATCH_POINTS[SFC_BATCH[batch][0]]) // 2
    # Allocate across both families once. A graphic prefix is not a module size.
    plan = dict((item.itemID, None) for item in items)
    rows, omitted = [], []
    for item in items:
        high = SFC_HIGH_FLAGS.index(item.flagID) + 1
        profile = sfc_phoenix_profile(item.typeID)
        if not profile or profile[:2] != (item.groupID, evetypes.GetGraphicID(item.typeID)):
            omitted.append((high, item.typeID, 'unverified'))
            continue
        if batch and profile[3] > size:
            omitted.append((high, item.typeID, 'size'))
            continue
        rows.append((profile[3] != 4, high, item.itemID, item.typeID, profile))
    native = 0
    for number in range(1, limit + 1):
        if not all(name in names for name in sfc_pair_names(number, prefix)):
            break
        native += 1
    assigned = []
    for small, high, item_id, kind, profile in sorted(rows):
        number = len(assigned) + 1
        if number <= native:
            plan[item_id] = number
        elif not small or native < limit or number > capacity:
            omitted.append((high, kind, 'missing-native' if native < limit else 'XL-limit' if not small else 'capacity'))
            continue
        elif extra is not None:
            extra[item_id] = number
        assigned.append((high, item_id, profile[2], profile[3], number))
    if extra is not None:
        extra.update(input=assigned, omitted=omitted)
        if batch:
            extra.update(batch=batch)
        else:
            extra.update(phoenix=True)
    return plan


class SfcHangarOwner(object):
    # The behaviour fits the model before HangarView.AddModelToScene.
    def __init__(self, view, behaviour, result):
        self.view = view
        self.behaviour = behaviour
        self.result = result

    @property
    def model(self):
        if self.view.shipBehaviour is self.behaviour and self.behaviour.turretSets is self.result:
            return self.view.activeShipModel

    @property
    def scene(self):
        return self.view.activeHangarScene


def sfc_hangar(model, behaviour, result, modules, faction, fit_one, prefixes, hull='Phoenix'):
    frames = SFC_CHIMERA[6:] if hull == 'Chimera' else SFC_PHOENIX
    if hull == 'Rokh' or hull in SFC_BATCH:
        frames = sfc_batch_frames(hull)
    import blue
    trace = []
    try:
        trace.append('hangar model=%s module=%s' % (id(model), modules[0][1]))
        view = sm.GetService('viewState').GetView('hangar')
        owner = SfcHangarOwner(view, behaviour, result)
        for unused in range(40):
            blue.pyos.synchro.SleepWallclock(125)
            if behaviour.turretSets is not result or view.shipBehaviour is not behaviour:
                trace.append('hangar skipped: superseded before attachment')
                return
            if owner.model is model and owner.scene and model in owner.scene.objects:
                attached = sfc_secondary(model, modules, frames, hull, faction,
                                         fit_one, trace, 'hangar', owner, prefixes)
                if attached:
                    result.update(attached)
                return
        trace.append('hangar inactive after 5s')
    except Exception as error:
        trace.append('hangar unavailable=' + type(error).__name__)
        if isinstance(error, ValueError):
            trace.append('reject %s hangar reason=%s' % (hull, error))
    finally:
        sfc_trace(trace, hull)


def sfc_phoenix_fit(model, faction, result, modules, fit_one, trace, caller, owner, hull='Phoenix'):
    limit, size = sfc_rack_limits(hull)
    frames = SFC_PHOENIX if hull == 'Phoenix' else sfc_batch_frames(hull)
    prefix = SFC_PREFIXES[2 if limit == 3 else 0]
    # Bind small modules to the same authored animated sockets as XL modules.
    # Change only the temporary renderer nodes. Never copy a native transform.
    nodes = list(model.turretSets)
    trace.append('nativeModules=%s trialModules=%s' % (list(result), [m[1] for m in modules]))
    if hull == 'Phoenix':
        sfc_phoenix_observe(model, trace, 'before')
    if len(nodes) != len(result) or len(nodes) > limit:
        raise ValueError('unexpected primary count')
    order = SFC_ORDER[:len(nodes)]
    for i, node in enumerate(nodes):
        if node.slotNumber != i + 1 or not any(e.GetTurretSet() is node for e in result.values()):
            raise ValueError('unknown primary')
        if node.locatorName != prefix:
            node.locatorName = prefix
    if not nodes:
        return
    model.RebuildTurretPositions()
    if hull == 'Phoenix':
        sfc_phoenix_observe(model, trace, 'after')
    if not sfc_read_order(model, order, trace, 'native', (prefix,) * len(nodes)):
        trace.append('skip primary pair mismatch')
        return
    if not modules:
        return
    if (len(nodes) != limit or len(modules) > len(frames) or modules[0][0] != limit+1
            or any(row[1] in result or sfc_phoenix_profile(row[2])[3] > min(size, 3) for row in modules)):
        raise ValueError('invalid rack assignment')
    # Each AP2 model owns up to eight generic pairs. The graphic's preferred
    # prefix is not a placement contract (0810: launcher 1a/b read as 0,0).
    prefixes = (SFC_PREFIXES[0],) * len(modules)
    if caller == 'FitTurrets' and hasattr(owner, 'turretSets'):
        import uthread
        trace.append('hangar waiting for active model')
        uthread.new(sfc_hangar, model, owner, result, modules, faction, fit_one, prefixes, hull)
        return
    attached = sfc_secondary(model, modules, frames, hull, faction, fit_one,
                             trace, caller, owner, prefixes)
    if attached:
        result.update(attached)


def sfc_chimera_plan(items, extra, evetypes):
    plan = dict((item.itemID, None) for item in items)
    rows, omitted = [], []
    for item in items:
        high = SFC_HIGH_FLAGS.index(item.flagID) + 1
        profile = SFC_PHOENIX_MODELS.get(item.typeID)
        if not profile or profile[:2] != (item.groupID, evetypes.GetGraphicID(item.typeID)):
            return None  # Keep the previous mapping for tools such as miners.
        if profile[3] not in (1, 2, 3):
            omitted.append((high, item.typeID, 'size'))
            continue
        rows.append((high, item.itemID, profile[2], profile[3]))
    assigned = []
    for number, row in enumerate(sorted(rows), 1):
        if number > len(SFC_CHIMERA):
            omitted.append((row[0], row[1], 'capacity'))
            continue
        if number <= 6:
            plan[row[1]] = number
        elif extra is not None:
            extra[row[1]] = number
        assigned.append(row + (number,))
    if extra is not None:
        extra.update(chimera=True, input=assigned, omitted=omitted)
    return plan


def sfc_chimera_current(model):
    seen = set()
    for loc in model.locators:
        frame = SFC_CHIMERA_NATIVE.get(loc.name)
        if frame is not None:
            if loc.name in seen or not sfc_own_locator(loc, frame):
                return False
            seen.add(loc.name)
    return len(seen) == len(SFC_CHIMERA_NATIVE)


def sfc_chimera_fit(model, faction, result, modules, fit_one, trace, caller, owner):
    import trinity
    nodes = list(model.turretSets)
    if not nodes:
        return
    if (len(nodes) != len(result) or len(nodes) > 6 or (modules and len(nodes) != 6)
            or any(row[1] in result or SFC_PHOENIX_MODELS[row[2]][3] > 3 for row in modules)):
        raise ValueError('invalid Chimera assignment')
    replacements = []
    # SOF has 17 sockets including the 8c branch. The first six pairs have
    # axes of length 11.09. Never scale the shared hull or change an origin.
    for i, loc in enumerate(model.locators):
        frame = SFC_CHIMERA_NATIVE.get(loc.name)
        if frame is None:
            continue
        if not all(abs(loc.transform[3][j] - frame[3][j]) < .01 for j in range(3)):
            raise ValueError('changed anchor ' + loc.name)
        if not sfc_own_locator(loc, frame):
            copy = trinity.EveLocator2()
            copy.name = loc.name
            copy.transform = frame
            replacements.append((i, loc, copy))
    previous = [node.locatorName for node in nodes]
    try:
        for i, old, copy in replacements:
            model.locators[i] = copy
        if not sfc_chimera_current(model):
            raise ValueError('unexpected native frames')
        trace.append('native model=%s anchors=12 prepared=%d modules=%s' %
                     (id(model), len(replacements), sorted(result)))
        for i, node in enumerate(nodes, 1):
            entry, = [e for e in result.values() if e.GetTurretSet() is node]
            profile = SFC_PHOENIX_MODELS[entry.turretTypeID]
            if (node.slotNumber != i or profile[3] > 3 or node.locatorName not in
                    (SFC_PREFIXES[0], SFC_PREFIXES[profile[4]])):
                raise ValueError('unexpected native weapon')
            if node.locatorName != SFC_PREFIXES[0]:
                node.locatorName = SFC_PREFIXES[0]
        model.RebuildTurretPositions()
        if not sfc_read_order(model, SFC_ORDER[:len(nodes)], trace, 'Chimera native'):
            raise ValueError('invalid Chimera native pair')
    except Exception:
        for i, old, copy in replacements:
            if model.locators[i] is copy:
                model.locators[i] = old
        for node, prefix in zip(nodes, previous):
            if node.locatorName != prefix:
                node.locatorName = prefix
        model.RebuildTurretPositions()
        raise
    if not modules:
        return
    prefixes = (SFC_PREFIXES[0],) * len(modules)
    if caller == 'FitTurrets' and hasattr(owner, 'turretSets'):
        import uthread
        trace.append('hangar waiting for active model')
        uthread.new(sfc_hangar, model, owner, result, modules, faction, fit_one, prefixes, 'Chimera')
        return
    attached = sfc_secondary(model, modules, SFC_CHIMERA[6:], 'Chimera', faction, fit_one,
                             trace, caller, owner, prefixes)
    if attached:
        result.update(attached)


def sfc_batch_ready(hull, model, items, names):
    _, count, _, palette, _, _ = SFC_BATCH[hull]
    prefix = SFC_PREFIXES[2 if count == 3 else 0]
    if any(key not in names for i in range(1, count+1) for key in sfc_pair_names(i, prefix)):
        return False
    # Keep the generic planner for effects outside the verified common pool.
    if any(not sfc_phoenix_profile(item.typeID) for item in items):
        return False
    # Preserve a native dedicated missile rack if it can handle the load.
    if (items and any(k//10 == 1 for k,n in SFC_CLEARANCE[hull][0])
            and len(items) <= sum(k//10 == 1 for k,n in SFC_CLEARANCE[hull][0])
            and all((sfc_phoenix_profile(i.typeID) or (None,))[-1] == 1 for i in items)):
        return False
    if hull not in ('cc3_t1', 'tgb01_t1'):
        return True
    # These hulls have coincident SOF placeholders. Never render on them
    # without distinct named sockets on the initialized ship skeleton.
    try:
        if model.GetBoneCount() != palette:
            return False
        positions = []
        reserved = [p[3] for pair in sfc_batch_frames(hull) for p in pair]
        for loc in model.locators:
            if loc.name.startswith(prefix):
                row = model.GetLocatorTransform(loc.name)[3]
                point = tuple(float(row[j]) for j in range(3))
                if not all(abs(v)<float('inf') for v in point):
                    return False
                if any(sum((a-b)**2 for a,b in zip(point,p)) < 1 for p in positions+reserved):
                    return False
                positions.append(point)
        return len(positions) == sum(name.startswith(prefix) for name in names) == (14 if hull == 'cc3_t1' else 24)
    except Exception:
        return False


def sfc_plan(ship_id, model, extra=None):
    from eve.common.script.sys import eveCfg
    from inventorycommon import const as flags
    import evetypes
    if ship_id is None or ship_id != eveCfg.GetActiveShip():
        return
    location = sm.GetService('clientDogmaIM').GetDogmaLocation()
    if not location.IsItemLoaded(ship_id):
        return
    ship = location.GetDogmaItem(ship_id)
    profile = SFC_MODELS.get(ship.typeID)
    if not profile:
        return
    hull, cap = profile
    if (getattr(model, 'dna', '') or '').lower().split(':')[0] != hull:
        return
    names = set(loc.name for loc in model.locators if loc.name.startswith(SFC_PREFIXES))
    if hull in SFC_BATCH:
        items = [item for item in ship.GetFittedItems().itervalues()
                 if item.groupID in flags.turretModuleGroups and item.flagID in SFC_HIGH_FLAGS]
        if sfc_batch_ready(hull, model, items, names):
            return sfc_phoenix_plan(items, names, extra, evetypes, hull)
    if ship.typeID == 23915 and hull == 'cca1_t1' and all(key in names for key in SFC_CHIMERA_NATIVE):
        items = [item for item in ship.GetFittedItems().itervalues()
                 if item.groupID in flags.turretModuleGroups and item.flagID in SFC_HIGH_FLAGS]
        plan = sfc_chimera_plan(items, extra, evetypes)
        if plan is not None:
            return plan
    rokh = ship.typeID == 24688 and hull == 'cb3_t1'
    if rokh and sorted(loc.name for loc in model.locators if loc.name.startswith(SFC_PREFIXES)) != SFC_ROKH_NAMES:
        rokh = False
    if rokh or (ship.typeID == 19726 and hull == 'cdn1_t1'):
        items = [item for item in ship.GetFittedItems().itervalues()
                 if item.groupID in flags.turretModuleGroups and item.flagID in SFC_HIGH_FLAGS]
        return sfc_phoenix_plan(items, names, extra, evetypes, 'Rokh' if rokh else None)
    if not names:
        return
    orth = ship.typeID == 33818 and hull == 'morc1_t1'
    if orth:
        # Do not mistake turret_10a for a third suffix of turret_1.
        names.difference_update(sfc_pair_names(10))
    rows = []
    types = set()
    for item in ship.GetFittedItems().itervalues():
        if item.groupID not in flags.turretModuleGroups or item.flagID not in SFC_HIGH_FLAGS:
            continue
        if orth:
            types.add(item.typeID)
        graphic = evetypes.GetGraphicID(item.typeID)
        rows.append((SFC_HIGH_FLAGS.index(item.flagID) + 1, item.itemID, graphic))
    plan = sfc_select(hull, cap, rows, names)
    if orth and extra is not None:
        extra['orth'] = True
        if len(types) == 1:
            sfc_orth_plan(rows, plan, extra, next(iter(types)))
        extra['input'] = [(high, graphic, plan[item_id] or extra.get(item_id))
                          for high, item_id, graphic in sorted(rows)]
    return plan


def install_visual_mounts():
    import stackless
    import log
    from eve.client.script.environment.model.turretSet import TurretSet
    from eve.client.script.environment.effects.turrets import StandardWeapon
    from eve.client.script.ui.shared.fitting.shipSceneContainer import ShipSceneContainer
    fit = TurretSet.FitTurrets
    prefetch = TurretSet.PrefetchGraphicsForModules
    deploy = ShipSceneContainer.PlayDeploymentAnimation
    setup = StandardWeapon.SetupTurrets
    if getattr(fit, '_sfc_visual', False):
        return
    contexts = {}
    sequence = [0]
    previous_phoenix = [None]

    def mapping(ship_id, model, extra=None):
        try:
            return sfc_plan(ship_id, model, extra) or {}
        except Exception:
            log.LogException('SFC visual mounts: using native mapping')
            return {}

    def fit_model(shipID, model, shipFaction=None):
        task = stackless.getcurrent()
        stack = contexts.setdefault(task, [])
        trace = []
        frame = [shipID, model, None, None, trace]
        run = None
        caller = 'unknown'
        result = None
        owner = None
        sfc_drop(model, "refit")
        hull = {'morc1_t1': 'Orthrus', 'cb3_t1': 'Rokh', 'cdn1_t1': 'Phoenix', 'cca1_t1': 'Chimera'}.get(
            (getattr(model, 'dna', '') or '').lower().split(':')[0])
        dna = (getattr(model, 'dna', '') or '').lower().split(':')[0]
        if dna in SFC_BATCH:
            hull = dna
        if hull:
            sequence[0] += 1
            run = sequence[0]
            try:
                import sys
                caller = sys._getframe(1).f_code.co_name
                if caller in ('UpdateHardpoints', '_FitHardpoints', 'FitTurrets'):
                    owner = sys._getframe(1).f_locals.get('self')
            except Exception:
                caller = 'unknown'
            trace.append('run=%d hook=FitTurrets caller=%s' % (run, caller))
            if hull == 'Phoenix':
                trace.append('model=%s sameModelToken=%d' % (id(model), previous_phoenix[0] == id(model)))
                previous_phoenix[0] = id(model)
        stack.append(frame)
        try:
            result = fit(shipID, model, shipFaction)
            if frame[3] is not None:
                try:
                    if hull in ('Phoenix', 'Rokh') or hull in SFC_BATCH:
                        sfc_phoenix_fit(model, shipFaction, result, frame[3], TurretSet.FitTurret, trace, caller, owner, hull)
                    elif hull == 'Chimera':
                        sfc_chimera_fit(model, shipFaction, result, frame[3], TurretSet.FitTurret, trace, caller, owner)
                    else:
                        sfc_orth_fit(model, shipFaction, result, frame[3], TurretSet.FitTurret, log, trace, caller, owner)
                except Exception as error:
                    trace.append('stop native check or fit error=' + type(error).__name__)
                    if sfc_rack(hull) and isinstance(error, ValueError):
                        trace.append('reject %s caller=%s reason=%s' % (hull, caller, error))
                    log.LogInfo('SFC %s unavailable: %s' % (hull, error))
            if frame[2] is not None:
                try:
                    nodes = [entry.GetTurretSet() for entry in result.values() if entry is not None]
                    labels = sorted('%s%d' % (node.locatorName, node.slotNumber)
                                    for node in nodes if node is not None)
                    log.LogInfo('SFC mounts hull=%s fitted=%d sets=%d groups=%s' %
                                (model.dna.split(':')[0], frame[2], len(labels), ','.join(labels)))
                except Exception:
                    log.LogException('SFC visual diagnostics unavailable')
            return result
        finally:
            if run is not None:
                if sfc_rack(hull) and frame[2] is None and not result and not any('skip' in line for line in trace):
                    trace.append('planned=0 sets=%d total=%d' % (len(model.turretSets), len(model.turretSets)))
                trace.append('run=%d final %s' % (run, sfc_snapshot(model)))
                sfc_trace(trace, hull)
            stack.pop()
            if not stack:
                del contexts[task]

    def prepare(modules):
        # FitTurrets has loaded Dogma and built a fresh local list at this point.
        # Preserve module ID, type, online state and instance count, including
        # for grouped guns. Never replace GetFittedItems or the flag converter.
        stack = contexts.get(stackless.getcurrent())
        if stack and modules:
            extra = {}
            ship_id, model = stack[-1][:2]
            plan = mapping(ship_id, model, extra)
            rack = extra.get('batch') or extra.get('phoenix') or extra.get('chimera')
            custom = extra.get('orth') or rack
            if stack[-1][4] and not custom:
                stack[-1][4].append('skip no active custom plan modules=%d' % len(modules))
            if rack:
                base = sfc_rack_limits(extra['batch'])[0] if extra.get('batch') else 6 if extra.get('chimera') else 3
                mapping_rows = []
                for high, item_id, family, size, number in extra['input']:
                    section = 'N' if number <= base else 'ABC'[(number - base - 1) // 8]
                    local = number if number <= base else (number - base - 1) % 8 + 1
                    mapping_rows.append('%d/%s/%s%d/%d/%s%d' % (high, item_id, family, size, number, section, local))
                stack[-1][4].append('planned=%d high/module/familySize/station/objectLocal=%s omitted=%s' %
                                     (len(mapping_rows), ' '.join(mapping_rows), extra['omitted']))
            elif custom:
                stack[-1][4].append('dogma high/graphic/group=%s types=%s' %
                                     (extra['input'], [row[1] for row in modules]))
            if rack and (len(plan) != len(modules)
                    or len(set(m[0] for m in extra['input'])) != len(extra['input'])
                    or len(set(row[0] for row in modules)) != len(modules)
                    or any(row[0] not in plan for row in modules)):
                stack[-1][4].append('skip stale module list')
                modules[:] = []
            if plan and modules and all(entry[0] in plan for entry in modules):
                stack[-1][2] = len(modules)
                if custom:
                    stack[-1][3] = sorted((extra[row[0]], row[0], row[1], row[3])
                                          for row in modules if row[0] in extra)
                    stack[-1][4].append('native=%d extra=%s' %
                                         (sum(n is not None for n in plan.values()),
                                          [row[0] for row in stack[-1][3]]))
                modules[:] = [[row[0], row[1], plan[row[0]], row[3], row[4]]
                              for row in modules if plan[row[0]] is not None]
        return prefetch(modules)

    def deployment(view, slot, dogmaItem):
        if not view.destroyed and getattr(dogmaItem, 'flagID', None) in SFC_HIGH_FLAGS:
            extra = {}
            scene = view.GetSceneShip()
            plan = mapping(view.controller.itemID, scene, extra)
            if dogmaItem.itemID in extra:
                plan[dogmaItem.itemID] = extra[dogmaItem.itemID]
            if dogmaItem.itemID in plan:
                slot = plan[dogmaItem.itemID]
                if slot is None:
                    return
                if (extra.get('batch') and slot > sfc_rack_limits(extra['batch'])[0]) or (extra.get('orth') and slot in (9, 10)) or (extra.get('phoenix') and slot > 3) or (extra.get('chimera') and slot > 6):
                    secondary = SFC_EXTRA.get(id(scene))
                    entry = secondary.by_id.get(dogmaItem.itemID) if secondary else None
                    if entry:
                        node = entry.GetTurretSet()
                    elif extra.get('orth'):
                        node = next((n for n in scene.turretSets
                                     if (n.locatorName, n.slotNumber) == sfc_pair_key(slot)), None)
                    else:
                        return
                    if node is not None:
                        if dogmaItem.IsOnline():
                            node.EnterStateIdle()
                        else:
                            node.EnterStateDeactive()
                    return
        return deploy(view, slot, dogmaItem)

    def setup_visible(effect):
        # Do not ask the FX sequencer to retry an intentionally absent model.
        ball = effect.GetEffectShipBall()
        if ball is not None and getattr(ball, 'fitted', False) and effect.moduleID not in (getattr(ball, 'modules', None) or {}):
            plan = mapping(getattr(ball, 'id', None), getattr(ball, 'model', None))
            if effect.moduleID in plan and plan[effect.moduleID] is None:
                return False
        return setup(effect)

    fit_model._sfc_visual = True
    TurretSet.FitTurrets = staticmethod(fit_model)
    TurretSet.PrefetchGraphicsForModules = staticmethod(prepare)
    ShipSceneContainer.PlayDeploymentAnimation = deployment
    StandardWeapon.SetupTurrets = setup_visible
    for hull in ('Orthrus', 'Rokh', 'Phoenix', 'Chimera'):
        sfc_trace(['version=%s hooks=installed' % ('0.8.18' if hull == 'Rokh' else '0.8.15')], hull)
    log.LogInfo('Ship Fitting Customizer: visual mount limits enabled')


def start_visual_mounts():
    import log
    try:
        install_visual_mounts()
    except Exception:
        for hull in ('Orthrus', 'Rokh', 'Phoenix', 'Chimera'):
            sfc_trace(['version=%s hooks=failed' % ('0.8.18' if hull == 'Rokh' else '0.8.15')], hull)
        log.LogException('Ship Fitting Customizer: visual mounts unavailable')


# Owner marks, projected locally by test/batch_geometry.py.
SFC_BATCH_POINTS = {
    'ab1_t1': (
    (87366,46099,313763,99725,7417,-17),
    (-87366,46099,313763,-99725,7417,-17),
    (87473,46151,275398,99825,5831,942),
    (-87473,46151,275398,-99825,5831,942),
    (115469,26754,-87938,99351,11376,0),
    (-115469,26754,-87938,-99351,11376,0),
    (115465,26789,-128234,99351,11376,0),
    (-115465,26789,-128234,-99351,11376,0),
    (116191,15788,-987,99977,-2164,0),
    (-116191,15788,-987,-99977,-2164,0),
    (116107,15816,-47671,99906,-4339,0),
    (-116107,15816,-47671,-99906,-4339,0),
    (88783,3229,352729,100000,0,0),
    (-88783,3229,352729,-100000,0,0),
    (88783,3239,313734,100000,0,0),
    (-88783,3239,313734,-100000,0,0),
    ),
    'ab2_t1': (
    (-81605,49313,233145,-12212,99248,-806),
    (-86235,15211,235914,-11372,-99346,1065),
    (-81014,50631,319732,-12900,99119,-2990),
    (-89497,17633,334408,-11742,-99229,3977),
    (-81033,50110,291083,-12190,99236,-1911),
    (-88950,16591,302819,-11749,-99285,2097),
    (-81051,49616,262407,-12192,99251,-798),
    (-86702,15600,267290,-11372,-99346,1065),
    (77835,49743,233205,12192,99251,-798),
    (79596,14471,235576,11498,-99331,1115),
    (78348,49911,261941,12192,99251,-798),
    (79260,14775,266801,11372,-99346,1065),
    (78802,50885,319815,12900,99119,-2990),
    (80382,16396,329544,11545,-99245,4152),
    (78850,50336,290627,12190,99236,-1911),
    (78335,15274,298103,11370,-99332,1951),
    ),
    'ab3_t1': (
    (127563,-7678,55359,99979,-2060,-2),
    (-128544,-7698,55359,-99979,-2061,-2),
    (127615,-5081,-773,99979,-2049,-2),
    (-128596,-5101,-773,-99979,-2049,-2),
    (127612,-5138,-115041,99979,-2033,-2),
    (-128593,-5158,-115041,-99979,-2033,-2),
    (127610,-5617,273878,99978,-2098,-2),
    (-128591,-5638,273878,-99978,-2098,-2),
    (127608,-5645,219331,99978,-2087,-2),
    (-128589,-5665,219331,-99978,-2088,-2),
    (127606,-5673,163396,99978,-2079,-2),
    (-128587,-5693,163396,-99978,-2079,-2),
    (127605,-5699,110962,99979,-2068,-2),
    (-128586,-5720,110962,-99979,-2068,-2),
    (127600,-5785,-57547,99979,-2038,-2),
    (-128581,-5805,-57547,-99979,-2038,-2),
    ),
    'adn1_t1': (
    (151717,297324,302781,98240,18398,3233),
    (-151721,297325,302781,-98240,18398,3233),
    (154160,297501,205498,98550,16873,1792),
    (-154164,297501,205498,-98550,16873,1792),
    (137938,295481,581923,97544,21109,6297),
    (-137942,295482,581924,-97544,21109,6297),
    (142140,295422,517032,97544,21109,6297),
    (-142144,295423,517032,-97544,21109,6297),
    (148584,295380,403569,98015,19049,5487),
    (-148589,295381,403569,-98015,19049,5487),
    (150124,295446,354986,98002,19733,2504),
    (-150129,295447,354986,-98002,19733,2504),
    (155314,295915,120705,98702,16036,917),
    (-155319,295916,120705,-98702,16036,917),
    (155970,294293,55663,98598,16666,794),
    (-155974,294293,55663,-98598,16666,794),
    (156233,294503,-9484,98820,15275,-1113),
    (-156237,294504,-9484,-98820,15275,-1113),
    (155467,294797,-78425,98911,14714,256),
    (-155471,294797,-78425,-98911,14714,256),
    (156133,291332,-136477,98911,14714,256),
    (-156137,291333,-136477,-98911,14714,256),
    (156503,289689,-192801,98843,15165,74),
    (-156507,289690,-192801,-98843,15165,74),
    (152181,-334048,-638042,99948,-6,-3216),
    (-152185,-334048,-638042,-99948,-6,-3216),
    (150212,-334441,-699239,99948,-6,-3216),
    (-150216,-334441,-699239,-99948,-6,-3216),
    (157969,-370535,-340198,100000,0,0),
    (-157974,-370535,-340198,-100000,0,0),
    (154143,-373731,-576988,99948,-6,-3216),
    (-154147,-373731,-576988,-99948,-6,-3216),
    (155568,-386152,-532675,99948,0,-3210),
    (-155572,-386152,-532675,-99948,0,-3210),
    (157969,-392485,-376711,100000,0,0),
    (-157974,-392485,-376711,-100000,0,0),
    (156929,-400385,-490280,99948,0,-3210),
    (-156934,-400385,-490280,-99948,0,-3210),
    (157969,-410812,-411428,100000,0,0),
    (-157974,-410812,-411428,-100000,0,0),
    (157969,-412809,-448004,100000,0,0),
    (-157974,-412809,-448004,-100000,0,0),
    ),
    'angb1_t1': (
    (-38973,54992,270195,0,97762,21036),
    (-39772,-84675,-76975,0,-99653,-8329),
    (-39275,48209,301718,0,97762,21036),
    (-40366,-87083,-48167,0,-99653,-8329),
    (-38844,41834,331342,0,97762,21036),
    (-40269,-89777,-15936,0,-99653,-8329),
    (-39036,35281,359046,0,95556,29479),
    (-40829,-93102,23837,0,-99653,-8329),
    (39319,48040,302503,0,97762,21036),
    (37751,-87238,-46313,0,-99653,-8329),
    (40833,54814,271021,0,97762,21036),
    (39023,-84715,-76494,0,-99653,-8329),
    (40544,41662,332141,0,97762,21036),
    (37851,-90161,-11338,0,-99653,-8329),
    (40486,35035,359846,0,95556,29479),
    (38638,-93314,26373,0,-99653,-8329),
    ),
    'cb1_t1': (
    (59990,-57442,24776,0,-100000,0),
    (298517,87116,13960,-260,100000,-107),
    (-176989,-18458,10582,376,-99999,43),
    (-405241,138753,-33289,-16632,98607,-92),
    (39163,-57442,3678,0,-100000,0),
    (90041,52107,-37513,0,100000,0),
    (-44083,-57442,4038,0,-100000,0),
    (95109,66383,-96459,0,100000,0),
    (-177635,-18472,-16927,376,-99999,43),
    (-87989,52107,-95242,0,100000,0),
    (61427,-57442,-19519,0,-100000,0),
    (302540,91921,-4873,-2,100000,0),
    (-62151,-57442,-19618,0,-100000,0),
    (-82318,52107,-31770,0,100000,0),
    ),
    'cb2_t1': (
    (-246521,-70165,179702,18649,-98246,-4),
    (-250484,-31080,147308,-35674,93420,86),
    (247533,-70009,178947,-18649,-98246,-4),
    (251671,-30835,148204,35674,93420,86),
    (-246650,-70197,149891,18695,-98237,31),
    (-86230,44062,44079,-27985,96004,-1),
    (247607,-70030,149269,-18695,-98237,31),
    (89880,43537,40648,28006,95998,14),
    (-223084,-65713,107261,18663,-98243,-6),
    (-58822,100333,-101746,-614,99904,-4335),
    (224679,-65667,105548,-18659,-98244,-40),
    (60324,100363,-101099,614,99904,-4335),
    (-22643,-58099,33509,0,-100000,0),
    (-58153,98565,-133157,-306,99876,-4972),
    (24050,-58099,33975,0,-100000,0),
    (59991,98570,-133045,306,99876,-4972),
    ),
    'cc2_t1': (
    (97250,-31158,-39806,-38181,-92424,0),
    (103414,-1633,-72220,43674,88757,-14656),
    (92112,-29035,-58707,-38182,-92424,0),
    (90362,404,-94634,-16,99940,-3459),
    (-657,9239,128033,152,-99658,-8261),
    (2344,41317,83125,0,99033,13875),
    (-97888,-31481,-54011,38182,-92424,0),
    (-89094,332,-96720,16,99940,-3459),
    (-101787,-33092,-32393,38181,-92424,0),
    (-96840,1066,-75539,16,99940,-3459),
    ),
    'cc3_t1': (
    (115,-2920,-66848,0,-100000,0),
    (252,58542,-85507,0,100000,-173),
    ),
    'cc4_t1': (
    (-52165,-9402,19583,21,-97790,-20905),
    (-74839,6681,31648,227,99999,283),
    (55080,-9618,20589,-21,-97790,-20905),
    (66940,6668,30125,-227,99999,283),
    (-54719,-5384,-19265,-20222,-97929,1008),
    (-126516,-9692,838,-36250,89509,25964),
    (56960,-4918,-18926,20222,-97929,1008),
    (118003,-3909,-1516,56567,82462,-397),
    ),
    'gb1_t1': (
    (105722,52362,-49094,97766,20037,-6346),
    (-105722,52362,-49094,-97766,20037,-6346),
    (103063,51479,-92838,97766,20037,-6346),
    (-103063,51479,-92838,-97766,20037,-6346),
    (107094,-5547,281729,92928,14811,33839),
    (-107094,-5547,281729,-92928,14811,33839),
    (102678,-26969,302403,92411,14509,35351),
    (-102678,-26969,302403,-92411,14509,35351),
    (99108,-54347,312590,91278,3663,40680),
    (-99108,-54347,312590,-91278,3663,40680),
    (97700,-84567,314693,89977,-2037,43589),
    (-97700,-84567,314693,-89977,-2037,43589),
    (94421,-112597,313214,88629,-12799,44509),
    (-94421,-112597,313214,-88629,-12799,44509),
    ),
    'gb2_t1': (
    (151900,-35206,-20712,100000,0,0),
    (-151900,-35206,-20712,-100000,0,0),
    (171043,-41309,-247761,94372,-33074,0),
    (-171043,-41309,-247761,-94372,-33074,0),
    (166884,-54023,-352854,95355,-30123,-19),
    (-166884,-54023,-352854,-95355,-30123,-19),
    (166661,-54548,-322702,95182,-30666,0),
    (-166661,-54548,-322702,-95182,-30666,0),
    (166494,-55068,-295876,95182,-30666,0),
    (-166494,-55068,-295876,-95182,-30666,0),
    (20255,-87055,-320226,10921,-99402,0),
    (1461,68564,-190617,4912,99879,0),
    (19020,-86609,-254390,9768,-99107,9072),
    (836,66643,-103631,1305,99991,-443),
    (-21085,-86964,-318440,-10921,-99402,0),
    (1453,68558,-161393,4908,99878,555),
    (-20520,-86416,-253895,-9768,-99107,9072),
    (1445,68300,-133974,5008,99790,4102),
    ),
    'gb3_t1': (
    (21028,113363,-573286,100000,0,-275),
    (-21028,113363,-573286,-100000,0,-275),
    (21030,83473,-573237,100000,0,-315),
    (-21030,83473,-573237,-100000,0,-315),
    (21032,52842,-572450,100000,0,-315),
    (-21032,52842,-572450,-100000,0,-315),
    (26730,13761,837134,95154,4982,30346),
    (-26730,13761,837134,-95154,4982,30346),
    (27788,-17959,839037,95366,5229,29632),
    (-27788,-17959,839037,-95366,5229,29632),
    (30317,-48088,835235,95705,9352,-27442),
    (-30317,-48088,835235,-95705,9352,-27442),
    (-23968,32463,-515216,-33534,-26833,-90308),
    (39705,-47161,415809,90864,26146,32559),
    (-29528,-195686,-37194,-1841,-1539,-99971),
    (-113484,-104741,567617,0,0,100000),
    (30431,-196266,-37169,1841,-1539,-99971),
    (122739,-104829,567617,0,0,100000),
    ),
    'gdn1_t1': (
    (269233,124182,-429264,99283,11950,-304),
    (-269233,124182,-429264,-99283,11950,-304),
    (269121,124149,-467344,99283,11950,-304),
    (-269121,124149,-467344,-99283,11950,-304),
    (269003,124114,-507051,99283,11950,-304),
    (-269003,124114,-507051,-99283,11950,-304),
    (268886,124079,-546731,99283,11950,-304),
    (-268886,124079,-546731,-99283,11950,-304),
    (268811,122387,-584730,99701,-7719,-278),
    (-268811,122387,-584730,-99701,-7719,-278),
    (268599,122323,-659002,99701,-7719,-278),
    (-268599,122323,-659002,-99701,-7719,-278),
    (268500,122293,-693628,99701,-7719,-278),
    (-268500,122293,-693628,-99701,-7719,-278),
    (268574,120700,-622707,99701,-7719,-278),
    (-268574,120700,-622707,-99701,-7719,-278),
    (294403,76471,1097071,99999,-539,52),
    (-294403,76471,1097071,-99999,-539,52),
    (294379,76453,1059740,100000,-266,-34),
    (-294379,76453,1059740,-100000,-266,-34),
    (294378,76435,1024125,99999,-340,1),
    (-294378,76435,1024125,-99999,-340,1),
    (294373,74740,983451,99999,-340,1),
    (-294373,74740,983451,-99999,-340,1),
    (295285,74655,831021,99970,-2437,162),
    (-295285,74655,831021,-99970,-2437,162),
    (295383,74636,793856,99955,-2970,342),
    (-295383,74636,793856,-99955,-2970,342),
    (295541,74613,748273,99955,-2988,350),
    (-295541,74613,748273,-99955,-2988,350),
    (295688,74590,706104,99955,-2988,350),
    (-295688,74590,706104,-99955,-2988,350),
    (294451,72854,527962,100000,-44,73),
    (-294451,72854,527962,-100000,-44,73),
    (294473,72840,497731,100000,-45,73),
    (-294473,72840,497731,-100000,-45,73),
    (294499,72822,460806,100000,-44,73),
    (-294499,72822,460806,-100000,-44,73),
    (294524,72807,427260,100000,-44,73),
    (-294524,72807,427260,-100000,-44,73),
    (294548,72791,393735,100000,-44,73),
    (-294548,72791,393735,-100000,-44,73),
    ),
    'mb1_t1': (
    (31911,-51317,298010,0,-100000,0),
    (30102,90417,351769,2619,99959,1189),
    (6701,-64150,36598,0,-100000,0),
    (31768,93992,95946,1378,99991,-1),
    (-49644,-53638,193446,-33255,-94309,0),
    (-32119,93987,95125,-1378,99991,-1),
    (-47258,-49063,299062,-45246,-89178,-46),
    (-29063,90434,352655,-2619,99959,1189),
    (138500,-24642,67331,100000,0,0),
    (-138500,-24642,67331,-100000,0,0),
    (142856,-25154,15152,100000,0,0),
    (-142856,-25154,15152,-100000,0,0),
    (127359,-55698,71830,60405,-54,79695),
    (-127359,-55698,71830,-60405,-54,79695),
    (148800,-59487,15235,90748,-42008,0),
    (-148800,-59487,15235,-90748,-42008,0),
    ),
    'mb2_t1': (
    (-41126,118249,-20018,-93536,35369,0),
    (67448,-38968,12668,100000,0,0),
    (-57229,75663,-15858,-93536,35369,0),
    (67448,-84160,12106,100000,0,0),
    (-69145,35091,-131138,-100000,0,0),
    (62159,-101646,-51524,100000,0,0),
    (-69145,34004,-63719,-100000,0,0),
    (62159,-37376,-52625,100000,0,0),
    (-75237,-7418,-207420,-96687,-120,-25526),
    (78073,-138739,-76976,100000,0,0),
    (-66307,-7090,-241247,-96687,-120,-25526),
    (51910,20774,-306952,100000,0,-2),
    (-41316,-214056,-16184,-100000,6,0),
    (78073,-138778,-26973,100000,0,0),
    (-41316,-214613,-44584,-100000,6,0),
    (24722,-224506,-47855,100000,71,0),
    ),
    'mb3_t1': (
    (-113973,63231,-158137,-27150,96244,0),
    (-113742,43199,-158374,-18544,-98266,0),
    (-115121,62907,196411,-27150,96244,0),
    (-106770,42442,187161,-9388,-99558,0),
    (-110126,63802,439748,-8087,99672,0),
    (-113662,43184,435612,-18544,-98266,0),
    (-113333,63412,17630,-27150,96244,0),
    (-113495,43152,18284,-18544,-98266,0),
    (113199,63254,-158534,27249,96216,0),
    (114556,43484,-159295,18614,-98252,0),
    (114532,62877,18112,27249,96216,0),
    (113802,43341,17356,18614,-98252,0),
    (114236,62961,196187,27249,96216,0),
    (108033,42628,187227,9348,-99562,0),
    (107980,63971,439553,9348,99562,0),
    (112454,43086,437088,18614,-98252,0),
    ),
    'mdn1_t1': (
    (25804,1686277,-144738,99996,831,-145),
    (-25804,1686277,-144738,-99996,831,-145),
    (35382,1685304,-334589,100000,0,0),
    (-35382,1685304,-334589,-100000,0,0),
    (17529,1682504,13006,97103,0,23894),
    (-17529,1682504,13006,-97103,0,23894),
    (54066,1389044,21267,100000,0,-74),
    (-54066,1389044,21267,-100000,0,-74),
    (53984,1389139,-89871,100000,0,-74),
    (-53984,1389139,-89871,-100000,0,-74),
    (53815,1389339,-324754,100000,-40,-66),
    (-53815,1389339,-324754,-100000,-40,-66),
    (127424,1011757,-127395,98078,19508,316),
    (-127424,1011757,-127395,-98078,19508,316),
    (110682,1008003,16653,97850,20624,-44),
    (-110682,1008003,16653,-97850,20624,-44),
    (111176,1008834,-373931,98279,18475,-36),
    (-111176,1008834,-373931,-98279,18475,-36),
    (86618,1004735,161794,61549,46886,63352),
    (-86618,1004735,161794,-61549,46886,63352),
    (105141,-234378,162664,97029,11862,21085),
    (-105141,-234378,162664,-97029,11862,21085),
    (122578,-363117,205717,98721,1358,15884),
    (-122578,-363117,205717,-98721,1358,15884),
    (178554,-483231,290612,100000,0,0),
    (-178554,-483231,290612,-100000,0,0),
    (132024,-668597,96326,96756,0,25265),
    (-132024,-668597,96326,-96756,0,25265),
    (122410,-769431,133144,96756,0,25265),
    (-122410,-769431,133144,-96756,0,25265),
    (151041,-909797,23496,96756,0,25265),
    (-151041,-909797,23496,-96756,0,25265),
    (105000,-1083454,-5708,99996,894,-189),
    (-105000,-1083454,-5708,-99996,894,-189),
    (105042,-1266075,-7310,99996,894,-189),
    (-105042,-1266075,-7310,-99996,894,-189),
    (45086,-1469647,-3353,100000,118,127),
    (-45086,-1469647,-3353,-100000,118,127),
    (45157,-1791119,178370,100000,0,0),
    (-45157,-1791119,178370,-100000,0,0),
    (19482,-2012183,197012,99991,0,-1350),
    (-19482,-2012183,197012,-99991,0,-1350),
    ),
    'morb1_t1': (
    (1295,42683,469487,74,99984,1763),
    (-353899,-31185,544549,-14215,-98984,0),
    (1753,43498,422380,1595,99985,745),
    (354299,-31127,541862,14215,-98984,0),
    (1267,43515,375412,1510,99989,0),
    (-354855,-31047,496142,-14215,-98984,0),
    (1662,43509,322791,1510,99989,0),
    (352448,-31393,494339,14215,-98984,0),
    (1844,43506,249485,1510,99989,0),
    (-353917,-31182,447688,-14215,-98984,0),
    (482,43527,117877,1510,99989,0),
    (-354872,-31045,401126,-14215,-98984,0),
    (2405,43498,212820,1510,99989,0),
    (351542,-31523,447766,14215,-98984,0),
    (1909,43505,164878,1510,99989,0),
    (350636,-31653,401190,14215,-98984,0),
    ),
    'soeb1_t1': (
    (139432,-26397,-227265,0,-100000,0),
    (133321,26263,-228955,0,100000,0),
    (139585,-26397,-259782,0,-100000,0),
    (133612,26263,-256762,0,100000,0),
    (138596,-26397,-194059,0,-100000,0),
    (133016,26263,-199783,0,100000,0),
    (-824,-82893,-140589,0,-100000,0),
    (-552,97968,-240139,0,100000,123),
    (-755,-82893,-269033,0,-100000,0),
    (-103,98090,-339353,0,100000,123),
    (-140738,-26397,-228193,0,-100000,0),
    (-132862,26263,-229201,0,100000,0),
    (-141656,-26397,-192954,0,-100000,0),
    (-132509,26263,-202063,0,100000,0),
    (-143230,-26397,-260724,0,-100000,0),
    (-132536,26263,-256324,0,100000,0),
    ),
    'tgb01_t1': (
    (-11981,180151,-32566,1,99791,-6467),
    (-35968,-247569,212962,-27853,-96011,2470),
    (2053,178976,-56065,0,99872,-5064),
    (12622,-249787,179770,3752,-99880,-3161),
    (12833,180092,-33480,-1,99791,-6467),
    (16342,-250678,214741,3064,-99914,-2802),
    (-7364,-231571,411084,156,-99907,4305),
    (-6550,-204019,473075,-4219,-57595,81640),
    (14714,-229751,447077,6861,-99667,4411),
    (-27751,-227722,442065,-37684,-90936,17622),
    ),
}
# Base hull, native count, size, palette length, socket bones, local overrides.
SFC_BATCH = {
    'ab1_t1': ('ab1_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'ab2_t1': ('ab2_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'ab2_t2': ('ab2_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'ab3_t1': ('ab3_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'adn1_t1': ('adn1_t1',3,4,13,((1,2),(3,4),(5,6)),{}),
    'angb1_t1': ('angb1_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cb1_t1': ('cb1_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cb2_t1': ('cb2_t1',8,3,2,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cb2_t2': ('cb2_t1',8,3,2,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cc2_t1': ('cc2_t1',6,2,3,((3,6),(4,7),(5,8),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cc2_t2b': ('cc2_t1',6,2,6,((8,9),(7,10),(6,11),(-1,-1),(-1,-1),(-1,-1)),{0: (97277,-31095,-39806,-38181,-92424,0),1: (103449,-1563,-72232,43674,88757,-14656),2: (92138,-28972,-58707,-38182,-92424,0),5: (2344,41735,83183,-71,99304,11775)}),
    'cc2_xii': ('cc2_t1',6,2,3,((3,6),(4,7),(5,8),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cc3_t1': ('cc3_t1',6,2,38,((30,43),(24,44),(31,42),(25,45),(8,9),(12,10)),{}),
    'cc4_t1': ('cc4_t1',6,2,22,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cc4_t2a': ('cc4_t1',6,2,22,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'cc4_t2b': ('cc4_t1',6,2,23,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'gb1_t1': ('gb1_t1',8,3,9,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'gb1_t2': ('gb1_t1',8,3,11,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'gb2_t1': ('gb2_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'gb3_t1': ('gb3_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'gdn1_t1': ('gdn1_t1',3,4,7,((10,7),(11,8),(12,9)),{}),
    'gdn1_fn': ('gdn1_t1',3,4,45,((21,24),(23,25),(22,26)),{0: (239011,120545,-429172,99997,88,-787),1: (-239011,120545,-429172,-99997,88,-787),2: (231277,119594,-467228,99998,170,-649),3: (-231277,119594,-467228,-99998,170,-649),4: (231008,119541,-506935,99998,9,-692),5: (-231008,119541,-506935,-99998,9,-692),6: (233028,119763,-546621,99996,5,-868),7: (-233028,119763,-546621,-99996,5,-868),8: (237626,124802,-584643,99978,2,-2075),9: (-237626,124802,-584643,-99978,2,-2075),10: (236085,124840,-658911,99978,0,-2075),11: (-236085,124840,-658911,-99978,0,-2075),12: (235366,124858,-693535,99978,0,-2075),13: (-235366,124858,-693535,-99978,0,-2075),14: (236838,123157,-622619,99978,0,-2075),15: (-236838,123157,-622619,-99978,0,-2075),16: (269109,76607,1097058,100000,0,0),17: (-269109,76607,1097058,-100000,0,0),18: (269109,76520,1059749,100000,0,0),19: (-269109,76520,1059749,-100000,0,0),20: (271909,76511,1024125,100000,0,0),21: (-271909,76511,1024125,-100000,0,0),22: (271909,74816,983451,100000,0,0),23: (-271909,74816,983451,-100000,0,0),24: (271909,75225,830983,100000,0,0),25: (-271909,75225,830983,-100000,0,0),26: (269109,75417,793766,100000,0,0),27: (-269109,75417,793766,-100000,0,0),28: (269109,75403,748181,100000,0,0),29: (-269109,75403,748181,-100000,0,0),30: (271909,75301,706020,100000,0,0),31: (-271909,75301,706020,-100000,0,0),32: (271909,72864,527945,100000,0,0),33: (-271909,72864,527945,-100000,0,0),34: (254085,72858,497702,100000,0,0),35: (-254085,72858,497702,-100000,0,0),36: (269109,72834,460788,100000,0,0),37: (-269109,72834,460788,-100000,0,0),38: (269109,72818,427242,100000,0,0),39: (-269109,72818,427242,-100000,0,0),40: (271909,72801,393719,100000,0,0),41: (-271909,72801,393719,-100000,0,0)}),
    'mb1_t1': ('mb1_t1',8,3,7,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'mb1_t2b': ('mb1_t1',8,3,12,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'mb2_t1': ('mb2_t1',8,3,2,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'mb2_t2a': ('mb2_t1',8,3,23,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'mb3_t1': ('mb3_t1',8,3,1,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'mdn1_t1': ('mdn1_t1',3,4,15,((7,10),(6,11),(5,12)),{}),
    'mdn1_fn': ('mdn1_t1',3,4,52,((44,39),(43,40),(42,41)),{}),
    'morb1_t1': ('morb1_t1',8,3,45,((16,24),(17,25),(18,26),(19,27),(20,28),(21,29),(22,30),(23,31)),{}),
    'soeb1_t1': ('soeb1_t1',8,3,11,((-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1),(-1,-1)),{}),
    'tgb01_t1': ('tgb01_t1',8,3,58,((28,51),(34,46),(29,50),(33,47),(30,49),(31,48),(14,-1),(13,-1)),{}),
}

# Install after the generated tables have been defined.
SFC_CHIMERA = (
    (((0.7420968, -0.1085929, 0.0), (0.1085929, 0.7420967, 0.0002022), (-2.93e-05, -0.0002001, 0.75), (78.9613, 204.05273, 915.60095)),
     ((0.7420968, 0.1085929, -0.0), (-0.1085929, 0.7420967, 0.0002022), (2.93e-05, -0.0002001, 0.75), (-81.61107, 203.6651, 915.9776))),
    (((0.7420968, -0.1085929, 0.0), (0.1085929, 0.7420967, 0.0002022), (-2.93e-05, -0.0002001, 0.75), (81.08395, 203.79449, 724.091)),
     ((0.7420968, 0.1085929, -0.0), (-0.1085929, 0.7420967, 0.0002022), (2.93e-05, -0.0002001, 0.75), (-80.35484, 203.9025, 720.55402))),
    (((0.7419569, -0.1095444, 0.0), (0.1095444, 0.7419568, 0.0002819), (-4.12e-05, -0.0002789, 0.7499999), (79.66348, 204.05396, 556.13452)),
     ((0.7419569, 0.1095444, -0.0), (-0.1095444, 0.7419568, 0.0002819), (4.12e-05, -0.0002789, 0.7499999), (-80.38633, 203.94717, 557.57379))),
    (((0.7419567, -0.1095455, 0.0), (0.1095455, 0.7419567, 0.0002021), (-2.95e-05, -0.0001999, 0.75), (80.76801, 203.99097, 228.9938)),
     ((0.7419567, 0.1095455, -0.0), (-0.1095455, 0.7419567, 0.0002021), (2.95e-05, -0.0001999, 0.75), (-81.31407, 203.91101, 229.34825))),
    (((0.7417942, -0.1106408, 0.0), (0.1106408, 0.7417941, 0.0002821), (-4.16e-05, -0.000279, 0.7499999), (79.96754, 204.17148, 31.93628)),
     ((0.7417942, 0.1106408, -0.0), (-0.1106408, 0.7417941, 0.0002821), (4.16e-05, -0.000279, 0.7499999), (-80.22778, 204.14581, 0.01123))),
    (((0.75, 6.1e-06, -0.0), (-6.1e-06, 0.7499999, -0.0004063), (-0.0, 0.0004063, 0.7499999), (37.37129, 200.37173, -1313.34937)),
     ((-0.7494856, 0.0277741, 0.0), (-0.027737, -0.7484825, -0.0387897), (-0.0014365, -0.0387631, 0.7489962), (-85.1123, -62.77382, -1232.40149))),
    (((0.7498398, 0.0154997, -0.0), (-0.0154997, 0.7498398, -2.5e-06), (-1e-07, 2.5e-06, 0.75), (-158.0, 8.60321, 1207.0)),
     ((-0.75, -0.000255, 0.0), (0.000255, -0.7499943, -0.0029021), (1e-06, -0.0029021, 0.7499944), (-205.0, -89.51257, 1280.0))),
    (((0.7498398, -0.0154997, 0.0), (0.0154997, 0.7498398, -2.6e-06), (1e-07, 2.5e-06, 0.75), (158.0, 8.60321, 1207.0)),
     ((-0.75, 0.000255, 0.0), (-0.000255, -0.7499943, -0.0029021), (-1e-06, -0.0029021, 0.7499944), (205.0, -89.51257, 1280.0))),
    (((0.7498398, 0.0154997, -0.0), (-0.0154997, 0.7498398, -2.6e-06), (-1e-07, 2.5e-06, 0.75), (-158.0, 8.60311, 1140.0)),
     ((-0.75, 4e-07, 0.0), (-4e-07, -0.75, 1.14e-05), (0.0, 1.14e-05, 0.75), (-205.0, -89.5095, 1224.0))),
    (((0.7498398, -0.0154997, 0.0), (0.0154997, 0.7498398, -2.6e-06), (1e-07, 2.5e-06, 0.75), (158.0, 8.60311, 1140.0)),
     ((-0.75, 0.0, 0.0), (0.0, -0.75, 1.15e-05), (0.0, 1.15e-05, 0.75), (205.0, -89.50948, 1224.0))),
    (((0.6125035, -0.4328272, 0.0), (0.4328262, 0.6125021, -0.0016404), (0.0009467, 0.0013397, 0.7499982), (206.05608, 8.0, 693.0)),
     ((0.6125035, 0.4328272, -0.0), (-0.4328262, 0.6125021, -0.0016404), (-0.0009467, 0.0013397, 0.7499982), (-206.05608, 8.0, 693.0))),
    (((-0.5658301, -0.4922767, 0.0), (0.4922171, -0.5657616, 0.0116686), (-0.0076589, 0.0088033, 0.7499092), (225.61708, -54.0, 693.0)),
     ((-0.5658301, 0.4922767, 0.0), (-0.4922171, -0.5657616, 0.0116686), (0.0076589, 0.0088033, 0.7499092), (-225.61708, -54.0, 693.0))),
    (((0.5491338, -0.5108347, 0.0), (0.5108346, 0.5491337, -0.0004213), (0.000287, 0.0003085, 0.7499999), (194.18193, 8.0, 253.0)),
     ((0.5491338, 0.5108347, -0.0), (-0.5108346, 0.5491337, -0.0004213), (-0.000287, 0.0003085, 0.7499999), (-194.18193, 8.0, 253.0))),
    (((-0.454486, -0.5966091, 0.0), (0.5966091, -0.454486, -0.0002033), (0.0001617, -0.0001232, 0.75), (210.48358, -54.0, 253.0)),
     ((-0.454486, 0.5966091, 0.0), (-0.5966091, -0.454486, -0.0002033), (-0.0001617, -0.0001232, 0.75), (-210.48358, -54.0, 253.0))),
    (((0.5508763, -0.5089551, 0.0), (0.5089539, 0.5508751, -0.0015974), (0.001084, 0.0011733, 0.7499983), (194.0947, 8.0, 185.0)),
     ((0.5508763, 0.5089551, -0.0), (-0.5089539, 0.5508751, -0.0015974), (-0.001084, 0.0011733, 0.7499983), (-194.0947, 8.0, 185.0))),
    (((-0.4540101, -0.5969714, 0.0), (0.5969714, -0.4540101, -5.6e-06), (4.5e-06, -3.4e-06, 0.75), (210.46573, -54.0, 185.0)),
     ((-0.4540101, 0.5969714, 0.0), (-0.5969714, -0.4540101, -5.6e-06), (-4.5e-06, -3.4e-06, 0.75), (-210.46573, -54.0, 185.0))),
    (((-2.89e-05, -0.75, 0.0), (0.75, -2.89e-05, -1.45e-05), (1.45e-05, -0.0, 0.75), (75.64782, 45.0, -1078.0)),
     ((-2.89e-05, 0.75, 0.0), (-0.75, -2.89e-05, -1.45e-05), (-1.45e-05, -0.0, 0.75), (-75.64782, 45.0, -1078.0))),
    (((-2.89e-05, -0.75, 0.0), (0.75, -2.89e-05, -1.45e-05), (1.45e-05, -0.0, 0.75), (75.64675, 45.0, -1133.0)),
     ((-2.89e-05, 0.75, 0.0), (-0.75, -2.89e-05, -1.45e-05), (-1.45e-05, -0.0, 0.75), (-75.64675, 45.0, -1133.0))),
    (((-4.42e-05, -0.75, 0.0), (0.75, -4.42e-05, 6.2e-06), (-6.2e-06, 0.0, 0.75), (75.64605, 45.0, -1188.0)),
     ((-4.42e-05, 0.75, 0.0), (-0.75, -4.42e-05, 6.2e-06), (6.2e-06, 0.0, 0.75), (-75.64605, 45.0, -1188.0))),
    (((0.0002078, -0.75, 0.0), (0.7499999, 0.0002078, 0.0002134), (-0.0002134, -1e-07, 0.75), (219.97113, -49.0, -1191.0)),
     ((0.0002078, 0.75, -0.0), (-0.7499999, 0.0002078, 0.0002134), (0.0002134, -1e-07, 0.75), (-219.97113, -49.0, -1191.0))),
)


# Phoenix validated profiles and owner frames
SFC_PHOENIX_MODELS = {
    450: (53, 11118, 'T', 1, 0),
    451: (53, 11117, 'T', 1, 0),
    452: (53, 11110, 'T', 1, 0),
    453: (53, 11119, 'T', 1, 0),
    454: (53, 11111, 'T', 1, 0),
    455: (53, 11109, 'T', 2, 0),
    456: (53, 11115, 'T', 2, 0),
    457: (53, 11107, 'T', 2, 0),
    458: (53, 11116, 'T', 2, 0),
    459: (53, 11108, 'T', 2, 0),
    460: (53, 11113, 'T', 3, 0),
    461: (53, 11043, 'T', 3, 0),
    462: (53, 11114, 'T', 3, 0),
    463: (53, 11105, 'T', 3, 0),
    464: (53, 11106, 'T', 3, 0),
    484: (55, 11161, 'T', 1, 0),
    485: (55, 11162, 'T', 1, 0),
    486: (55, 11163, 'T', 1, 0),
    487: (55, 11152, 'T', 1, 0),
    488: (55, 11153, 'T', 1, 0),
    489: (55, 11158, 'T', 2, 0),
    490: (55, 11159, 'T', 2, 0),
    491: (55, 11160, 'T', 2, 0),
    492: (55, 11150, 'T', 2, 0),
    493: (55, 11151, 'T', 2, 0),
    494: (55, 11155, 'T', 3, 0),
    495: (55, 11156, 'T', 3, 0),
    496: (55, 11157, 'T', 3, 0),
    497: (55, 11148, 'T', 3, 0),
    498: (55, 11149, 'T', 3, 0),
    499: (509, 20097, 'M', 1, 0),
    501: (510, 20081, 'M', 2, 1),
    503: (508, 170, 'M', 3, 1),
    561: (74, 11140, 'T', 1, 0),
    562: (74, 11127, 'T', 1, 0),
    563: (74, 11128, 'T', 1, 0),
    564: (74, 11129, 'T', 1, 0),
    565: (74, 11139, 'T', 1, 0),
    566: (74, 11124, 'T', 2, 0),
    567: (74, 11135, 'T', 2, 0),
    568: (74, 11126, 'T', 2, 0),
    569: (74, 11125, 'T', 2, 0),
    570: (74, 11137, 'T', 2, 0),
    571: (74, 11121, 'T', 3, 0),
    572: (74, 11132, 'T', 3, 0),
    573: (74, 11123, 'T', 3, 0),
    574: (74, 11134, 'T', 3, 0),
    575: (74, 11122, 'T', 3, 0),
    1875: (511, 20092, 'M', 2, 1),
    1877: (511, 20093, 'M', 2, 1),
    2404: (509, 20098, 'M', 1, 0),
    2410: (510, 20082, 'M', 2, 1),
    2420: (508, 20074, 'M', 3, 1),
    2865: (55, 11277, 'T', 3, 0),
    2873: (55, 11303, 'T', 1, 0),
    2881: (55, 11305, 'T', 1, 0),
    2889: (55, 11307, 'T', 1, 0),
    2897: (55, 21639, 'T', 2, 0),
    2905: (55, 11285, 'T', 1, 0),
    2913: (55, 11301, 'T', 2, 0),
    2921: (55, 11281, 'T', 2, 0),
    2929: (55, 11295, 'T', 3, 0),
    2937: (55, 11297, 'T', 2, 0),
    2945: (55, 11291, 'T', 3, 0),
    2953: (55, 11293, 'T', 3, 0),
    2961: (55, 11279, 'T', 3, 0),
    2969: (55, 11283, 'T', 2, 0),
    2977: (55, 11287, 'T', 1, 0),
    2985: (53, 11189, 'T', 3, 0),
    2993: (53, 11201, 'T', 1, 0),
    3001: (53, 11215, 'T', 1, 0),
    3009: (53, 11195, 'T', 2, 0),
    3017: (53, 11217, 'T', 1, 0),
    3025: (53, 11197, 'T', 2, 0),
    3033: (53, 11203, 'T', 1, 0),
    3041: (53, 11219, 'T', 1, 0),
    3049: (53, 11191, 'T', 3, 0),
    3057: (53, 11209, 'T', 3, 0),
    3065: (53, 11193, 'T', 3, 0),
    3074: (74, 11259, 'T', 1, 0),
    3082: (74, 11255, 'T', 2, 0),
    3090: (74, 11249, 'T', 3, 0),
    3098: (74, 11261, 'T', 1, 0),
    3106: (74, 11251, 'T', 2, 0),
    3114: (74, 11245, 'T', 3, 0),
    3122: (74, 11223, 'T', 3, 0),
    3130: (74, 11229, 'T', 2, 0),
    3138: (74, 11125, 'T', 2, 0),
    3146: (74, 11233, 'T', 2, 0),
    3154: (74, 11225, 'T', 3, 0),
    3162: (74, 11235, 'T', 1, 0),
    3170: (74, 11237, 'T', 1, 0),
    3178: (74, 11239, 'T', 1, 0),
    3186: (74, 11227, 'T', 3, 0),
    3285: (53, 11199, 'T', 2, 0),
    3512: (53, 11211, 'T', 2, 0),
    3520: (53, 11213, 'T', 2, 0),
    3546: (74, 11242, 'T', 4, 2),
    3550: (74, 11262, 'T', 4, 2),
    3559: (53, 11220, 'T', 4, 2),
    3561: (53, 11204, 'T', 4, 2),
    3563: (1674, 20069, 'M', 4, 2),
    3565: (524, 20068, 'M', 4, 2),
    3571: (55, 11288, 'T', 4, 2),
    3573: (55, 11308, 'T', 4, 2),
    4147: (53, 11207, 'T', 3, 0),
    5175: (53, 11118, 'T', 1, 0),
    5177: (53, 11118, 'T', 1, 0),
    5179: (53, 11118, 'T', 1, 0),
    5181: (53, 11118, 'T', 1, 0),
    5215: (53, 11117, 'T', 1, 0),
    5217: (53, 11117, 'T', 1, 0),
    5219: (53, 11117, 'T', 1, 0),
    5221: (53, 11117, 'T', 1, 0),
    6631: (53, 11110, 'T', 1, 0),
    6633: (53, 11110, 'T', 1, 0),
    6635: (53, 11110, 'T', 1, 0),
    6637: (53, 11110, 'T', 1, 0),
    6671: (53, 11119, 'T', 1, 0),
    6673: (53, 11119, 'T', 1, 0),
    6675: (53, 11119, 'T', 1, 0),
    6677: (53, 11119, 'T', 1, 0),
    6715: (53, 11111, 'T', 1, 0),
    6717: (53, 11111, 'T', 1, 0),
    6719: (53, 11111, 'T', 1, 0),
    6721: (53, 11111, 'T', 1, 0),
    6757: (53, 11109, 'T', 2, 0),
    6759: (53, 11109, 'T', 2, 0),
    6761: (53, 11109, 'T', 2, 0),
    6763: (53, 11109, 'T', 2, 0),
    6805: (53, 11115, 'T', 2, 0),
    6807: (53, 11115, 'T', 2, 0),
    6809: (53, 11115, 'T', 2, 0),
    6811: (53, 11115, 'T', 2, 0),
    6859: (53, 11107, 'T', 2, 0),
    6861: (53, 11107, 'T', 2, 0),
    6863: (53, 11107, 'T', 2, 0),
    6865: (53, 11107, 'T', 2, 0),
    6919: (53, 11116, 'T', 2, 0),
    6921: (53, 11116, 'T', 2, 0),
    6923: (53, 11116, 'T', 2, 0),
    6925: (53, 11116, 'T', 2, 0),
    6959: (53, 11108, 'T', 2, 0),
    6961: (53, 11108, 'T', 2, 0),
    6963: (53, 11108, 'T', 2, 0),
    6965: (53, 11108, 'T', 2, 0),
    6999: (53, 11113, 'T', 3, 0),
    7001: (53, 11113, 'T', 3, 0),
    7003: (53, 11113, 'T', 3, 0),
    7005: (53, 11113, 'T', 3, 0),
    7043: (53, 11043, 'T', 3, 0),
    7045: (53, 11043, 'T', 3, 0),
    7047: (53, 11043, 'T', 3, 0),
    7049: (53, 11043, 'T', 3, 0),
    7083: (53, 11114, 'T', 3, 0),
    7085: (53, 11114, 'T', 3, 0),
    7087: (53, 11114, 'T', 3, 0),
    7089: (53, 11114, 'T', 3, 0),
    7123: (53, 11105, 'T', 3, 0),
    7125: (53, 11105, 'T', 3, 0),
    7127: (53, 11105, 'T', 3, 0),
    7131: (53, 11105, 'T', 3, 0),
    7167: (53, 11106, 'T', 3, 0),
    7169: (53, 11106, 'T', 3, 0),
    7171: (53, 11106, 'T', 3, 0),
    7173: (53, 11106, 'T', 3, 0),
    7247: (74, 11140, 'T', 1, 0),
    7249: (74, 11140, 'T', 1, 0),
    7251: (74, 11140, 'T', 1, 0),
    7253: (74, 11140, 'T', 1, 0),
    7287: (74, 11139, 'T', 1, 0),
    7289: (74, 11139, 'T', 1, 0),
    7291: (74, 11139, 'T', 1, 0),
    7293: (74, 11139, 'T', 1, 0),
    7327: (74, 11135, 'T', 2, 0),
    7329: (74, 11135, 'T', 2, 0),
    7331: (74, 11135, 'T', 2, 0),
    7333: (74, 11135, 'T', 2, 0),
    7367: (74, 11137, 'T', 2, 0),
    7369: (74, 11137, 'T', 2, 0),
    7371: (74, 11137, 'T', 2, 0),
    7373: (74, 11137, 'T', 2, 0),
    7407: (74, 11132, 'T', 3, 0),
    7409: (74, 11132, 'T', 3, 0),
    7411: (74, 11132, 'T', 3, 0),
    7413: (74, 11132, 'T', 3, 0),
    7447: (74, 11134, 'T', 3, 0),
    7449: (74, 11134, 'T', 3, 0),
    7451: (74, 11134, 'T', 3, 0),
    7453: (74, 11134, 'T', 3, 0),
    7487: (74, 11127, 'T', 1, 0),
    7489: (74, 11127, 'T', 1, 0),
    7491: (74, 11127, 'T', 1, 0),
    7493: (74, 11127, 'T', 1, 0),
    7535: (74, 11128, 'T', 1, 0),
    7537: (74, 11128, 'T', 1, 0),
    7539: (74, 11128, 'T', 1, 0),
    7541: (74, 11128, 'T', 1, 0),
    7579: (74, 11129, 'T', 1, 0),
    7581: (74, 11129, 'T', 1, 0),
    7583: (74, 11129, 'T', 1, 0),
    7585: (74, 11129, 'T', 1, 0),
    7619: (74, 11124, 'T', 2, 0),
    7621: (74, 11124, 'T', 2, 0),
    7623: (74, 11124, 'T', 2, 0),
    7625: (74, 11124, 'T', 2, 0),
    7663: (74, 11125, 'T', 2, 0),
    7665: (74, 11125, 'T', 2, 0),
    7667: (74, 11125, 'T', 2, 0),
    7669: (74, 11125, 'T', 2, 0),
    7703: (74, 11126, 'T', 2, 0),
    7705: (74, 11126, 'T', 2, 0),
    7707: (74, 11126, 'T', 2, 0),
    7709: (74, 11126, 'T', 2, 0),
    7743: (74, 11121, 'T', 3, 0),
    7745: (74, 11121, 'T', 3, 0),
    7747: (74, 11121, 'T', 3, 0),
    7749: (74, 11121, 'T', 3, 0),
    7783: (74, 21586, 'T', 3, 0),
    7785: (74, 21586, 'T', 3, 0),
    7787: (74, 21586, 'T', 3, 0),
    7789: (74, 21586, 'T', 3, 0),
    7827: (74, 11122, 'T', 3, 0),
    7829: (74, 11122, 'T', 3, 0),
    7831: (74, 11122, 'T', 3, 0),
    7833: (74, 11122, 'T', 3, 0),
    7997: (510, 20079, 'M', 2, 1),
    8001: (508, 20072, 'M', 3, 1),
    8007: (511, 20091, 'M', 2, 1),
    8023: (511, 21526, 'M', 2, 1),
    8025: (511, 21527, 'M', 2, 1),
    8027: (511, 21528, 'M', 2, 1),
    8089: (509, 21606, 'M', 1, 0),
    8091: (509, 21607, 'M', 1, 0),
    8101: (510, 21545, 'M', 2, 1),
    8103: (510, 21546, 'M', 2, 1),
    8105: (510, 21547, 'M', 2, 1),
    8113: (508, 21576, 'M', 3, 1),
    8115: (508, 21577, 'M', 3, 1),
    8117: (508, 21578, 'M', 3, 1),
    8759: (55, 11161, 'T', 1, 0),
    8785: (55, 11161, 'T', 1, 0),
    8787: (55, 11161, 'T', 1, 0),
    8789: (55, 11161, 'T', 1, 0),
    8815: (55, 11162, 'T', 1, 0),
    8817: (55, 11162, 'T', 1, 0),
    8819: (55, 11162, 'T', 1, 0),
    8821: (55, 11162, 'T', 1, 0),
    8863: (55, 11163, 'T', 1, 0),
    8865: (55, 11163, 'T', 1, 0),
    8867: (55, 11163, 'T', 1, 0),
    8869: (55, 11163, 'T', 1, 0),
    8903: (55, 11152, 'T', 1, 0),
    8905: (55, 11152, 'T', 1, 0),
    8907: (55, 11152, 'T', 1, 0),
    8909: (55, 11152, 'T', 1, 0),
    9071: (55, 11158, 'T', 2, 0),
    9073: (55, 11158, 'T', 2, 0),
    9091: (55, 11158, 'T', 2, 0),
    9093: (55, 11158, 'T', 2, 0),
    9127: (55, 11159, 'T', 2, 0),
    9129: (55, 11159, 'T', 2, 0),
    9131: (55, 11159, 'T', 2, 0),
    9133: (55, 11159, 'T', 2, 0),
    9135: (55, 11160, 'T', 2, 0),
    9137: (55, 11160, 'T', 2, 0),
    9139: (55, 11160, 'T', 2, 0),
    9141: (55, 11160, 'T', 2, 0),
    9207: (55, 11150, 'T', 2, 0),
    9209: (55, 11150, 'T', 2, 0),
    9211: (55, 11150, 'T', 2, 0),
    9213: (55, 11150, 'T', 2, 0),
    9247: (55, 11155, 'T', 3, 0),
    9249: (55, 11155, 'T', 3, 0),
    9251: (55, 11155, 'T', 3, 0),
    9253: (55, 11155, 'T', 3, 0),
    9287: (55, 11156, 'T', 3, 0),
    9289: (55, 11156, 'T', 3, 0),
    9291: (55, 11156, 'T', 3, 0),
    9293: (55, 11156, 'T', 3, 0),
    9327: (55, 11157, 'T', 3, 0),
    9329: (55, 11157, 'T', 3, 0),
    9331: (55, 11157, 'T', 3, 0),
    9333: (55, 11157, 'T', 3, 0),
    9367: (55, 11148, 'T', 3, 0),
    9369: (55, 11148, 'T', 3, 0),
    9371: (55, 11148, 'T', 3, 0),
    9377: (55, 11148, 'T', 3, 0),
    9411: (55, 11153, 'T', 1, 0),
    9413: (55, 11153, 'T', 1, 0),
    9415: (55, 11153, 'T', 1, 0),
    9417: (55, 11153, 'T', 1, 0),
    9451: (55, 11151, 'T', 2, 0),
    9453: (55, 11151, 'T', 2, 0),
    9455: (55, 11151, 'T', 2, 0),
    9457: (55, 11151, 'T', 2, 0),
    9491: (55, 11149, 'T', 3, 0),
    9493: (55, 11149, 'T', 3, 0),
    9495: (55, 11149, 'T', 3, 0),
    9497: (55, 11149, 'T', 3, 0),
    10629: (507, 20089, 'M', 1, 0),
    10631: (507, 20090, 'M', 1, 0),
    10678: (74, 11138, 'T', 1, 0),
    10680: (74, 11257, 'T', 1, 0),
    10688: (74, 11138, 'T', 1, 0),
    10690: (74, 11138, 'T', 1, 0),
    10692: (74, 11138, 'T', 1, 0),
    10694: (74, 11138, 'T', 1, 0),
    12344: (74, 11136, 'T', 2, 0),
    12346: (74, 11253, 'T', 2, 0),
    12354: (74, 11133, 'T', 3, 0),
    12356: (74, 11247, 'T', 3, 0),
    13320: (506, 20077, 'M', 3, 1),
    13773: (55, 11302, 'T', 1, 0),
    13774: (55, 11276, 'T', 3, 0),
    13775: (55, 11278, 'T', 3, 0),
    13776: (55, 11304, 'T', 1, 0),
    13777: (55, 11306, 'T', 1, 0),
    13778: (55, 11298, 'T', 2, 0),
    13779: (55, 11284, 'T', 1, 0),
    13781: (55, 11286, 'T', 1, 0),
    13782: (55, 11300, 'T', 2, 0),
    13783: (55, 11280, 'T', 2, 0),
    13784: (55, 11282, 'T', 2, 0),
    13785: (55, 11294, 'T', 3, 0),
    13786: (55, 11296, 'T', 2, 0),
    13787: (55, 11290, 'T', 3, 0),
    13788: (55, 11292, 'T', 3, 0),
    13791: (53, 11206, 'T', 3, 0),
    13793: (53, 11188, 'T', 3, 0),
    13795: (53, 11200, 'T', 1, 0),
    13797: (53, 11214, 'T', 1, 0),
    13799: (53, 11194, 'T', 2, 0),
    13801: (53, 11210, 'T', 2, 0),
    13803: (53, 11216, 'T', 1, 0),
    13805: (53, 11196, 'T', 2, 0),
    13807: (53, 11212, 'T', 2, 0),
    13809: (53, 11202, 'T', 1, 0),
    13811: (53, 11218, 'T', 1, 0),
    13813: (53, 11190, 'T', 3, 0),
    13815: (53, 11208, 'T', 3, 0),
    13817: (53, 11192, 'T', 3, 0),
    13819: (53, 11198, 'T', 2, 0),
    13820: (53, 21537, 'T', 3, 0),
    13821: (53, 21689, 'T', 3, 0),
    13822: (53, 21554, 'T', 1, 0),
    13823: (53, 21719, 'T', 1, 0),
    13824: (53, 21635, 'T', 2, 0),
    13825: (53, 21670, 'T', 2, 0),
    13826: (53, 21725, 'T', 1, 0),
    13827: (53, 21602, 'T', 2, 0),
    13828: (53, 21571, 'T', 2, 0),
    13829: (53, 21618, 'T', 1, 0),
    13830: (53, 21590, 'T', 1, 0),
    13831: (53, 21644, 'T', 3, 0),
    13832: (53, 21654, 'T', 3, 0),
    13833: (53, 21641, 'T', 2, 0),
    13834: (53, 21626, 'T', 3, 0),
    13864: (74, 11256, 'T', 1, 0),
    13865: (74, 21615, 'T', 1, 0),
    13866: (74, 11258, 'T', 1, 0),
    13867: (74, 21693, 'T', 1, 0),
    13868: (74, 11252, 'T', 2, 0),
    13870: (74, 21663, 'T', 2, 0),
    13872: (74, 11254, 'T', 2, 0),
    13873: (74, 21561, 'T', 2, 0),
    13874: (74, 11246, 'T', 3, 0),
    13876: (74, 21597, 'T', 3, 0),
    13878: (74, 11248, 'T', 3, 0),
    13879: (74, 21683, 'T', 3, 0),
    13880: (74, 11250, 'T', 2, 0),
    13881: (74, 21722, 'T', 2, 0),
    13882: (74, 11244, 'T', 3, 0),
    13883: (74, 21631, 'T', 3, 0),
    13884: (74, 11228, 'T', 2, 0),
    13885: (74, 11230, 'T', 2, 0),
    13886: (74, 11234, 'T', 1, 0),
    13887: (74, 11236, 'T', 1, 0),
    13888: (74, 11238, 'T', 1, 0),
    13889: (74, 11222, 'T', 3, 0),
    13890: (74, 11224, 'T', 3, 0),
    13891: (74, 11226, 'T', 3, 0),
    13892: (74, 11232, 'T', 2, 0),
    13893: (74, 11260, 'T', 1, 0),
    13894: (74, 21565, 'T', 1, 0),
    13919: (511, 20094, 'M', 2, 1),
    13920: (511, 21529, 'M', 2, 1),
    13921: (510, 20080, 'M', 2, 1),
    13922: (510, 21548, 'M', 2, 1),
    13923: (508, 20071, 'M', 3, 1),
    13924: (508, 21579, 'M', 3, 1),
    13925: (509, 20096, 'M', 1, 0),
    13926: (509, 21609, 'M', 1, 0),
    13927: (506, 20076, 'M', 3, 1),
    13929: (506, 21728, 'M', 3, 1),
    13931: (507, 20088, 'M', 1, 0),
    13933: (507, 21741, 'M', 1, 0),
    14272: (74, 11136, 'T', 2, 0),
    14274: (74, 11136, 'T', 2, 0),
    14276: (74, 11136, 'T', 2, 0),
    14278: (74, 11136, 'T', 2, 0),
    14280: (74, 11133, 'T', 3, 0),
    14282: (74, 11133, 'T', 3, 0),
    14284: (74, 11133, 'T', 3, 0),
    14286: (74, 11133, 'T', 3, 0),
    14375: (74, 21649, 'T', 3, 0),
    14377: (74, 21649, 'T', 3, 0),
    14379: (74, 21542, 'T', 3, 0),
    14381: (74, 21542, 'T', 3, 0),
    14383: (74, 21587, 'T', 3, 0),
    14385: (74, 21587, 'T', 3, 0),
    14387: (74, 21598, 'T', 3, 0),
    14389: (74, 21598, 'T', 3, 0),
    14391: (74, 21598, 'T', 3, 0),
    14393: (74, 21598, 'T', 3, 0),
    14395: (74, 21598, 'T', 3, 0),
    14397: (74, 21684, 'T', 3, 0),
    14399: (74, 21684, 'T', 3, 0),
    14401: (74, 21684, 'T', 3, 0),
    14403: (74, 21684, 'T', 3, 0),
    14405: (74, 21684, 'T', 3, 0),
    14407: (74, 21632, 'T', 3, 0),
    14409: (74, 21632, 'T', 3, 0),
    14411: (74, 21632, 'T', 3, 0),
    14413: (74, 21632, 'T', 3, 0),
    14415: (74, 21632, 'T', 3, 0),
    14417: (53, 21538, 'T', 3, 0),
    14419: (53, 21538, 'T', 3, 0),
    14421: (53, 21538, 'T', 3, 0),
    14423: (53, 21538, 'T', 3, 0),
    14425: (53, 21690, 'T', 3, 0),
    14427: (53, 21690, 'T', 3, 0),
    14429: (53, 21690, 'T', 3, 0),
    14431: (53, 21690, 'T', 3, 0),
    14433: (53, 21645, 'T', 3, 0),
    14435: (53, 21645, 'T', 3, 0),
    14437: (53, 21645, 'T', 3, 0),
    14439: (53, 21645, 'T', 3, 0),
    14441: (53, 21655, 'T', 3, 0),
    14443: (53, 21655, 'T', 3, 0),
    14445: (53, 21655, 'T', 3, 0),
    14447: (53, 21655, 'T', 3, 0),
    14449: (53, 21627, 'T', 3, 0),
    14451: (53, 21627, 'T', 3, 0),
    14453: (53, 11106, 'T', 3, 0),
    14455: (53, 21627, 'T', 3, 0),
    14457: (55, 21737, 'T', 3, 0),
    14459: (55, 21737, 'T', 3, 0),
    14461: (55, 21558, 'T', 3, 0),
    14463: (55, 21558, 'T', 3, 0),
    14465: (55, 21568, 'T', 3, 0),
    14467: (55, 21568, 'T', 3, 0),
    14469: (55, 21673, 'T', 3, 0),
    14471: (55, 21673, 'T', 3, 0),
    14473: (55, 21622, 'T', 3, 0),
    14475: (55, 21622, 'T', 3, 0),
    14516: (506, 20075, 'M', 3, 1),
    14518: (506, 20075, 'M', 3, 1),
    14520: (506, 20075, 'M', 3, 1),
    14522: (506, 20075, 'M', 3, 1),
    14524: (508, 21580, 'M', 3, 1),
    14525: (508, 21580, 'M', 3, 1),
    14526: (508, 21580, 'M', 3, 1),
    14527: (508, 21580, 'M', 3, 1),
    14672: (506, 20075, 'M', 3, 1),
    14674: (506, 20075, 'M', 3, 1),
    14676: (506, 20075, 'M', 3, 1),
    14678: (506, 20075, 'M', 3, 1),
    14680: (508, 21580, 'M', 3, 1),
    14681: (508, 21580, 'M', 3, 1),
    14682: (508, 21580, 'M', 3, 1),
    14683: (508, 21580, 'M', 3, 1),
    15814: (74, 21633, 'T', 3, 0),
    15815: (74, 21723, 'T', 2, 0),
    15816: (74, 21566, 'T', 1, 0),
    15817: (74, 21686, 'T', 3, 0),
    15818: (74, 21600, 'T', 3, 0),
    15820: (74, 21562, 'T', 2, 0),
    15821: (74, 21664, 'T', 2, 0),
    15823: (74, 21694, 'T', 1, 0),
    15824: (74, 21616, 'T', 1, 0),
    15825: (74, 21588, 'T', 3, 0),
    15826: (74, 21716, 'T', 1, 0),
    15827: (74, 21652, 'T', 1, 0),
    15828: (74, 21751, 'T', 1, 0),
    15829: (74, 21543, 'T', 3, 0),
    15830: (74, 21534, 'T', 2, 0),
    15831: (74, 21681, 'T', 2, 0),
    15832: (74, 21624, 'T', 2, 0),
    15833: (74, 21650, 'T', 3, 0),
    15834: (74, 21634, 'T', 3, 0),
    15835: (74, 21724, 'T', 2, 0),
    15836: (74, 21567, 'T', 1, 0),
    15837: (74, 21687, 'T', 3, 0),
    15838: (74, 21601, 'T', 3, 0),
    15840: (74, 21563, 'T', 2, 0),
    15841: (74, 21665, 'T', 2, 0),
    15843: (74, 21695, 'T', 1, 0),
    15844: (74, 21617, 'T', 1, 0),
    15845: (53, 21629, 'T', 3, 0),
    15846: (53, 21642, 'T', 2, 0),
    15847: (53, 21656, 'T', 3, 0),
    15848: (53, 21647, 'T', 3, 0),
    15849: (53, 21591, 'T', 1, 0),
    15850: (53, 21619, 'T', 1, 0),
    15851: (53, 21572, 'T', 2, 0),
    15852: (53, 21603, 'T', 2, 0),
    15853: (53, 21726, 'T', 1, 0),
    15854: (53, 21671, 'T', 2, 0),
    15855: (53, 21636, 'T', 2, 0),
    15856: (53, 21720, 'T', 1, 0),
    15857: (53, 21555, 'T', 1, 0),
    15858: (53, 21691, 'T', 3, 0),
    15859: (53, 21540, 'T', 3, 0),
    15860: (53, 21630, 'T', 3, 0),
    15861: (53, 21643, 'T', 2, 0),
    15862: (53, 21657, 'T', 3, 0),
    15863: (53, 21648, 'T', 3, 0),
    15864: (53, 21592, 'T', 1, 0),
    15865: (53, 21620, 'T', 1, 0),
    15866: (53, 21573, 'T', 2, 0),
    15867: (53, 21604, 'T', 2, 0),
    15868: (53, 21727, 'T', 1, 0),
    15869: (53, 21672, 'T', 2, 0),
    15870: (53, 21637, 'T', 2, 0),
    15871: (53, 21721, 'T', 1, 0),
    15872: (53, 21556, 'T', 1, 0),
    15873: (53, 21692, 'T', 3, 0),
    15874: (53, 21541, 'T', 3, 0),
    16046: (55, 21697, 'T', 1, 0),
    16047: (55, 21559, 'T', 3, 0),
    16048: (55, 21569, 'T', 3, 0),
    16049: (55, 21715, 'T', 1, 0),
    16050: (55, 21660, 'T', 1, 0),
    16051: (55, 21640, 'T', 2, 0),
    16052: (55, 21678, 'T', 1, 0),
    16053: (55, 21668, 'T', 1, 0),
    16054: (55, 21675, 'T', 2, 0),
    16055: (55, 21666, 'T', 2, 0),
    16056: (55, 21595, 'T', 2, 0),
    16057: (55, 21738, 'T', 3, 0),
    16058: (55, 21680, 'T', 2, 0),
    16059: (55, 21674, 'T', 3, 0),
    16060: (55, 21623, 'T', 3, 0),
    16061: (511, 21530, 'M', 2, 1),
    16062: (506, 21729, 'M', 3, 1),
    16064: (510, 21549, 'M', 2, 1),
    16065: (507, 21742, 'M', 1, 0),
    16067: (508, 21581, 'M', 3, 1),
    16068: (509, 21610, 'M', 1, 0),
    16513: (506, 21731, 'M', 3, 1),
    16515: (506, 21732, 'M', 3, 1),
    16517: (506, 21733, 'M', 3, 1),
    16519: (506, 21734, 'M', 3, 1),
    16521: (507, 20087, 'M', 1, 0),
    16523: (507, 21743, 'M', 1, 0),
    16525: (507, 21744, 'M', 1, 0),
    16527: (507, 21745, 'M', 1, 0),
    17484: (511, 21531, 'M', 2, 1),
    17485: (506, 21735, 'M', 3, 1),
    17487: (510, 21551, 'M', 2, 1),
    17488: (507, 21746, 'M', 1, 0),
    17490: (508, 21582, 'M', 3, 1),
    17491: (509, 21612, 'M', 1, 0),
    19739: (506, 20078, 'M', 3, 1),
    20138: (771, 20086, 'M', 2, 1),
    20444: (53, 11220, 'T', 4, 2),
    20446: (53, 11204, 'T', 4, 2),
    20448: (74, 11262, 'T', 4, 2),
    20450: (74, 11242, 'T', 4, 2),
    20452: (55, 11308, 'T', 4, 2),
    20454: (55, 11288, 'T', 4, 2),
    20539: (524, 20067, 'M', 4, 2),
    20587: (74, 21696, 'T', 1, 0),
    20589: (74, 21564, 'T', 2, 0),
    20591: (74, 21688, 'T', 3, 0),
    20593: (507, 21747, 'M', 1, 0),
    20595: (509, 21613, 'M', 1, 0),
    20597: (511, 21532, 'M', 2, 1),
    20599: (510, 21552, 'M', 2, 1),
    20601: (506, 20075, 'M', 3, 1),
    20603: (508, 21580, 'M', 3, 1),
    21542: (507, 21747, 'M', 1, 0),
    21545: (55, 21661, 'T', 1, 0),
    21547: (55, 21679, 'T', 1, 0),
    21549: (55, 21669, 'T', 1, 0),
    21551: (55, 21676, 'T', 2, 0),
    21553: (55, 21667, 'T', 2, 0),
    21555: (55, 21596, 'T', 2, 0),
    21557: (55, 21739, 'T', 3, 0),
    21559: (55, 21560, 'T', 3, 0),
    21561: (55, 21570, 'T', 3, 0),
    22564: (507, 21748, 'M', 1, 0),
    22565: (509, 21614, 'M', 1, 0),
    22566: (511, 21533, 'M', 2, 1),
    22567: (510, 21553, 'M', 2, 1),
    22568: (506, 21736, 'M', 3, 1),
    22569: (508, 21583, 'M', 3, 1),
    22899: (74, 21752, 'T', 1, 0),
    22901: (74, 21653, 'T', 1, 0),
    22903: (74, 21717, 'T', 1, 0),
    22905: (74, 21625, 'T', 2, 0),
    22907: (74, 21682, 'T', 2, 0),
    22909: (74, 21535, 'T', 2, 0),
    22911: (74, 21651, 'T', 3, 0),
    22913: (74, 21544, 'T', 3, 0),
    22915: (74, 21587, 'T', 3, 0),
    23834: (53, 21557, 'T', 1, 0),
    23836: (53, 21593, 'T', 1, 0),
    23838: (53, 21621, 'T', 1, 0),
    23840: (53, 21638, 'T', 2, 0),
    23842: (53, 21574, 'T', 2, 0),
    23844: (53, 21605, 'T', 2, 0),
    23846: (53, 21658, 'T', 3, 0),
    23848: (53, 21646, 'T', 3, 0),
    23850: (53, 21628, 'T', 3, 0),
    25707: (771, 20083, 'M', 2, 1),
    25709: (771, 21698, 'M', 2, 1),
    25711: (771, 21699, 'M', 2, 1),
    25713: (771, 21700, 'M', 2, 1),
    25715: (771, 20085, 'M', 2, 1),
    28375: (771, 20084, 'M', 2, 1),
    28377: (771, 21701, 'M', 2, 1),
    28379: (771, 21702, 'M', 2, 1),
    28381: (771, 21703, 'M', 2, 1),
    28383: (771, 21704, 'M', 2, 1),
    28511: (507, 21749, 'M', 1, 0),
    28513: (508, 21584, 'M', 3, 1),
    28565: (771, 21705, 'M', 2, 1),
    32444: (1674, 20070, 'M', 4, 2),
    32461: (509, 20097, 'M', 1, 0),
    33440: (1245, 20395, 'M', 3, 1),
    33441: (1245, 21707, 'M', 3, 1),
    33442: (1245, 21708, 'M', 3, 1),
    33446: (1245, 20394, 'M', 3, 1),
    33448: (1245, 20392, 'M', 3, 1),
    33450: (1245, 20393, 'M', 3, 1),
    33452: (1245, 21709, 'M', 3, 1),
    33453: (1245, 21710, 'M', 3, 1),
    33454: (1245, 21711, 'M', 3, 1),
    33455: (1245, 21711, 'M', 3, 1),
    33456: (1245, 21711, 'M', 3, 1),
    33457: (1245, 21711, 'M', 3, 1),
    33458: (1245, 21711, 'M', 3, 1),
    33459: (1245, 21712, 'M', 3, 1),
    33461: (1245, 21711, 'M', 3, 1),
    33462: (1245, 21711, 'M', 3, 1),
    33463: (1245, 21711, 'M', 3, 1),
    33464: (1245, 21713, 'M', 3, 1),
    33465: (1245, 21711, 'M', 3, 1),
    33466: (1245, 21714, 'M', 3, 1),
    34272: (53, 21594, 'T', 1, 0),
    34274: (53, 21575, 'T', 2, 0),
    34276: (53, 21659, 'T', 3, 0),
    34278: (74, 21718, 'T', 1, 0),
    34280: (74, 21536, 'T', 2, 0),
    34282: (74, 21589, 'T', 3, 0),
    34284: (55, 21662, 'T', 1, 0),
    34286: (55, 21677, 'T', 2, 0),
    34288: (55, 21740, 'T', 3, 0),
    34290: (507, 21750, 'M', 1, 0),
    34292: (771, 21706, 'M', 2, 1),
    34294: (508, 21585, 'M', 3, 1),
    37288: (1673, 21206, 'M', 4, 2),
    37289: (55, 21196, 'T', 4, 2),
    37290: (53, 21199, 'T', 4, 2),
    37291: (74, 21202, 'T', 4, 2),
    37292: (1673, 21208, 'M', 4, 2),
    37293: (1673, 21206, 'M', 4, 2),
    37294: (524, 21215, 'M', 4, 2),
    37295: (1674, 21214, 'M', 4, 2),
    37296: (53, 21200, 'T', 4, 2),
    37297: (53, 21199, 'T', 4, 2),
    37298: (53, 11221, 'T', 4, 2),
    37299: (53, 11205, 'T', 4, 2),
    37300: (74, 21203, 'T', 4, 2),
    37301: (74, 21202, 'T', 4, 2),
    37302: (74, 11243, 'T', 4, 2),
    37303: (74, 11263, 'T', 4, 2),
    37304: (55, 21197, 'T', 4, 2),
    37305: (55, 21196, 'T', 4, 2),
    37306: (55, 11309, 'T', 4, 2),
    37307: (55, 11289, 'T', 4, 2),
    41063: (53, 21199, 'T', 4, 2),
    41064: (53, 21199, 'T', 4, 2),
    41065: (53, 21199, 'T', 4, 2),
    41066: (53, 21199, 'T', 4, 2),
    41067: (53, 21199, 'T', 4, 2),
    41076: (74, 21202, 'T', 4, 2),
    41077: (74, 21202, 'T', 4, 2),
    41078: (74, 21202, 'T', 4, 2),
    41079: (74, 21202, 'T', 4, 2),
    41080: (55, 21196, 'T', 4, 2),
    41081: (55, 21196, 'T', 4, 2),
    41082: (55, 21196, 'T', 4, 2),
    41083: (55, 21196, 'T', 4, 2),
    41099: (53, 11220, 'T', 4, 2),
    41100: (53, 11220, 'T', 4, 2),
    41101: (53, 11220, 'T', 4, 2),
    41102: (53, 11220, 'T', 4, 2),
    41103: (53, 11220, 'T', 4, 2),
    41104: (53, 11220, 'T', 4, 2),
    41114: (53, 11204, 'T', 4, 2),
    41115: (53, 11204, 'T', 4, 2),
    41116: (53, 11204, 'T', 4, 2),
    41117: (53, 11204, 'T', 4, 2),
    41118: (53, 11204, 'T', 4, 2),
    41119: (53, 11204, 'T', 4, 2),
    41126: (74, 11242, 'T', 4, 2),
    41127: (74, 11242, 'T', 4, 2),
    41128: (74, 11242, 'T', 4, 2),
    41129: (74, 11242, 'T', 4, 2),
    41130: (74, 11242, 'T', 4, 2),
    41138: (74, 11262, 'T', 4, 2),
    41139: (74, 11262, 'T', 4, 2),
    41140: (74, 11262, 'T', 4, 2),
    41141: (74, 11262, 'T', 4, 2),
    41142: (74, 11262, 'T', 4, 2),
    41150: (55, 11308, 'T', 4, 2),
    41151: (55, 11308, 'T', 4, 2),
    41152: (55, 11308, 'T', 4, 2),
    41153: (55, 11308, 'T', 4, 2),
    41154: (55, 11308, 'T', 4, 2),
    41156: (55, 11288, 'T', 4, 2),
    41157: (55, 11288, 'T', 4, 2),
    41158: (55, 11288, 'T', 4, 2),
    41159: (55, 11288, 'T', 4, 2),
    41160: (55, 11288, 'T', 4, 2),
    41174: (1674, 20069, 'M', 4, 2),
    41175: (1674, 20070, 'M', 4, 2),
    41176: (1674, 20070, 'M', 4, 2),
    41180: (524, 20067, 'M', 4, 2),
    41181: (524, 20067, 'M', 4, 2),
    41182: (524, 20068, 'M', 4, 2),
    41223: (1673, 21206, 'M', 4, 2),
    41224: (1673, 21206, 'M', 4, 2),
    85008: (74, 11238, 'T', 1, 0),
    85009: (74, 11232, 'T', 2, 0),
    85010: (55, 11306, 'T', 1, 0),
    85011: (55, 11300, 'T', 2, 0),
    85012: (53, 11218, 'T', 1, 0),
    85013: (53, 21590, 'T', 1, 0),
    85014: (53, 11212, 'T', 2, 0),
    85015: (53, 21571, 'T', 2, 0),
    85021: (507, 21741, 'M', 1, 0),
    85023: (771, 21703, 'M', 2, 1),
    85084: (4807, 27870, 'M', 1, 1),
    85085: (4807, 27869, 'M', 2, 1),
}
SFC_PHOENIX = (
    (((-0.0024702, -0.9999969, 0.0), (0.9999969, -0.0024702, 0.0), (0.0, 0.0, 1.0), (481.77148, 68.0, 865.0)),
     ((-0.0024702, 0.9999969, 0.0), (-0.9999969, -0.0024702, 0.0), (0.0, 0.0, 1.0), (-481.77148, 68.0, 865.0))),
    (((-0.0024702, -0.9999969, 0.0), (0.9999969, -0.0024702, 0.0), (0.0, 0.0, 1.0), (481.77148, 68.0, 734.0)),
     ((-0.0024702, 0.9999969, 0.0), (-0.9999969, -0.0024702, 0.0), (0.0, 0.0, 1.0), (-481.77148, 68.0, 734.0))),
    (((-0.0024722, -0.9999969, 0.0), (0.9999969, -0.0024722, 1e-07), (-1e-07, 0.0, 1.0), (481.77148, 68.0, 603.0)),
     ((-0.0024722, 0.9999969, 0.0), (-0.9999969, -0.0024722, 1e-07), (1e-07, 0.0, 1.0), (-481.77148, 68.0, 603.0))),
    (((-0.0024722, -0.9999969, 0.0), (0.9999969, -0.0024722, 1e-07), (-1e-07, 0.0, 1.0), (481.77149, 68.0, 472.0)),
     ((-0.0024722, 0.9999969, 0.0), (-0.9999969, -0.0024722, 1e-07), (1e-07, 0.0, 1.0), (-481.77149, 68.0, 472.0))),
    (((-0.0024722, -0.9999969, 0.0), (0.9999969, -0.0024722, 1e-07), (-1e-07, 0.0, 1.0), (481.7715, 68.0, 341.0)),
     ((-0.0024722, 0.9999969, 0.0), (-0.9999969, -0.0024722, 1e-07), (1e-07, 0.0, 1.0), (-481.7715, 68.0, 341.0))),
    (((-0.0024722, -0.9999969, 0.0), (0.9999969, -0.0024722, 1e-07), (-1e-07, 0.0, 1.0), (481.77152, 68.0, 210.0)),
     ((-0.0024722, 0.9999969, 0.0), (-0.9999969, -0.0024722, 1e-07), (1e-07, 0.0, 1.0), (-481.77152, 68.0, 210.0))),
    (((-0.0, -1.0, 0.0), (1.0, -0.0, 0.0), (0.0, 0.0, 1.0), (412.41223, 63.0, -291.0)),
     ((-0.0, 1.0, 0.0), (-1.0, -0.0, 0.0), (0.0, 0.0, 1.0), (-412.41223, 63.0, -291.0))),
    (((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (-0.0, 0.0, 1.0), (412.41223, 63.0, -440.0)),
     ((0.0, 1.0, -0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (-412.41223, 63.0, -440.0))),
    (((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (-0.0, 0.0, 1.0), (412.41223, 63.0, -589.0)),
     ((0.0, 1.0, -0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (-412.41223, 63.0, -589.0))),
    (((0.9999985, -0.001746, 0.0), (0.001746, 0.9999985, 0.0), (-0.0, 0.0, 1.0), (-168.43932, 245.27763, 811.59932)),
     ((-1.0, 9e-07, 0.0), (-9e-07, -1.0, -4e-07), (-0.0, -4e-07, 1.0), (-180.59272, -202.07476, 822.75017))),
    (((0.9999985, -0.001746, 0.0), (0.001746, 0.9999985, 0.0), (-0.0, 0.0, 1.0), (-256.40843, 245.43123, 812.86514)),
     ((-1.0, 9e-07, 0.0), (-9e-07, -1.0, -4e-07), (-0.0, -4e-07, 1.0), (-289.80463, -202.07466, 822.77122))),
    (((0.9999985, -0.001746, 0.0), (0.001746, 0.9999985, 0.0), (-0.0, 0.0, 1.0), (-262.04384, 245.44106, 662.25645)),
     ((-0.9999996, 0.0009245, 0.0), (-0.0009245, -0.9999996, 0.0001159), (1e-07, 0.0001159, 1.0), (-301.67736, -201.99539, 433.71001))),
    (((0.9999985, -0.001746, 0.0), (0.001746, 0.9999985, 0.0), (-0.0, 0.0, 1.0), (-276.51091, 245.46632, 444.40839)),
     ((-1.0, -1e-07, 0.0), (1e-07, -1.0, 0.0002324), (-0.0, 0.0002324, 1.0), (-294.96438, -202.06519, 71.32182))),
    (((0.9999999, -0.0003199, 0.0), (0.0003199, 0.9999998, 0.0005167), (-2e-07, -0.0005167, 0.9999999), (-221.59604, 245.51153, 48.9261)),
     ((-1.0, 1.2e-06, 0.0), (-1.2e-06, -0.9999342, -0.0114748), (-0.0, -0.0114748, 0.9999342), (-207.5954, -196.80986, -539.84871))),
    (((1.0, 0.0002052, -0.0), (-0.0002052, 0.9999999, 0.0004001), (1e-07, -0.0004001, 0.9999999), (-184.02849, 259.2912, -1533.14839)),
     ((-0.9999994, 0.0010965, 0.0), (-0.0010965, -0.9999994, 0.0002111), (2e-07, 0.0002111, 1.0), (-218.20979, -104.98284, -1152.90078))),
    (((0.9999985, 0.001746, -0.0), (-0.001746, 0.9999985, 0.0), (0.0, 0.0, 1.0), (162.90226, 245.26797, 812.92694)),
     ((-1.0, -9e-07, 0.0), (9e-07, -1.0, -4e-07), (0.0, -4e-07, 1.0), (177.48784, -202.07476, 827.35092))),
    (((0.9999985, 0.001746, -0.0), (-0.001746, 0.9999985, 0.0), (0.0, 0.0, 1.0), (248.73535, 245.41783, 811.63672)),
     ((-1.0, -9e-07, 0.0), (9e-07, -1.0, -4e-07), (0.0, -4e-07, 1.0), (282.17864, -202.07467, 824.99621))),
    (((0.9999985, 0.001746, -0.0), (-0.001746, 0.9999985, 0.0), (0.0, 0.0, 1.0), (266.93879, 245.44961, 664.88539)),
     ((-0.9999996, -0.0009245, 0.0), (0.0009245, -0.9999996, 0.0001159), (-1e-07, 0.0001159, 1.0), (301.95542, -201.99464, 437.93347))),
    (((0.9999985, 0.001746, -0.0), (-0.001746, 0.9999985, 0.0), (0.0, 0.0, 1.0), (273.77125, 245.46154, 444.80077)),
     ((-1.0, 1e-07, 0.0), (-1e-07, -1.0, 0.0002324), (0.0, 0.0002324, 1.0), (289.24854, -202.06481, 72.93887))),
    (((0.9999999, 0.0003199, -0.0), (-0.0003199, 0.9999998, 0.0005167), (2e-07, -0.0005167, 0.9999999), (225.06192, 245.51369, 46.89725)),
     ((-1.0, -1.2e-06, 0.0), (1.2e-06, -0.9999342, -0.0114748), (0.0, -0.0114748, 0.9999342), (206.60415, -196.80022, -540.68947))),
    (((1.0, -0.0002063, 0.0), (0.0002063, 1.0, 2e-06), (-0.0, -2e-06, 1.0), (193.30745, 259.30172, -1529.59423)),
     ((-0.9999994, -0.0010965, 0.0), (0.0010965, -0.9999994, 0.0002111), (-2e-07, 0.0002111, 1.0), (226.79984, -104.97369, -1154.16803))),
)


SFC_CHIMERA_NATIVE = dict((key, sfc_matrix(frame)) for number, pair in enumerate(SFC_CHIMERA[:6], 1)
                          for key, frame in zip(sfc_pair_names(number), pair))


# Orthrus owner positions. Rows: right, up, forward, origin.
SFC_ORTHRUS = (
    (((0.9996643, 0.0259102, -0.0), (-0.0259081, 0.9995827, 0.0127734), (0.000331, -0.0127691, 0.9999184), (-0.61572, 20.74723, 247.59775)),
     ((-0.9999997, 0.0007335, 0.0), (-0.0007242, -0.9873184, -0.158751), (-0.0001164, -0.158751, 0.9873187), (0.67876, -10.99174, 74.6557))),
    (((0.9996643, 0.0259102, -0.0), (-0.0259081, 0.9995827, 0.0127734), (0.000331, -0.0127691, 0.9999184), (-0.32436, 21.17705, 214.55331)),
     ((-1.0, -1.4e-06, 0.0), (1.4e-06, -1.0, 1e-07), (-0.0, 1e-07, 1.0), (0.76318, -5.3, -62.46013))),
    (((0.9993754, -0.0353377, 0.0), (0.034446, 0.9741586, 0.2232229), (-0.0078882, -0.2230835, 0.9747674), (-100.12626, 6.56192, 52.86027)),
     ((-0.9988306, -0.0483473, 0.0), (0.0476781, -0.9850047, -0.165809), (0.0080164, -0.1656151, 0.9861579), (-46.32036, -4.72513, 37.09439))),
    (((0.9993754, 0.0353377, -0.0), (-0.034446, 0.9741586, 0.2232229), (0.0078882, -0.2230835, 0.9747674), (99.5042, 6.26194, 54.07338)),
     ((-0.9988306, 0.0483473, 0.0), (-0.0476781, -0.9850047, -0.165809), (-0.0080164, -0.1656151, 0.9861579), (47.08952, -4.80025, 37.31947))),
)


# Rokh owner positions (local groups 1-8). Rows: right, up, forward, origin.
SFC_ROKH = (
    (((2e-07, -1.0, 0.0), (1.0, 2e-07, -0.0), (0.0, 0.0, 1.0), (34.03362, 5.88821, 378.34154)),
     ((2e-07, 1.0, -0.0), (-1.0, 2e-07, -0.0), (-0.0, 0.0, 1.0), (-34.03362, 5.88821, 378.34154))),
    (((0.0, -1.0, 0.0), (1.0, 0.0, -0.0), (0.0, 0.0, 1.0), (34.03362, 5.40726, 300.99727)),
     ((0.0, 1.0, -0.0), (-1.0, 0.0, -0.0), (-0.0, 0.0, 1.0), (-34.03362, 5.40726, 300.99727))),
    (((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (-0.0, 0.0, 1.0), (34.03362, 15.4, 70.8)),
     ((0.0, 1.0, -0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (-34.03362, 15.4, 70.8))),
    (((-0.0, -1.0, 0.0), (1.0, -0.0, 0.0), (-0.0, 0.0, 1.0), (34.03362, 8.4, 34.4)),
     ((-0.0, 1.0, 0.0), (-1.0, -0.0, 0.0), (0.0, 0.0, 1.0), (-34.03362, 8.4, 34.4))),
    (((0.910279, -0.4139954, 0.0), (0.4139954, 0.910279, 4e-07), (-2e-07, -4e-07, 1.0), (97.08289, -23.52822, -327.90378)),
     ((-0.9999994, 0.0010522, 0.0), (-0.0010522, -0.9999994, 3.8e-06), (0.0, 3.8e-06, 1.0), (72.1179, -43.51241, -317.88125))),
    (((0.910279, 0.4139954, -0.0), (-0.4139954, 0.910279, 4e-07), (2e-07, -4e-07, 1.0), (-97.35039, -23.64988, -333.50273)),
     ((-0.9999994, -0.0010522, 0.0), (0.0010522, -0.9999994, 3.8e-06), (-0.0, 3.8e-06, 1.0), (-76.62545, -43.51715, -317.86791))),
    (((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (57.99025, -34.39722, 339.25855)),
     ((-1.0, -0.0, 0.0), (0.0, -1.0, -0.0), (0.0, 0.0, 1.0), (31.4, -102.20595, 254.70433))),
    (((1.0, 0.0, -0.0), (-0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (-55.82081, -34.39722, 336.0291)),
     ((-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (-31.4, -102.20595, 254.22132))),
)


# Generated clearance limits for build 3724492.
SFC_MODELS = {
    582: ('cf1_t1', 8),
    583: ('cf2_t1', 8),
    584: ('cf4_t1', 8),
    585: ('mf1_t1', 8),
    586: ('mf2_t1', 8),
    587: ('mf4_t1', 8),
    588: ('mf3_t1', 6),
    589: ('af4_t1', 8),
    590: ('af5_t1', 8),
    591: ('af6_t1', 8),
    592: ('gf2_t1', 8),
    593: ('gf3_t1', 8),
    594: ('gf4_t1', 8),
    596: ('af1_t1', 6),
    597: ('af3_t1', 8),
    598: ('mf5_t1', 8),
    599: ('mf6_t1', 8),
    601: ('cf5_t1', 6),
    602: ('cf6_t1', 8),
    603: ('cf7_t1', 8),
    605: ('cf3_t1', 8),
    606: ('gf1_t1', 6),
    607: ('gf5_t1', 8),
    608: ('gf6_t1', 8),
    609: ('gf7_t1', 8),
    615: ('sf3_t1', 6),
    617: ('angf6_t1', 6),
    620: ('cc1_t1', 12),
    621: ('cc3_t1', 12),
    622: ('mc1_t1', 12),
    623: ('cc2_t1', 12),
    625: ('ac3_t1', 12),
    626: ('gc3_t1', 12),
    627: ('gc4_t1', 12),
    628: ('ac1_t1', 12),
    629: ('mc2_t1', 12),
    630: ('mc3_t1', 12),
    631: ('mc4_t1', 12),
    632: ('cc4_t1', 12),
    633: ('gc1_t1', 12),
    634: ('gc2_t1', 12),
    635: ('gy1_t1', 12),
    638: ('cb1_t1', 24),
    639: ('mb2_t1', 24),
    640: ('cb2_t1', 24),
    641: ('gb2_t1', 24),
    642: ('ab1_t1', 24),
    643: ('ab2_t1', 24),
    644: ('mb1_t1', 24),
    645: ('gb1_t1', 24),
    648: ('ci1_t1', 12),
    649: ('ci2_t1', 12),
    650: ('gi1_t1', 12),
    651: ('mi1_t1', 12),
    652: ('mi2_t1', 12),
    653: ('mi3_t1', 12),
    654: ('gi2_t1', 12),
    655: ('gi3_t1', 12),
    656: ('gi4_t1', 12),
    657: ('gi5_t1', 12),
    671: ('gt1_t1', 24),
    1944: ('ai1_t1', 12),
    2006: ('ac4_t1', 12),
    2078: ('conf5_t1', 8),
    2161: ('af2_t1', 8),
    2834: ('gf4_tournament', 8),
    2836: ('gc4_tournament', 12),
    2863: ('oreb1_t1a', 12),
    2998: ('oreb1_t1b', 12),
    3514: ('sca1_t1', 24),
    3516: ('af3_ix', 8),
    3532: ('conf3_t1', 8),
    3756: ('soctbc1_t1', 16),
    3764: ('ct1_t1', 24),
    3766: ('mf7_t1', 8),
    4302: ('abc3_t1', 16),
    4306: ('cbc3_t1', 16),
    4308: ('gbc3_t1', 16),
    4310: ('mbc3_t1', 16),
    4363: ('gi4_t1', 12),
    4388: ('gi4_t1', 12),
    11011: ('gc3_t1', 12),
    11172: ('gf5_t2', 8),
    11174: ('gf7_t2', 8),
    11176: ('cf2_t2a', 8),
    11178: ('cf2_t2b', 8),
    11182: ('mf2_t2b', 8),
    11184: ('af4_t2b', 8),
    11186: ('af4_t2a', 8),
    11188: ('af7_t2', 8),
    11190: ('af2_t2', 8),
    11192: ('cf3_t2', 8),
    11194: ('cf4_t2', 8),
    11196: ('mf1_t2a', 8),
    11198: ('mf1_t2c', 8),
    11200: ('gf6_t2b', 8),
    11202: ('gf6_t2a', 8),
    11365: ('af3_t2a', 8),
    11371: ('mf4_t2a', 8),
    11377: ('gf3_t2', 8),
    11379: ('cf7_t2a', 8),
    11381: ('cf7_t2b', 8),
    11387: ('mf7_t2c', 8),
    11393: ('af3_t2b', 8),
    11400: ('mf4_t2b', 8),
    11567: ('at1_t1', 24),
    11936: ('ab1_t1', 24),
    11938: ('ab2_t1', 24),
    11940: ('af7_i', 8),
    11942: ('af7_i', 8),
    11957: ('cc4_t2a', 12),
    11959: ('cc4_t2b', 12),
    11961: ('mc3_t2a', 12),
    11963: ('mc3_t2c', 12),
    11965: ('ac1_t2b', 12),
    11969: ('gc1_t2a', 12),
    11971: ('gc1_t2b', 12),
    11978: ('mc4_t2c', 12),
    11985: ('cc1_t2a', 12),
    11987: ('ac3_t2', 12),
    11989: ('gc2_t2', 12),
    11993: ('cc3_t2', 12),
    11995: ('cc2_t2a', 12),
    11999: ('mc1_t2b', 12),
    12003: ('ac4_t2', 12),
    12005: ('gc3_t2', 12),
    12011: ('cc2_t2b', 12),
    12013: ('mc2_t2c', 12),
    12015: ('mc2_t2a', 12),
    12017: ('ac2_t2b', 12),
    12021: ('gc4_t2b', 12),
    12023: ('gc4_t2a', 12),
    12032: ('cf6_t2', 8),
    12034: ('mf5_t2a', 8),
    12038: ('af5_t2', 8),
    12042: ('gf4_t2a', 8),
    12044: ('gf4_t2b', 8),
    12729: ('ci1_t2', 12),
    12731: ('ci2_t2', 12),
    12733: ('ai2_t2', 12),
    12735: ('mi3_t2c', 12),
    12743: ('gi4_t2', 12),
    12745: ('gi2_t2', 12),
    12747: ('mi2_t2b', 12),
    12753: ('ai1_t2', 12),
    13202: ('gb2_t1', 24),
    16227: ('cbc1_t1', 16),
    16229: ('gbc1_t1', 16),
    16231: ('mbc1_t1', 16),
    16233: ('abc1_t1', 16),
    16236: ('ade1_t1', 10),
    16238: ('cde1_t1', 10),
    16240: ('gde1_t1', 10),
    16242: ('mde1_t1', 10),
    17476: ('oreba3_t1', 12),
    17478: ('oreba2_t1', 12),
    17480: ('oreba1_t1', 12),
    17619: ('cf8_t1', 8),
    17634: ('cc3_t1', 12),
    17636: ('cb1_t1', 24),
    17703: ('af9_t1', 8),
    17709: ('ac4_t1', 12),
    17713: ('mc1_t1', 12),
    17715: ('cc2_t1', 12),
    17718: ('sc1_t1', 12),
    17720: ('angbc1_t1', 12),
    17722: ('gc4_t1', 12),
    17726: ('ab1_t1', 24),
    17728: ('gb2_t1', 24),
    17732: ('mb2_t1', 24),
    17736: ('sb1_t1', 24),
    17738: ('angb1_t1', 24),
    17740: ('gb2_t1', 24),
    17812: ('mf8_t1', 8),
    17841: ('gf8_t1', 8),
    17843: ('gc3_t1', 12),
    17918: ('cb2_t1', 24),
    17920: ('ab2_t1', 24),
    17922: ('ac6_t1', 12),
    17924: ('sf1_t1', 8),
    17926: ('af8_t1', 8),
    17928: ('angf2_t1', 8),
    17930: ('cf7_t1', 8),
    17932: ('angf1_t1', 8),
    19720: ('adn1_t1', 24),
    19722: ('mdn1_t1', 24),
    19724: ('gdn1_t1', 24),
    19726: ('cdn1_t1', 24),
    19744: ('ai2_t1', 12),
    20125: ('ac1_t2a', 12),
    20183: ('afr1_t1', 24),
    20185: ('cfr1_t1', 24),
    20187: ('gfr1_t1', 24),
    20189: ('mfr1_t1', 24),
    22428: ('ab2_t2', 24),
    22430: ('gb1_t2', 24),
    22436: ('cb2_t2', 24),
    22440: ('mb1_t2b', 24),
    22442: ('gbc2_t2', 16),
    22444: ('mbc2_t2', 16),
    22446: ('cbc1_t2b', 16),
    22448: ('abc2_t2', 16),
    22452: ('ade1_t2', 10),
    22456: ('mde1_t2c', 10),
    22460: ('gde1_t2', 10),
    22464: ('cde1_t2', 10),
    22466: ('gbc1_t2a', 16),
    22468: ('mbc1_t2c', 16),
    22470: ('cbc2_t2', 16),
    22474: ('abc1_t2a', 16),
    22544: ('oreba3_t2', 12),
    22546: ('oreba1_t2', 12),
    22548: ('oreba2_t2', 12),
    22852: ('mca1_t1', 24),
    23757: ('aca2_t1', 24),
    23773: ('mt1_t1', 24),
    23911: ('gca2_t1', 24),
    23913: ('gca1_t1', 24),
    23915: ('cca1_t1', 24),
    23917: ('cca2_t1', 24),
    23919: ('aca1_t1', 24),
    24483: ('mca2_t1', 24),
    24688: ('cb3_t1', 24),
    24690: ('gb3_t1', 24),
    24692: ('ab3_t1', 24),
    24694: ('mb3_t1', 24),
    24696: ('abc2_t1', 16),
    24698: ('cbc2_t1', 16),
    24700: ('gbc2_t1', 16),
    24702: ('mbc2_t1', 16),
    26840: ('cb1_t1', 24),
    26842: ('mb2_t1', 24),
    28352: ('orecs1_t1', 24),
    28606: ('orefr1_t1', 24),
    28659: ('ab1_t2', 24),
    28661: ('gb2_t2', 24),
    28665: ('mb2_t2a', 24),
    28710: ('cb1_t2', 24),
    28844: ('cfr1_t2', 24),
    28846: ('mfr1_t2', 24),
    28848: ('gfr1_t2', 24),
    28850: ('afr1_t2', 24),
    29248: ('af7_t1', 8),
    29336: ('mc4_t1', 12),
    29337: ('ac3_t1', 12),
    29340: ('cc1_fn', 12),
    29344: ('gc2_t1', 12),
    29986: ('asc1_t3', 12),
    32207: ('mf4_xviii', 8),
    32209: ('mc2_vii', 12),
    32305: ('ab2_t1', 24),
    32307: ('gb1_t1', 24),
    32309: ('cb2_t1', 24),
    32311: ('mb1_t1', 24),
    32788: ('cf7_x', 8),
    32790: ('cc1_x', 12),
    32811: ('gi4_t1', 12),
    32872: ('gde2_t1', 10),
    32874: ('ade2_t1', 10),
    32876: ('cde2_t1', 10),
    32878: ('mde2_t1', 10),
    33079: ('af1_t1', 6),
    33081: ('cf5_t1', 6),
    33083: ('gf1_t1', 6),
    33151: ('gbc1_t1', 16),
    33153: ('cbc2_t1', 16),
    33155: ('abc2_t1', 16),
    33157: ('mbc2_t1', 16),
    33395: ('angc1_xi', 12),
    33397: ('angf1_xi', 8),
    33468: ('soef1_t1', 8),
    33470: ('soec1_t1', 12),
    33472: ('soeb1_t1', 24),
    33553: ('soec1_t1', 12),
    33673: ('cf2_xii', 8),
    33675: ('cc2_xii', 12),
    33697: ('oref1_t2b', 8),
    33816: ('morf1_t1', 8),
    33818: ('morc1_t1', 12),
    33820: ('morb1_t1', 24),
    34317: ('ade3_t3', 10),
    34328: ('orecs2_t1', 24),
    34562: ('mde3_t3', 10),
    34590: ('gy1_t1', 12),
    34828: ('cde3_t3', 10),
    35683: ('gde3_t3', 10),
    35779: ('sf2_xiii', 8),
    35781: ('sc1_xiii', 12),
    37135: ('oref1_t2c', 8),
    37453: ('af2_t1', 8),
    37454: ('mf7_t1', 8),
    37455: ('cf4_t1', 8),
    37456: ('gf7_t1', 8),
    37457: ('af5_t2b', 8),
    37458: ('cf1_t2', 8),
    37459: ('gf2_t2', 8),
    37460: ('mf6_t2', 8),
    37480: ('mde2_t2', 10),
    37481: ('ade2_t2', 10),
    37482: ('cde2_t2', 10),
    37483: ('gde2_t2', 10),
    37604: ('afaux1_t1', 24),
    37605: ('cfaux1_t1', 24),
    37606: ('mfaux1_t1', 24),
    37607: ('gfaux1_t1', 24),
    42124: ('gdn1_t1', 24),
    42125: ('gca1_t1', 24),
    42126: ('gt1_t1', 24),
    42241: ('at1_t1', 24),
    42242: ('afaux1_t1', 24),
    42243: ('adn1_t1', 24),
    42244: ('oreb1_t1c', 24),
    42245: ('ac6_xiv', 12),
    42246: ('af8_xiv', 8),
    42685: ('soctde1_t1', 10),
    44993: ('conf1_t1', 8),
    44995: ('conc1_t1', 12),
    44996: ('conb1_t1', 24),
    45530: ('gf3_t2', 8),
    45531: ('gc1_t1', 12),
    45534: ('conc1_t2b', 12),
    45645: ('cfaux1_t1', 24),
    45647: ('cdn1_t1', 24),
    45649: ('ct1_t1', 24),
    47269: ('tgf01_t1', 8),
    47270: ('tgc01_t1', 12),
    47271: ('tgb01_t1', 24),
    47466: ('soctb1_t1', 24),
    48635: ('tgc01_t1', 12),
    48636: ('tgf01_t1', 8),
    49710: ('tgde01_t1', 10),
    49711: ('tgbc01_t1', 16),
    49712: ('tgc02_t1', 12),
    49713: ('tgc02_t2', 12),
    52250: ('tgf01_t2', 8),
    52252: ('tgc01_t2', 12),
    52254: ('tgde01_t2', 10),
    52907: ('tgdn01_t1', 24),
    54731: ('uwf01_t1', 8),
    54732: ('uwc01_t1', 12),
    54733: ('uwb01_t1', 24),
    60764: ('morc1_xvii', 12),
    60765: ('morf1_xvii', 8),
    72811: ('mbc1_t1', 16),
    72812: ('cbc1_t1', 16),
    72869: ('gbc2_t1', 16),
    72872: ('abc1_t1', 16),
    72903: ('mf2_t1', 8),
    72904: ('cf3_t1', 8),
    72907: ('af7_t1', 8),
    72913: ('gf5_t1', 8),
    73787: ('mdn1_fn', 24),
    73789: ('ade1_fn', 10),
    73790: ('adn1_fn', 24),
    73792: ('gdn1_fn', 24),
    73793: ('cdn1_fn', 24),
    73794: ('mde1_fn', 10),
    73795: ('cde1_fn', 10),
    73796: ('gde1_fn', 10),
    74141: ('mf4_xviii', 8),
    74316: ('mc2_vii', 12),
    77114: ('soctf2_t1', 8),
    77281: ('gdn1_fn', 24),
    77283: ('adn1_fn', 24),
    77284: ('cdn1_fn', 24),
    77288: ('mdn1_fn', 24),
    77726: ('gc4_tournament', 12),
    78333: ('angde1_t1', 10),
    78366: ('cbc2_t1', 16),
    78367: ('cde2_t1', 10),
    78369: ('angbc2_t1', 16),
    78414: ('gf4_tournament', 8),
    78576: ('angt1_t1', 24),
    81008: ('uwi01_t1', 12),
    81040: ('uwfr01_t1', 24),
    81046: ('uwi01_t2a', 12),
    81047: ('uwi01_t2b', 12),
    85062: ('conf1_xx', 8),
    85086: ('deabc1_t1', 16),
    85087: ('deade1_t1', 10),
    85229: ('conc1_xx', 12),
    85236: ('conb1_xx', 24),
    87381: ('angdn1_t1', 24),
    88001: ('tgb01_t2', 24),
    89240: ('orede1_t1', 10),
    89607: ('soebc1_t1', 16),
    89647: ('orede1_fn', 10),
    89649: ('orede1_t2b', 10),
    89807: ('cbc3_xxi', 16),
    89808: ('cde3_xxi', 10),
    91174: ('orede1_t2c', 10),
    91775: ('ade2_fn', 10),
    91849: ('gde2_fn', 10),
    91857: ('cde2_fn', 10),
    91858: ('mde2_fn', 10),
    92282: ('gy1_t1', 12),
    92283: ('gy1_t1', 12),
    92284: ('gy1_t1', 12),
    92822: ('aca2_t2', 24),
    92823: ('cca1_t2', 24),
    92824: ('gca2_t2', 24),
    92825: ('mca2_t2', 24),
    95629: ('abc3_fn', 16),
    95630: ('cbc3_fn', 16),
    95631: ('gbc3_fn', 16),
    95632: ('mbc3_fn', 16),
    95741: ('abc4_t1', 16),
    97793: ('af2_xxii', 8),
    97904: ('ac1_xxii', 12),
}
_layouts = (
    (((1,0),(2,0),(3,0),(4,0)),(0,0,0,0,0,0)),
    (((1,0),(2,0),(3,0),(4,0),(5,0),(6,0),(7,0),(8,0)),(40003,581142,546018,511749,554807,519423,483947,543249,507959,473507,517398,481867,446238,35999,71249,33448,63723,98045,35253,28018,33711,63987,54643,28304,34906,35980,72023,36046)),
    (((1,0),(2,0),(3,0),(4,3),(5,3),(6,0),(7,3),(8,3),(21,0),(22,0),(23,0)),(270536,533628,0,0,270536,0,270536,270536,270536,270536,264459,0,0,0,264459,0,0,0,0,264459,0,0,0,0,264459,264459,264459,0,270536,0,0,0,0,0,0,0,0,264459,264459,264459,270536,0,1222081,1222081,1222081,264459,264459,264459,264459,0,0,0,0,0,0)),
    (((1,0),(2,2),(3,2),(4,2)),(4326,5107,17148,17334,5063,4508)),
    (((1,0),(2,3),(3,3),(4,3),(5,3),(6,3),(7,3),(8,3)),(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0)),
    (((1,2),),()),
    (((1,2),(2,2)),(62712,)),
    (((1,2),(2,2)),(63499,)),
    (((1,2),(2,2)),(64087,)),
    (((1,2),(2,2),(3,2)),(11220,41426,62417)),
    (((1,2),(2,2),(3,2)),(29903,24502,56501)),
    (((1,2),(2,2),(3,2)),(29903,24572,56501)),
    (((1,2),(2,2),(3,2)),(34832,84448,49616)),
    (((1,2),(2,2),(3,2)),(48630,78746,68434)),
    (((1,2),(2,2),(3,2)),(54912,54247,54287)),
    (((1,2),(2,2),(3,2)),(54912,54247,54823)),
    (((1,2),(2,2),(3,2)),(55923,48304,104220)),
    (((1,2),(2,2),(3,2)),(62187,88965,76302)),
    (((1,2),(2,2),(3,2)),(84394,134564,78204)),
    (((1,2),(2,2),(3,2)),(124508,52987,183405)),
    (((1,2),(2,2),(3,2)),(171322,173420,184517)),
    (((1,2),(2,2),(3,2)),(238016,238217,40636)),
    (((1,2),(2,2),(3,2),(4,2)),(0,0,0,0,0,0)),
    (((1,2),(2,2),(3,2),(4,2)),(3324,7218,21115,2787,24651,19950)),
    (((1,2),(2,2),(3,2),(4,2)),(4377,5105,17078,17221,5057,4508)),
    (((1,2),(2,2),(3,2),(4,2)),(4973,9928,21620,11051,21303,25109)),
    (((1,2),(2,2),(3,2),(4,2)),(6748,23515,8084,21980,5434,17467)),
    (((1,2),(2,2),(3,2),(4,2)),(7617,1457,21604,21290,1433,7104)),
    (((1,2),(2,2),(3,2),(4,2)),(7966,15261,23189,7547,15555,8009)),
    (((1,2),(2,2),(3,2),(4,2)),(8733,11237,14264,14278,11242,8855)),
    (((1,2),(2,2),(3,2),(4,2)),(9320,16157,8751,16157,8751,12515)),
    (((1,2),(2,2),(3,2),(4,2)),(9971,8779,13279,13332,8817,9991)),
    (((1,2),(2,2),(3,2),(4,2)),(10261,9234,10272,10411,8166,4038)),
    (((1,2),(2,2),(3,2),(4,2)),(10831,7244,7234,7621,7628,7143)),
    (((1,2),(2,2),(3,2),(4,2)),(11022,12503,12013,2816,21700,22375)),
    (((1,2),(2,2),(3,2),(4,2)),(12613,8415,7521,8106,5167,7886)),
    (((1,2),(2,2),(3,2),(4,2)),(12673,22469,26022,25853,22469,12677)),
    (((1,2),(2,2),(3,2),(4,2)),(13152,23173,31007,23173,27670,14491)),
    (((1,2),(2,2),(3,2),(4,2)),(15563,31446,74400,15882,60188,46583)),
    (((1,2),(2,2),(3,2),(4,2)),(15563,31446,74562,15882,60388,46841)),
    (((1,2),(2,2),(3,2),(4,2)),(17106,10091,13596,10041,13580,8709)),
    (((1,2),(2,2),(3,2),(4,2)),(19076,28370,50666,12098,32165,25877)),
    (((1,2),(2,2),(3,2),(4,2)),(19917,7081,21138,21138,7081,19917)),
    (((1,2),(2,2),(3,2),(4,2)),(20713,21512,18241,13546,14391,11912)),
    (((1,2),(2,2),(3,2),(4,2)),(20960,6435,18539,20851,7286,18485)),
    (((1,2),(2,2),(3,2),(4,2)),(21190,10136,15877,22911,8917,13215)),
    (((1,2),(2,2),(3,2),(4,2)),(22518,5684,26910,16841,4432,21234)),
    (((1,2),(2,2),(3,2),(4,2)),(22635,44155,66778,21520,44142,22622)),
    (((1,2),(2,2),(3,2),(4,2)),(26785,21151,21147,21151,21147,16293)),
    (((1,2),(2,2),(3,2),(4,2)),(27802,43302,11481,15909,29765,43321)),
    (((1,2),(2,2),(3,2),(4,2)),(40103,40732,47211,14799,7225,7573)),
    (((1,2),(2,2),(3,2),(4,2)),(41758,34174,11863,12469,31622,22469)),
    (((1,2),(2,2),(3,2),(4,2)),(42571,34111,47885,16727,20949,13712)),
    (((1,2),(2,2),(3,2),(4,2)),(44371,28674,5530,12675,10975,26781)),
    (((1,2),(2,2),(3,2),(4,2)),(51179,7899,21487,48170,29715,19215)),
    (((1,2),(2,2),(3,2),(4,2)),(51179,7899,21487,48170,29746,19215)),
    (((1,2),(2,2),(3,2),(4,2)),(95903,49504,136480,49504,49504,97457)),
    (((1,2),(2,2),(3,2),(4,2)),(615814,1233666,650555,617852,130619,593894)),
    (((1,2),(2,2),(3,2),(4,2),(5,0),(6,0)),(84386,64951,90610,51810,87317,90610,64951,51810,22432,39457,99899,107540,99899,86781,46030)),
    (((1,2),(2,2),(3,2),(4,2),(5,2)),(6771,10321,10333,31505,7518,7535,39110,5436,5338,5337)),
    (((1,2),(2,2),(3,2),(4,2),(5,2)),(7637,7943,7959,31505,12180,12191,23497,5436,5338,5337)),
    (((1,2),(2,2),(3,2),(4,2),(5,2)),(12619,14728,26444,33927,3187,17728,6463,16619,6363,11582)),
    (((1,2),(2,2),(3,2),(4,2),(5,2)),(13045,10925,11007,11007,7551,7546,7546,8526,8526,0)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(5095,10592,29409,30185,31925,5497,30185,30055,29399,31925,29399,32304,5095,10592,5497)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(13021,16931,10736,33855,146424,20706,16961,35534,148419,12307,16924,162254,20293,149243,18410)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(13835,161152,149484,45472,33419,149263,137997,31583,19531,13573,123810,133205,113658,122519,11085)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(16149,15119,22100,19854,147776,16375,14354,26224,162446,16252,13768,151031,17015,159665,152470)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(16387,32820,91824,90566,134762,16435,88491,90101,144014,88216,92676,154511,15949,101440,86118)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(16940,15375,23477,33878,146460,18093,46069,16938,162297,23083,31520,149281,36376,158952,109744)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(17001,40766,23725,23588,30501,40693,23690,23689,21199,22514,64203,22419,47850,44920,38225)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(22570,57525,49472,52034,45656,49320,50323,47805,23086,21305,14009,50930,15129,60642,53907)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(22611,22926,46467,46467,63275,15988,32393,32619,85220,39259,39192,84445,21432,85703,85703)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(26392,46277,59371,73321,113856,69996,84215,98740,138236,15204,30457,70080,15253,59603,49300)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(27010,35427,22528,48254,169652,23037,35632,48929,169806,27523,53898,199339,54406,199450,38261)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(33439,73285,66943,32020,23478,97507,106852,31466,40420,47835,31868,60967,54406,69598,40309)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(33439,73285,66943,32162,23478,97507,106852,29380,40420,47835,31868,60967,54406,69598,38896)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(34846,19220,39795,221177,204485,39795,19220,221177,204485,34846,238578,221559,238578,221559,18966)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(36448,59145,74039,37754,74389,66523,81596,26740,88474,15498,25424,23590,38217,15376,36654)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(52317,40392,28292,59710,37441,28292,40392,37441,61647,30992,45125,47807,45123,36908,53216)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(57529,116158,176979,718566,757058,58633,119453,772538,811234,60821,828038,866894,886037,925020,39352)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(80012,13791,87679,27312,96281,81067,12816,109760,25544,87581,13521,95215,114835,12728,118978)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(89972,16057,100343,31962,111087,96810,12816,103327,25544,106085,16130,115887,111281,12728,119922)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(112079,88533,31852,94137,57956,31311,88162,57555,94123,46756,57656,57722,73944,74131,46918)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2)),(115950,14512,123933,129352,40369,129112,13306,27252,92734,124026,116313,40423,13080,103740,92896)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2)),(41849,86596,129088,173545,1459612,1473966,43301,86852,130235,1472587,1488112,42495,86935,1487333,1487491,43385,1488622,1473014,1473674,1459282,46092)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(1203,2645,4139,5651,7096,8552,10051,1441,2936,4448,5892,7349,8848,1376,3006,4451,5907,7406,1511,2956,4412,5911,1226,2406,3535,1180,2308,1128)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(6751,14181,21107,9592,9077,14857,21083,7432,14356,9070,9917,10501,15409,6927,14973,10520,9595,10647,21129,15353,10616,9948,6813,14305,21269,7412,14372,6964)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(7321,91376,84121,90562,108603,9545,12181,91192,83781,90229,108682,12340,9806,19054,19575,18500,92827,92675,6413,26249,88969,88969,21686,94716,94716,109339,109421,7438)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(10897,8811,9010,35811,50422,50493,24614,8908,26297,26327,40176,40210,39638,17821,46949,51286,55846,31730,27621,15755,31845,18733,31439,15755,117857,10052,47000,37053)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11428,10853,26270,26339,40154,40199,17016,10026,18222,18222,29904,29904,36004,35625,35625,50332,50332,26599,27621,11554,31827,100620,31827,11554,100620,27687,112021,112021)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11449,22976,34504,46020,57529,71099,82156,11527,23054,34570,46079,59659,70714,11527,23043,34552,48148,59198,11516,23025,36645,47686,11508,25177,36195,13796,24735,11064)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11545,23095,34459,46285,57744,71042,82307,11549,22913,34739,46198,59507,70769,11364,23190,34648,47973,59230,11826,23284,36634,47881,11458,24857,36081,13530,24672,11272)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11702,23700,89416,76681,115164,102304,95109,11702,88144,88144,113868,113868,106371,76682,89417,102304,115164,95123,12998,26083,13086,35660,13085,26084,35699,13012,34194,34236)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11707,23356,34609,8912,1498,1173,6302,11649,22902,82976,76485,76603,81679,11214,76870,70828,70981,75900,72309,66893,67085,71601,7749,7749,2061,1538,5200,5165)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11707,23356,34609,10333,11780,9608,5425,11649,22902,84179,85291,79869,80158,11215,77889,78838,73852,74057,73107,73859,69458,69650,1767,3122,3031,4008,3861,5394)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(11707,23356,34609,34609,1498,1173,6302,11649,22902,22902,76485,76603,81679,11214,11214,70828,70981,75900,0,66893,67085,71601,66893,67085,71601,1538,5200,5165)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(13523,248731,258145,11871,29004,32030,41548,235892,245798,29004,11871,41548,32030,35375,99049,67957,103679,75191,100744,63862,97427,63310,22052,15629,30332,30332,15629,22052)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(14869,29318,22420,26694,36094,121376,126967,14448,26446,22408,26121,127050,134036,36252,26856,22429,133923,142063,13692,27478,122300,133904,13786,130041,140127,138768,147415,14633)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(16251,32030,105144,123764,43224,43151,143815,15778,118284,137818,43943,43872,158453,131708,151882,49973,49910,172941,20297,91326,78214,26289,113513,92298,23028,37000,136145,109555)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(17751,41955,60763,73293,9071,54318,33925,77443,70706,85406,18714,68009,110282,15848,14894,66398,16040,26498,30718,59140,16667,25897,75287,52517,85851,56698,112069,42448)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(18648,39530,60516,31712,42447,144281,144281,20882,41874,44510,30340,162192,162192,20998,62334,27306,182493,182493,77091,37696,203159,203159,29029,136551,136551,182252,182252,3267)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(19827,43597,62557,65923,65774,54240,54295,23770,42779,51905,52281,46265,46819,18493,42462,42939,47859,48006,41655,41921,54614,54757,58408,15533,54611,58050,15533,58408)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(19948,10136,25305,30015,22190,36943,30626,25256,10073,22198,29923,30591,37158,19959,30597,20029,25196,37146,19926,30603,37118,25238,14689,29625,9934,9790,29532,16550)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(20673,76855,70764,85356,10564,70872,120757,90189,82343,99463,21794,79202,128434,18457,17346,77327,18681,30860,35774,68874,19411,30160,87678,61160,99981,66030,130514,49435)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(21044,42067,63092,84064,55603,55568,214262,20994,41976,62979,58853,58753,194895,20981,41984,68658,68617,175996,20972,82705,82699,157604,99277,99220,139998,65055,199338,199304)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(21413,42841,63950,85416,106879,71199,56678,21428,42537,64003,85466,55553,45529,21109,42574,64038,44939,43018,21465,42929,43206,50294,21463,51238,64294,65614,81604,19703)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(24596,34594,74461,69278,332094,103928,381912,25050,34695,283143,69449,332854,104238,24814,34714,282447,69406,332265,233278,34782,282989,69617,24355,34704,74173,25357,34853,24461)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(24997,9478,27239,129890,117367,105092,92705,27307,9478,129915,117383,105267,92558,24997,120549,108059,95829,83508,120574,108075,96003,83358,12712,25064,37903,12343,25190,12684)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(27179,70037,74076,18856,33875,40538,33432,71913,69838,27326,36261,32812,19610,16595,50952,36948,40049,53374,54123,40190,35105,49856,14011,21130,19347,12730,20789,13776)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(27342,70099,75367,17995,35133,39927,34453,71839,69896,29756,41012,26636,16200,19255,50126,35375,39815,57564,55886,42375,37477,53601,14742,23097,26474,19063,31560,9749)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(29446,54897,64285,76945,191095,191354,40502,25535,35254,48159,162699,163170,61385,10254,22985,137801,138188,84057,12922,127942,128158,92494,112245,113671,103342,7006,9068,9064)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(30625,44409,7994,192345,226793,247257,11739,29002,24315,160046,194495,215075,20724,25713,122997,157439,178438,53070,123578,157807,176360,42187,34245,52804,101272,18558,66826,28478)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(31374,20869,23765,35946,54410,92619,88373,23727,21027,54279,35779,88414,92536,39267,35224,37906,69391,80035,38009,35405,80107,69308,33637,34218,53691,53600,33951,28413)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(32492,68262,40465,52755,75623,72938,74481,36039,50301,41615,50748,77933,77893,79676,58485,43226,42879,42824,30020,63165,58277,59603,33641,87240,88133,74205,74107,29286)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(32492,68262,40465,52755,75623,72938,105743,36039,50301,41615,50748,77933,137385,79676,58485,43226,42879,172844,30020,63165,58277,106369,33641,87240,135879,74205,167240,63657)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(32502,29471,43906,58818,67286,88592,94509,43993,29521,67372,58908,94373,88752,32500,29371,43775,58968,67474,43840,29362,67399,59206,32479,29558,43999,44043,29843,32504)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(32748,23249,21888,53403,59552,82712,83976,21888,23249,59552,54248,83976,82342,38130,42702,48564,69598,75470,49588,42702,77425,69598,20971,26896,34501,33083,26896,21417)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(34300,69069,159787,198587,237416,276715,315846,35353,126414,165278,204192,243559,282778,92546,130759,169388,208628,247740,39804,79371,119130,158696,39534,79325,118860,39457,79326,39521)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(34312,68591,102487,36217,36095,57975,87569,34278,68174,39580,36136,34847,55092,33895,64595,39678,35913,34217,95185,64426,39806,35920,34094,67573,101094,33461,66982,33521)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(34879,109597,179286,72487,127782,111945,95142,74720,187474,93460,112079,126538,72700,54799,124535,70464,91736,79175,70604,93444,70251,125802,77320,40077,66122,64694,40077,43126)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(34879,109597,179286,72494,127782,111945,95142,74720,187474,93465,112079,126539,72701,54799,124539,70465,91737,79175,70604,93444,70252,125802,77320,40077,66122,64694,40077,43126)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(36160,136244,172129,281880,309809,34165,203518,100115,135986,247445,275051,70083,170237,35903,157388,182709,169878,86837,128223,151547,205776,70413,29054,314136,139698,342291,139634,233676)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(36160,136244,172129,306851,281880,309809,34165,100115,135986,272146,247445,275051,70083,35903,177197,157388,182709,169878,145653,128223,151547,205776,118309,115314,338180,29054,314136,342291)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(36478,7049,35245,7970,43666,10899,42839,35581,7050,43883,7927,42985,10996,38516,7109,43136,7947,46007,42724,7010,46249,8165,52594,7079,49985,50254,7064,54642)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(36507,69131,22109,43793,74130,51438,61504,32781,41994,19576,39686,84680,95533,72798,37338,20907,116597,127600,38597,71392,45055,56226,32809,83401,94619,116032,127258,11229)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(38507,45699,38507,45699,33416,30190,22335,10258,10701,14824,9269,14158,22404,14824,10701,8961,22268,20986,10258,14158,9269,23923,22268,19528,27158,10701,17887,8085)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(41459,90972,99916,485524,487371,485502,499052,99906,90815,449534,451516,449381,540356,41449,485646,487440,485384,499052,449668,451594,449257,540356,57055,110172,957294,52884,955735,957322)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(41533,37675,69864,67708,99095,97562,23849,17216,30061,34642,59997,62418,38720,34642,30061,62418,59997,38720,17216,29889,34475,68191,34475,29889,68191,17216,97897,97897)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(45003,89768,134854,39757,60919,99854,142120,44764,89851,59342,39763,61247,99710,45086,97317,58998,39788,61310,139691,97187,58741,39778,45229,90664,135511,45435,90282,44847)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(47266,358288,403991,449096,493927,669306,716648,313945,358991,403634,448107,622181,669499,47870,94763,141267,335479,382316,46894,93403,288867,335430,46514,243568,289717,199058,244564,47547)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(50199,17931,56971,111581,121481,82692,41376,56731,17992,111782,121491,82576,41888,55299,130986,139773,99132,20032,131288,139904,99156,20577,16877,40870,149305,42979,157178,115492)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(53577,107155,160732,214309,267886,324335,379859,53577,107154,160731,214308,270757,326281,53577,107154,160731,217180,272704,53577,107154,163603,219127,53577,110026,165549,56449,111972,55523)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(56475,60020,64816,70532,77024,15301,9475,9414,18944,28402,37908,56927,54397,9530,18988,28494,61178,56493,9458,18964,66569,60062,9505,72764,64806,79638,70537,19179)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(61075,204923,213831,35383,70584,113643,129015,213831,204923,70584,35383,129015,113643,61075,169540,180206,91280,109828,180206,169540,109828,91280,61075,78259,99271,99271,78259,61075)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(64509,30295,143582,133328,56312,56942,31182,56515,133507,143482,30716,31181,56792,118132,105508,70272,56116,33648,23618,105315,163746,172458,117721,172345,163570,33635,55948,40362)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(66782,22476,44910,113296,94808,97826,58378,44306,21872,164904,143941,38526,114021,22433,129192,109349,76471,75165,146705,126123,56094,94252,21261,200279,55929,179471,38605,147872)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(66782,22476,44910,113411,95002,98194,58916,44306,21872,164986,144075,39480,114306,22433,129288,109519,76927,75573,146796,126268,56745,94593,21254,200298,55999,179406,37969,147864)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(66831,31125,76193,51497,55857,58009,84448,76193,31125,55857,51497,58009,84448,72277,30446,35465,51926,67575,35465,30446,51926,67575,14432,58101,121485,58101,121485,78557)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(70566,34435,78642,72708,102340,111353,132445,79550,34318,101814,72440,131710,111063,71341,38281,81241,76925,104743,80912,38123,104291,76751,71564,38097,80762,80653,38090,72028)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(72898,158554,244911,165837,223244,561279,389722,85656,1901695,2098641,150345,2153255,2328989,1713552,1897859,64689,1859632,2041601,80008,1520984,306384,166684,1700914,109002,229999,1641894,1823839,122173)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(85348,18330,50371,44707,74859,55970,49496,72234,91776,94586,102960,50299,62452,46491,60521,55932,63211,46245,15387,54003,94577,55642,67985,55924,83113,89286,55179,52985)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(87128,87128,174257,262376,350495,437623,526732,174257,261386,349504,437623,524752,613861,87128,175247,263366,350495,439603,88118,176237,263366,352475,88118,175247,264356,87128,176237,89108)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(154983,1124362,683629,663678,656461,661704,679542,1133596,804834,774788,755331,746851,749192,888396,948319,1012405,1078872,1150769,93049,184718,273964,366446,91669,180914,273396,89245,181727,92482)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(155657,155656,169685,169685,1217522,1217522,1329548,160996,16686,161858,940236,926290,1079106,161858,16686,926290,940236,1079106,157588,682310,665203,862793,665205,682369,862817,131878,116384,116384)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(258692,573427,735350,956234,770944,357039,438003,737388,572922,772401,957478,430189,355000,234560,174954,257649,1096042,1071655,258967,177503,1071309,1102831,749696,1290295,1334942,1327425,1290101,174135)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(302381,340852,29571,59923,369811,313384,401146,642716,306361,312682,671574,113168,703436,337219,336807,29149,637952,62929,30361,365887,306497,398758,364968,301647,399224,665785,37931,700586)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(514434,43550,538486,372503,345957,95849,459025,538384,40353,208140,470203,368958,99014,535187,375858,382100,89703,457309,213354,495322,371774,90650,297898,171920,160513,274804,184948,297117)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(779575,779506,678223,678137,796936,796222,965019,132742,392154,494989,748749,749156,288011,349792,349792,1418579,1438237,331398,575911,1420538,1311363,510827,1311097,1419440,510713,401439,756354,756756)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(1249780,564040,684563,1160683,1143677,1146801,1146801,685740,565217,263348,266171,222120,222120,120522,625383,609620,604146,604146,518956,504046,494440,494440,13076,47653,47653,48917,48917,94726)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(1665809,34893,1663874,71416,1662826,102366,1662631,1664042,32355,1663034,67095,1662831,102955,1662784,36522,1662465,67472,1663023,1662486,34740,1662885,70601,1662930,30950,1664275,1663975,35861,1665985)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(11,0),(12,0),(13,0),(14,0)),(12673,22469,26022,45737,47399,238277,322714,314580,373717,292567,369388,25853,22469,47583,45737,236523,325746,313267,376347,286377,375550,12677,22897,26439,239641,325358,303534,366171,286782,366424,26421,22897,237857,328417,302342,368736,280546,372595,12676,243164,329741,293828,359615,282721,364784,241491,332652,292335,362394,276279,371023,108640,114317,157441,45312,137332,152921,113696,134997,47286,102076,132543,178958,182432,130098,150946)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(11,1),(12,1),(13,1),(14,1),(15,1),(16,1)),(12673,22469,26022,45737,47399,238277,322714,314580,373717,292567,369388,286445,366328,25853,22469,47583,45737,236523,325746,313267,376347,286377,375550,280120,372537,12677,22897,26439,239641,325358,303534,366171,286782,366424,282515,364786,26421,22897,237857,328417,302342,368736,280546,372595,276150,371003,12676,243164,329741,293828,359615,282721,364784,280393,364650,241491,332652,292335,362394,276279,371023,273916,370874,108640,114317,157441,45312,137332,68017,146123,152921,113696,134997,47286,144212,68760,102076,132543,178958,147921,190229,182432,130098,193721,144994,150946,24419,152906,152751,23429,150943)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(11,1),(12,1),(13,1),(14,1),(15,1),(16,1)),(783406,44667,785966,76737,789335,73560,436109,515171,247324,471126,464929,542228,540797,783365,44869,784898,76107,470808,47502,316879,582013,342735,336044,269777,264385,783360,31844,784945,72901,426366,507837,233829,461749,458082,546884,541934,783046,31238,463838,54471,307968,578071,332698,329538,282680,270470,783337,87837,422115,504919,229031,457574,455793,552427,544997,461616,76696,305657,577464,329234,328661,295601,279125,60018,157160,136990,157957,159640,249480,225733,99082,194352,121678,123855,206291,176980,282853,89370,89288,146922,106303,252888,251637,347329,333300,27170,185835,151739,163927,133033,42986)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(11,1),(12,1),(13,1),(14,1),(15,1),(16,1),(17,1),(18,1)),(39137,247946,246047,237409,235426,76080,107921,320068,165911,296910,152841,217585,84953,196025,90505,246047,247945,235425,237409,36942,77214,165121,321133,151726,298534,84793,219129,90882,197469,25086,31877,40564,145228,144702,132692,120980,161258,149321,217373,211679,244352,238480,40564,31877,144702,145228,122097,131640,151031,159605,213375,215702,240162,242694,25086,131305,130722,136866,125575,164269,152681,214992,209200,242778,236839,130722,131304,126621,135876,154242,162753,210949,213270,238561,241081,40272,93415,411641,98978,386731,102714,311369,129655,286128,410521,93548,385032,98875,309680,101116,284486,128041,408630,29034,382090,102625,316758,126253,289085,381549,28415,316129,102161,288488,125761,354749,80234,290340,101340,262497,290283,80393,262472,101459,219397,28060,192438,192478,28088,165234)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(11,2),(12,2),(13,2),(14,2)),(39137,247946,246047,237409,235426,76080,107921,217585,84953,196025,90505,246047,247945,235425,237409,36942,77214,84793,219129,90882,197469,25086,31877,40564,145228,144702,132692,120980,161258,149321,40564,31877,144702,145228,122097,131640,151031,159605,25086,131305,130722,136866,125575,164269,152681,130722,131304,126621,135876,154242,162753,40272,93415,311369,98978,286128,309680,93548,284486,98875,219397,28060,192438,192478,28088,165234)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(11,2),(12,2),(13,2),(14,2),(15,2),(16,2),(17,2),(18,2)),(72163,49433,89060,168550,178560,338435,342043,170553,197745,272703,299777,159842,185655,259042,285674,89725,49433,180366,170014,343781,340026,172849,199050,274640,301627,162387,188065,261416,287764,67238,35016,66942,166345,173121,38321,42486,102541,128180,58686,52647,93749,117195,66723,34492,175741,169042,37918,43363,104737,130492,57191,53069,95782,119181,48506,100972,112103,42516,51444,48520,68029,72813,71348,54103,65054,112146,100899,43079,50814,47845,67497,72635,71697,53633,64488,34309,176704,150784,83485,64192,202829,177942,112253,92061,177038,151733,83806,64273,202632,178323,112421,92670,26613,102927,130097,34367,31573,90243,115966,75579,102792,53057,34586,64955,89936,27170,123842,98094,34346,30938,150391,124233,53715,34060,26866,102596,129444,75725,102582,26848)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2)),(6587,6599,10935,30444,6507,30876,1496,17257,14855,15097,10354,4626,7517,10945,6020,5619,17102,13413,12874,5711,29175,1467,28910,6567,16024,12686,13762,6313,6640,7751,10348,17161,12691,14002,30868,4384,28987,15027,10390,4756,30338,6464,17211,14154,15416,29170,15055,4664,10481,16039,13227,13601,438257,454120,631945)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2)),(6587,6599,10935,30444,6507,30876,1496,17257,15511,15080,10354,4626,7517,10945,6020,5619,17102,13882,12874,5711,29175,1467,28910,6567,16024,13570,13747,6313,6640,7751,10348,17161,13750,13990,30868,4384,28987,15027,11338,4756,30338,6464,17211,15037,15400,29170,15055,13699,10481,16039,13844,13584,359309,454054,681167)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2)),(49675,102155,157803,284409,352589,617868,673625,671079,776145,979802,52479,108127,234733,302918,568330,624154,668310,752090,944087,55648,182254,250447,516026,571931,669388,729494,907785,126606,194811,460607,516612,675001,709000,871093,68290,334763,306603,703904,676974,795608,116539,222508,724789,665422,757402,56706,839095,667884,638167,867259,676530,619364,336018,660798,324779)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2)),(72352,220993,249675,235523,262682,412727,420686,748324,1168123,1698807,249984,220843,262844,235449,420716,412744,749247,1168539,1698607,188107,32807,190947,204181,206800,393799,785595,1462889,190685,32806,206822,204181,394615,785791,1462988,187842,206800,204181,377261,777436,1456927,204181,206740,378357,777753,1457105,32565,2393568,1972481,1333381,2393452,1972459,1333377,433086,1124143,692322)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2)),(109217,232805,351728,598467,631834,670548,772622,1556136,1275572,997532,123589,242512,524944,551887,585148,664189,1658529,1374639,1089944,118922,459801,476219,500322,541991,1775605,1488727,1198270,422529,425167,436535,425166,1889044,1599841,1305069,56995,116363,472883,1388573,1215399,1097283,55351,427237,1451137,1270214,1138847,383688,1499261,1313022,1172484,2274799,1977871,1670539,308000,630000,322000)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2)),(131517,269458,397826,595088,635671,680818,820556,1469794,1181805,892855,137940,266308,494728,529323,569579,689460,1595941,1305061,1009878,128367,408913,432904,464439,552176,1729110,1435913,1136029,359486,367767,385638,424802,1853664,1558783,1255655,56995,116363,472883,1388778,1215399,1097283,55351,427237,1451335,1270214,1138847,383688,1499456,1313022,1172484,2274799,1977871,1670539,308000,630000,322000)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2),(24,2),(25,2),(26,2),(27,2),(28,2)),(1931,22267,23574,22219,23512,20387,20376,17193,17166,18155,18141,19234,19232,20467,20475,21117,22345,21064,22278,20801,20807,16629,16600,17423,17408,18356,18354,19461,19470,1715,8322,8457,2745,11813,11503,8082,10297,6253,9302,4440,8558,2553,8525,8311,4790,12449,12785,9797,11440,7968,10255,6155,9241,4268,1715,11784,2709,8078,11606,6250,10421,4438,9450,2555,8730,12400,4715,9792,12834,7964,11503,6151,10335,4265,9341,10952,4265,13048,5614,13554,7216,14296,8937,15245,13035,4265,13543,5615,14288,7218,15235,8937,1218084,271609,1248658,540928,1334025,821226,1470761,1247140,271608,1331190,540936,1466855,821233,1217882,269318,1247963,549617,1337411,1246455,269328,1334537,549625,1217686,280298,1250215,1248646,280297,1217483)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2),(24,2),(25,2),(26,2),(27,2),(28,2)),(3710,6808,167668,170778,173855,129441,41607,82756,159162,183400,201704,39516,258371,12728,82428,3096,163961,167071,170148,125865,44463,79056,155455,179694,197996,42661,254665,12652,78911,160862,163972,167049,122891,46924,75958,152358,176599,194896,45338,251568,13419,76000,3111,6191,43913,42566,85825,8577,15824,34740,202242,90741,88306,55013,3079,41170,44936,88927,11679,12749,31691,205324,87630,85237,58018,38514,47366,91997,14752,9731,28687,208376,84551,82204,61002,10239,54796,43275,32029,16495,166743,55681,48790,35326,63313,36071,54263,74385,7027,125387,49094,39875,4044716,5308863,6270109,6187168,9228036,4279870,1420691,1268108,2263631,10139983,5191445,5062555,2457011,1068848,11403122,3925727,3825788,3688414,12311423,2990597,2850094,4604270,15294768,2472571,6282620,779920,7556529,4047264)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,2),(22,2),(23,2),(24,2),(25,2),(26,2),(27,2),(28,2)),(284117,347524,564311,4643146,4454568,4267623,4085288,2741764,2397007,4966672,5370339,2802715,998348,385070,398714,564329,347530,4643115,4454621,4267658,4085375,2741918,2397119,4966745,5370407,2802713,997948,384009,397706,387395,4337243,4153817,3972904,3797586,2465687,2145471,4652146,5049526,3149700,1452378,834008,212252,4337036,4153671,3972716,3797428,2465611,2145297,4652085,5049501,3149823,1451998,833345,209630,229587,462169,695369,1962859,2376986,411473,871934,7230364,6171968,5841651,5326429,232600,465808,1754034,2163604,640418,1101410,7020932,5960276,5647390,5137334,233207,1548278,1950991,872625,1333787,6809808,5746147,5452529,4948344,1351169,1743299,1105618,1566835,6599895,5532715,5260617,4763140,429180,2355072,2802792,5320963,4500427,3971455,3474980,2779406,3229575,4908008,4111934,3597131,3118861,466494,7667000,6626652,6235988,5706557,8101519,7057542,6646221,6109866,1274115,1782771,2301488,599075,1163528,565169)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2),(21,3),(22,3),(23,3),(24,3),(25,0),(26,0)),(3712,6808,81154,34730,35083,75182,41609,46867,12728,60179,71437,39517,39517,3096,163961,116866,121406,125865,44463,79056,12652,111210,78911,42661,42665,160862,113985,118541,122891,46924,75958,13419,108133,76000,45338,45338,74382,6191,43913,42566,85825,8577,15824,34740,202242,90741,3573,59235,62760,48527,68158,57258,64515,152178,152178,38514,47367,52085,14753,9731,28687,160961,84551,10239,48790,43275,32029,16495,166743,55681,63313,36071,39875,57455,7027,7030,4044716,1995038,1420691,6187168,779920,1268108,2263631,2472571,2472571,1068848,7767781,3925727,6282620,2990597,0)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(17048,31903,61117,78658,192700,192909,29362,14507,43724,61611,175453,176000,38690,29120,46660,161092,161204,49878,17540,132263,132471,75892,112245,113671,93163,7006,9068,9064)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(41673,83522,124943,372429,427065,756578,241446,41848,83269,331583,386002,715277,219419,41421,290814,344924,673854,203623,250753,304424,632881,195499,55590,388334,260627,333719,288709,215117)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(151165,29126,149078,57945,86752,114773,151035,149117,26235,152634,161301,173945,60393,152936,28818,57625,85646,160344,161902,175197,191430,29897,28807,56827,173920,28020,190904,209913)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3),(11,2)),(34051,98341,71265,47179,82473,83447,45526,64360,111948,88523,70256,88788,85059,75005,30607,28291,55357,30468,41074,76425,129789,27073,31429,41318,49164,109818,50892,57355,24762,95476,11892,75542,103675,81819,96866,99462)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,3)),(152784,152748,145362,131654,115294,115294,22905,12025,25211,38614,15553,21916,27643,37536,15447,13185,26588,19452,13403,16848,0)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(7,3),(8,2)),(41673,83522,124943,372429,427065,241165,621916,41848,83269,331583,386002,218528,580378,41421,290814,344924,202029,538692,250753,304424,193187,497437,55590,256706,255247,288709,199870,181760)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(11,2),(12,2)),(13392,22557,14007,13080,20384,57944,44917,27249,22151,14771,24443,60262,47842,10448,27388,16920,43606,30753,21749,10950,45685,32477,31129,67239,54088,37687,24862,13227)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(11,2),(12,2)),(13506,22557,14007,13080,20384,57944,44917,27249,21057,14771,22657,58212,45855,10448,27388,16920,43606,30753,21749,10950,45685,32477,31129,67239,54088,37687,24862,13227)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,2),(11,2),(12,2),(13,2)),(16575,156397,115521,240503,141580,18994,29850,47976,208,62180,162394,31415,29977,29803,41739,27053,162522,31565,99488,88851,82287,162580,32059,99626,88995,82431,38360,229162,211188,193335,123767,115974,111670,20605,41579,20977)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(6,3)),(27604,22536,35297,29748,56807,35278,22238,29552,58272,26953,35608,78322,35481,79129,38892)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(11,2),(12,2),(13,2)),(7426,94738,94738,98898,76352,93204,110135,87497,87497,91859,69087,85856,102743,21099,12100,22087,16808,12277,12100,22087,16808,12277,31686,28861,33190,17951,35391,17607)),
    (((1,2),(2,2),(3,2),(4,2),(5,2),(11,2),(12,2),(13,2)),(10004,7721,9678,27462,37397,22766,17563,9678,7721,24142,37379,22766,17563,9573,18994,40118,25093,16853,17314,40101,25093,16853,46917,33700,24186,17949,24800,16971)),
    (((1,2),(2,2),(3,2),(4,2),(5,3)),(5925,7547,15555,8107,7547,15558,8113,8009,15395,23318)),
    (((1,2),(2,2),(3,2),(4,2),(5,3),(6,2)),(50508,35232,35122,33494,35015,32522,32971,15374,46805,47371,22060,18762,22060,18735,59404)),
    (((1,2),(2,2),(3,2),(4,2),(5,3),(6,3)),(57004,57023,54324,13825,27430,39237,13133,38516,25642,38694,12888,25912,33672,12522,13030)),
    (((1,2),(2,2),(3,2),(4,2),(5,3),(6,3)),(73175,41367,30347,114799,109707,30142,41686,114263,109887,13805,106288,99200,106271,99104,8815)),
    (((1,2),(2,2),(3,2),(4,2),(5,3),(6,3),(7,2)),(22432,84386,87317,51810,69861,56352,87317,84386,46030,90748,53486,22432,51810,69861,56352,46030,90748,53486,24708,26602,48875)),
    (((1,2),(2,2),(3,2),(4,2),(5,3),(11,2),(12,2),(13,2)),(20843,17992,27582,24696,37865,22489,12668,27582,17992,24696,37865,22489,12668,20843,14253,21580,12937,21501,14253,21580,12937,21501,31559,27064,33190,17826,35619,17793)),
    (((1,2),(2,2),(3,2),(4,2),(5,3),(11,2),(12,2),(13,2)),(83403,18079,66433,35634,23331,13617,22853,66419,18078,35634,23331,13617,22853,39209,7415,23442,27106,11999,7415,23442,27121,12045,20863,36328,21097,18952,23518,26175)),
    (((1,2),(2,2),(3,2),(4,2),(5,4)),(14545,9556,9482,6982,9498,9654,6983,15394,6796,6796)),
    (((1,2),(2,2),(3,2),(4,3)),(24815,6099,13691,21900,13030,14386)),
    (((1,2),(2,2),(3,2),(4,3),(5,3),(6,2)),(16387,32820,91824,90566,134762,16435,88491,90101,144014,88216,92676,154511,15949,77248,86118)),
    (((1,2),(2,2),(3,3)),(55365,33855,21510)),
    (((1,2),(2,2),(3,3),(4,2)),(13318,21972,10514,12592,20021,31161)),
    (((1,2),(2,2),(3,3),(4,2)),(16803,11218,10772,11251,10771,9153)),
    (((1,2),(2,2),(3,3),(4,2)),(20388,9800,16967,15608,6533,19013)),
    (((1,2),(2,2),(3,3),(4,2)),(20586,10805,11376,29138,8331,3065)),
    (((1,2),(2,2),(3,3),(4,2)),(32596,32014,27742,32013,27727,6638)),
    (((1,2),(2,2),(3,3),(4,2),(5,2)),(48901,74303,21671,54540,74303,54540,21671,95824,95824,51226)),
    (((1,2),(2,2),(3,3),(4,2),(5,2),(6,2)),(54089,70571,54765,43719,19341,49807,102247,103406,110998,36306,45905,69198,11824,37362,25706)),
    (((1,2),(2,2),(3,3),(4,3)),(17267,5309,8287,14856,2959,3015)),
    (((1,2),(2,2),(3,3),(4,3)),(23237,14065,15236,14128,15246,13728)),
    (((1,2),(2,2),(3,3),(4,3)),(25113,17759,21305,13152,11265,13670)),
    (((1,3),(2,0),(3,0),(4,0),(5,0),(6,0),(7,0),(8,0),(21,2)),(37224,188576,211321,235906,217791,241336,267534,1107430,543249,507959,471086,517398,481867,446238,1579432,35999,71249,33448,63723,98045,1199728,35253,28018,33711,63987,1215215,54643,28304,34906,1228735,35980,72023,1229440,36046,1245535,1262920)),
    (((1,3),(2,2),(3,2),(4,0)),(4291,5107,0,17296,17869,5107)),
    (((1,3),(2,2),(3,2),(4,2)),(4590,14578,14767,10339,35873,28812)),
    (((1,3),(2,2),(3,2),(4,2)),(6950,6948,21347,5738,14246,14227)),
    (((1,3),(2,2),(3,2),(4,2)),(7872,7800,21295,5188,13616,13579)),
    (((1,3),(2,2),(3,2),(4,2)),(16239,5285,13934,17337,28275,37178)),
    (((1,3),(2,2),(3,2),(4,2),(5,2)),(7872,7800,21295,21754,5188,13616,14202,13579,14163,3142)),
    (((1,3),(2,2),(3,2),(4,2),(5,2)),(7874,7801,21293,21753,5192,13612,14194,13576,14157,3157)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2)),(28378,28264,28799,103151,103086,47736,23697,29409,103312,101245,60078,29368,101134,103163,59972,80456,80610,44027,28384,171969,171875)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2)),(37813,37844,28799,103151,103086,27727,23330,35054,116170,113858,56918,35053,113978,116300,56964,80456,80610,39543,28384,167385,167290)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,2)),(37731,37744,37315,37304,25195,25269,27065,21280,29973,36772,59913,63673,38042,36826,29918,63614,59997,38059,21354,29939,36730,67503,36813,29936,67595,21335,97249,97336)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(27226,81392,79153,79879,77790,41562,41203,128355,128044,140173,139876,29585,50684,12133,27695,30188,122097,78156,30311,27016,121489,78142,12756,116716,88478,116266,87820,29389)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(37675,37675,37661,37695,25770,25821,23849,17216,30061,34642,59997,62418,38720,34642,30061,62418,59997,38720,17216,29889,34475,67111,34475,29889,67111,17216,40706,40706)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(37675,37675,37661,37695,25770,25821,24269,17216,30061,34642,59997,62418,28002,34642,30061,62418,59997,28002,17216,29889,34475,38785,34475,29889,38785,17216,63345,63345)),
    (((1,3),(2,2),(3,2),(4,2),(5,2),(6,2),(7,2),(8,3)),(62020,54767,48391,43189,39550,16777,9779,9594,19130,28661,38468,55195,71318,9524,19055,28874,53852,63421,9530,19187,54173,56119,9610,56155,49574,59643,43983,20629)),
    (((1,3),(2,2),(3,2),(4,3)),(28043,24225,11169,8398,15041,15055)),
    (((1,3),(2,2),(3,3)),(52724,30993,21738)),
    (((1,3),(2,3),(3,2),(4,2)),(13893,18487,24855,13905,27918,19704)),
    (((1,3),(2,3),(3,2),(4,2)),(14488,14391,20955,13905,20894,18001)),
    (((1,3),(2,3),(3,2),(4,2),(5,2)),(7337,5421,8076,7605,5421,8076,7605,6748,12252,15411)),
    (((1,3),(2,3),(3,3),(4,3)),(21788,18623,16769,18848,17027,14469)),
    (((1,3),(2,3),(3,3),(4,3)),(22099,13491,15236,13506,15246,14469)),
    (((1,3),(2,3),(3,3),(4,3),(5,3),(6,3)),(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0)),
    (((1,3),(2,3),(3,3),(4,3),(5,3),(6,3)),(10200,21167,55706,46979,47426,9542,29435,29122,29057,54214,9745,33563,7092,10507,41176)),
    (((1,3),(2,3),(3,3),(4,3),(5,3),(6,3),(7,2),(8,3)),(68349,137432,205435,214033,606543,163204,54474,68665,136728,101101,479470,100099,73368,68002,95157,355844,54544,131552,111171,224586,72657,195869,116537,150481,225613,104312,100105,103195)),
    (((1,3),(2,3),(3,3),(4,3),(5,3),(6,3),(7,3),(8,2)),(8181,6552,0,8181,6552,6552,19823,4997,8181,0,4997,4997,18974,6552,4997,0,0,18974,8181,6552,6552,19823,4997,4997,18974,0,18974,18974)),
    (((1,3),(2,3),(3,3),(4,3),(5,3),(6,3),(7,3),(8,3)),(38708,46244,80475,93815,149166,140201,218637,35504,46244,94592,93815,183631,140201,36983,47571,112877,93956,176406,41302,47571,143418,93956,75367,46385,120100,39380,46385,38180)),
    (((1,3),(2,3),(3,3),(4,3),(5,3),(6,3),(7,3),(8,3),(21,3),(22,3),(23,3),(24,3),(25,3),(26,3)),(2251850,2251821,374244,374231,439997,129329,128559,666144,1312951,336612,183598,1491394,1491440,125918,2381686,2387644,3010704,1093044,1188366,2079486,2102313,1439946,815324,654724,1374190,2387715,2381665,3010868,1092984,1188311,2103344,2079361,1439900,815385,1374050,654749,227401,316399,1317617,1223586,4260692,1256165,527625,1738031,469919,558968,317146,1317444,1223399,4291327,1227406,527618,1737912,559568,469920,1781380,1781324,1076303,1748302,863941,1729083,244319,244599,95946,3294556,2518227,2329769,174289,1604839,1592030,3393579,2422530,2329663,173793,1592085,1604699,25272,1339380,2418239,788450,788644,1314509,2417938,764306,764506,2591625,597807,598091,690466,690522,333866)),
    (((1,3),(2,3),(3,3),(4,3),(11,4),(12,4),(13,4)),(8943,18809,30073,193475,167937,145037,9866,19964,198763,173966,151935,10036,204743,180763,159667,211731,188681,168622,38328,76745,38416)),
    (((1,3),(2,3),(3,3),(11,4),(12,4),(13,4)),(10450,23193,193475,167937,145037,12742,199587,174922,153047,207381,183770,163090,38328,76745,38416)),
    (((1,4),(2,4),(3,4),(4,4),(5,4),(6,4),(11,2),(12,2),(13,2),(14,2),(15,2),(16,2)),(94082,188009,44162,103814,192872,722628,976496,941256,331943,330249,333007,93639,103815,44002,103258,639650,904081,946319,354138,342138,334121,192870,103691,43482,560832,818640,860105,397732,377700,360612,93748,187768,735063,969940,934434,310251,308471,311454,93648,653281,910910,952864,334286,321582,313076,576335,826163,867289,380034,359047,341059,293825,311608,765384,731531,698068,40852,875972,911822,931940,838070,873682,909596,38328,76745,38416)),
)
SFC_CLEARANCE = dict((k, _layouts[i]) for k, i in {
    'ab1_t1':130,
    'ab1_t2':129,
    'ab2_t1':169,
    'ab2_t2':169,
    'ab3_t1':132,
    'abc1_t1':211,
    'abc1_t2a':211,
    'abc2_t1':98,
    'abc2_t2':98,
    'abc3_fn':137,
    'abc3_t1':136,
    'abc4_t1':102,
    'ac1_t1':209,
    'ac1_t2a':209,
    'ac1_t2b':209,
    'ac1_xxii':208,
    'ac2_t2b':131,
    'ac3_t1':196,
    'ac3_t2':196,
    'ac4_t1':70,
    'ac4_t2':70,
    'ac6_t1':180,
    'ac6_xiv':180,
    'aca1_t1':140,
    'aca2_t1':147,
    'aca2_t2':147,
    'ade1_fn':113,
    'ade1_t1':117,
    'ade1_t2':117,
    'ade2_fn':93,
    'ade2_t1':93,
    'ade2_t2':93,
    'ade3_t3':108,
    'adn1_fn':159,
    'adn1_t1':159,
    'af1_t1':35,
    'af2_t1':221,
    'af2_t2':198,
    'af2_xxii':220,
    'af3_ix':59,
    'af3_t1':60,
    'af3_t2a':60,
    'af3_t2b':60,
    'af4_t1':62,
    'af4_t2a':62,
    'af4_t2b':62,
    'af5_t1':49,
    'af5_t2':184,
    'af5_t2b':49,
    'af6_t1':192,
    'af7_i':40,
    'af7_t1':40,
    'af7_t2':40,
    'af8_t1':33,
    'af8_xiv':33,
    'af9_t1':191,
    'afaux1_t1':79,
    'afr1_t1':56,
    'afr1_t2':56,
    'ai1_t1':20,
    'ai1_t2':20,
    'ai2_t1':13,
    'ai2_t2':13,
    'angb1_t1':139,
    'angbc1_t1':104,
    'angbc2_t1':100,
    'angc1_xi':77,
    'angde1_t1':124,
    'angdn1_t1':2,
    'angf1_t1':30,
    'angf1_xi':30,
    'angf2_t1':197,
    'angf6_t1':42,
    'angt1_t1':166,
    'asc1_t3':5,
    'at1_t1':227,
    'cb1_t1':152,
    'cb1_t2':153,
    'cb2_t1':155,
    'cb2_t2':154,
    'cb3_t1':224,
    'cbc1_t1':135,
    'cbc1_t2b':135,
    'cbc2_t1':156,
    'cbc2_t2':156,
    'cbc3_fn':134,
    'cbc3_t1':134,
    'cbc3_xxi':134,
    'cc1_fn':175,
    'cc1_t1':176,
    'cc1_t2a':73,
    'cc1_x':73,
    'cc2_t1':188,
    'cc2_t2a':67,
    'cc2_t2b':188,
    'cc2_xii':188,
    'cc3_t1':58,
    'cc3_t2':183,
    'cc4_t1':78,
    'cc4_t2a':78,
    'cc4_t2b':78,
    'cca1_t1':167,
    'cca1_t2':111,
    'cca2_t1':126,
    'cde1_fn':103,
    'cde1_t1':103,
    'cde1_t2':103,
    'cde2_fn':91,
    'cde2_t1':92,
    'cde2_t2':92,
    'cde3_t3':112,
    'cde3_xxi':112,
    'cdn1_fn':158,
    'cdn1_t1':157,
    'cf1_t1':218,
    'cf1_t2':217,
    'cf2_t1':26,
    'cf2_t2a':219,
    'cf2_t2b':219,
    'cf2_xii':219,
    'cf3_t1':27,
    'cf3_t2':27,
    'cf4_t1':31,
    'cf4_t2':29,
    'cf5_t1':25,
    'cf6_t1':50,
    'cf6_t2':178,
    'cf7_t1':179,
    'cf7_t2a':179,
    'cf7_t2b':179,
    'cf7_x':28,
    'cf8_t1':202,
    'cfaux1_t1':143,
    'cfr1_t1':57,
    'cfr1_t2':57,
    'ci1_t1':10,
    'ci1_t2':11,
    'ci2_t1':10,
    'ci2_t2':10,
    'conb1_t1':4,
    'conb1_xx':4,
    'conc1_t1':171,
    'conc1_t2b':171,
    'conc1_xx':171,
    'conf1_t1':186,
    'conf1_xx':186,
    'conf3_t1':199,
    'conf5_t1':34,
    'ct1_t1':163,
    'deabc1_t1':141,
    'deade1_t1':128,
    'gb1_t1':118,
    'gb1_t2':118,
    'gb2_t1':168,
    'gb2_t2':172,
    'gb3_t1':116,
    'gbc1_t1':170,
    'gbc1_t2a':170,
    'gbc2_t1':106,
    'gbc2_t2':106,
    'gbc3_fn':122,
    'gbc3_t1':123,
    'gc1_t1':81,
    'gc1_t2a':80,
    'gc1_t2b':181,
    'gc2_t1':72,
    'gc2_t2':72,
    'gc3_t1':83,
    'gc3_t2':83,
    'gc4_t1':66,
    'gc4_t2a':64,
    'gc4_t2b':68,
    'gc4_tournament':64,
    'gca1_t1':107,
    'gca2_t1':145,
    'gca2_t2':145,
    'gde1_fn':109,
    'gde1_t1':110,
    'gde1_t2':110,
    'gde2_fn':214,
    'gde2_t1':133,
    'gde2_t2':133,
    'gde3_t3':133,
    'gdn1_fn':161,
    'gdn1_t1':162,
    'gf1_t1':205,
    'gf2_t1':44,
    'gf2_t2':44,
    'gf3_t1':215,
    'gf3_t2':185,
    'gf4_t1':61,
    'gf4_t2a':61,
    'gf4_t2b':61,
    'gf4_tournament':61,
    'gf5_t1':53,
    'gf5_t2':53,
    'gf6_t1':45,
    'gf6_t2a':45,
    'gf6_t2b':45,
    'gf7_t1':55,
    'gf7_t2':54,
    'gf8_t1':41,
    'gfaux1_t1':84,
    'gfr1_t1':0,
    'gfr1_t2':0,
    'gi1_t1':12,
    'gi2_t1':14,
    'gi2_t2':15,
    'gi3_t1':9,
    'gi4_t1':216,
    'gi4_t2':189,
    'gi5_t1':18,
    'gt1_t1':165,
    'gy1_t1':195,
    'mb1_t1':120,
    'mb1_t2b':121,
    'mb2_t1':119,
    'mb2_t2a':119,
    'mb3_t1':142,
    'mbc1_t1':99,
    'mbc1_t2c':99,
    'mbc2_t1':138,
    'mbc2_t2':138,
    'mbc3_fn':115,
    'mbc3_t1':114,
    'mc1_t1':173,
    'mc1_t2b':174,
    'mc2_t1':69,
    'mc2_t2a':69,
    'mc2_t2c':69,
    'mc2_vii':69,
    'mc3_t1':75,
    'mc3_t2a':75,
    'mc3_t2c':74,
    'mc4_t1':182,
    'mc4_t2c':182,
    'mca1_t1':125,
    'mca2_t1':86,
    'mca2_t2':86,
    'mde1_fn':89,
    'mde1_t1':90,
    'mde1_t2c':90,
    'mde2_fn':210,
    'mde2_t1':212,
    'mde2_t2':213,
    'mde3_t3':225,
    'mdn1_fn':160,
    'mdn1_t1':160,
    'mf1_t1':201,
    'mf1_t2a':3,
    'mf1_t2c':24,
    'mf2_t1':32,
    'mf2_t2b':32,
    'mf3_t1':52,
    'mf4_t1':204,
    'mf4_t2a':207,
    'mf4_t2b':203,
    'mf4_xviii':206,
    'mf5_t1':43,
    'mf5_t2a':177,
    'mf6_t1':23,
    'mf6_t2':23,
    'mf7_t1':190,
    'mf7_t2c':190,
    'mf8_t1':193,
    'mfaux1_t1':150,
    'mfr1_t1':47,
    'mfr1_t2':47,
    'mi1_t1':17,
    'mi2_t1':21,
    'mi2_t2b':21,
    'mi3_t1':16,
    'mi3_t2c':19,
    'morb1_t1':226,
    'morc1_t1':82,
    'morc1_xvii':82,
    'morf1_t1':48,
    'morf1_xvii':48,
    'mt1_t1':164,
    'oreb1_t1a':97,
    'oreb1_t1b':97,
    'oreb1_t1c':97,
    'oreba1_t1':6,
    'oreba1_t2':6,
    'oreba2_t1':7,
    'oreba2_t2':7,
    'oreba3_t1':8,
    'oreba3_t2':8,
    'orecs1_t1':63,
    'orecs2_t1':144,
    'orede1_fn':95,
    'orede1_t1':95,
    'orede1_t2b':96,
    'orede1_t2c':94,
    'oref1_t2b':38,
    'oref1_t2c':39,
    'orefr1_t1':149,
    'sb1_t1':146,
    'sc1_t1':71,
    'sc1_xiii':71,
    'sca1_t1':148,
    'sf1_t1':37,
    'sf2_xiii':187,
    'sf3_t1':51,
    'soctb1_t1':85,
    'soctbc1_t1':101,
    'soctde1_t1':88,
    'soctf2_t1':46,
    'soeb1_t1':127,
    'soebc1_t1':105,
    'soec1_t1':76,
    'soef1_t1':194,
    'tgb01_t1':1,
    'tgb01_t2':1,
    'tgbc01_t1':85,
    'tgc01_t1':222,
    'tgc01_t2':222,
    'tgc02_t1':65,
    'tgc02_t2':65,
    'tgde01_t1':85,
    'tgde01_t2':87,
    'tgdn01_t1':200,
    'tgf01_t1':22,
    'tgf01_t2':22,
    'uwb01_t1':151,
    'uwc01_t1':223,
    'uwf01_t1':36,
    'uwfr01_t1':230,
    'uwi01_t1':229,
    'uwi01_t2a':228,
    'uwi01_t2b':228,
}.items())
del _layouts
SFC_FAMILY = {
    170: 1,
    11204: 2,
    11205: 2,
    11220: 2,
    11221: 2,
    11242: 2,
    11243: 2,
    11262: 2,
    11263: 2,
    11288: 2,
    11289: 2,
    11308: 2,
    11309: 2,
    11868: 2,
    20067: 2,
    20068: 2,
    20069: 2,
    20070: 2,
    20071: 1,
    20072: 1,
    20074: 1,
    20075: 1,
    20076: 1,
    20077: 1,
    20078: 1,
    20079: 1,
    20080: 1,
    20081: 1,
    20082: 1,
    20083: 1,
    20084: 1,
    20085: 1,
    20086: 1,
    20091: 1,
    20092: 1,
    20093: 1,
    20094: 1,
    20392: 1,
    20393: 1,
    20394: 1,
    20395: 1,
    21196: 2,
    21197: 2,
    21199: 2,
    21200: 2,
    21202: 2,
    21203: 2,
    21206: 2,
    21208: 2,
    21214: 2,
    21215: 2,
    21526: 1,
    21527: 1,
    21528: 1,
    21529: 1,
    21530: 1,
    21531: 1,
    21532: 1,
    21533: 1,
    21545: 1,
    21546: 1,
    21547: 1,
    21548: 1,
    21549: 1,
    21550: 1,
    21551: 1,
    21552: 1,
    21553: 1,
    21576: 1,
    21577: 1,
    21578: 1,
    21579: 1,
    21580: 1,
    21581: 1,
    21582: 1,
    21583: 1,
    21584: 1,
    21585: 1,
    21698: 1,
    21699: 1,
    21700: 1,
    21701: 1,
    21702: 1,
    21703: 1,
    21704: 1,
    21705: 1,
    21706: 1,
    21707: 1,
    21708: 1,
    21709: 1,
    21710: 1,
    21711: 1,
    21712: 1,
    21713: 1,
    21714: 1,
    21728: 1,
    21729: 1,
    21730: 1,
    21731: 1,
    21732: 1,
    21733: 1,
    21734: 1,
    21735: 1,
    21736: 1,
    27869: 1,
    27870: 1,
    28134: 2,
}
SFC_RADII = {
    170: 11630,
    11043: 25576,
    11105: 16028,
    11106: 16028,
    11107: 10133,
    11108: 10096,
    11109: 10406,
    11110: 4750,
    11111: 5111,
    11113: 15193,
    11114: 14223,
    11115: 10475,
    11116: 9138,
    11117: 4132,
    11118: 6331,
    11119: 4232,
    11121: 15701,
    11122: 17177,
    11123: 20636,
    11124: 12980,
    11125: 10069,
    11126: 11570,
    11127: 3995,
    11128: 3249,
    11129: 4390,
    11132: 17338,
    11133: 20407,
    11134: 19115,
    11135: 13628,
    11136: 13008,
    11137: 9697,
    11138: 4937,
    11139: 6021,
    11140: 4685,
    11142: 8058,
    11143: 9006,
    11144: 14393,
    11145: 14642,
    11146: 8200,
    11147: 11878,
    11148: 18923,
    11149: 22469,
    11150: 11274,
    11151: 11461,
    11152: 4619,
    11153: 4902,
    11155: 17628,
    11156: 20384,
    11157: 18951,
    11158: 11229,
    11159: 11142,
    11160: 10711,
    11161: 6385,
    11162: 5573,
    11163: 4926,
    11165: 4420,
    11166: 4420,
    11188: 25576,
    11189: 25576,
    11190: 16028,
    11191: 16028,
    11192: 16028,
    11193: 16028,
    11194: 10133,
    11195: 10133,
    11196: 10096,
    11197: 10096,
    11198: 10406,
    11199: 10406,
    11200: 4750,
    11201: 4750,
    11202: 5111,
    11203: 5111,
    11204: 157023,
    11205: 157023,
    11206: 15193,
    11207: 15193,
    11208: 14223,
    11209: 14223,
    11210: 10475,
    11211: 10475,
    11212: 9138,
    11213: 9138,
    11214: 4132,
    11215: 4132,
    11216: 6331,
    11217: 6331,
    11218: 4232,
    11219: 4232,
    11220: 135008,
    11221: 135008,
    11222: 15701,
    11223: 15701,
    11224: 17177,
    11225: 17177,
    11226: 20636,
    11227: 20636,
    11228: 12980,
    11229: 12980,
    11230: 10069,
    11232: 11570,
    11233: 11570,
    11234: 3995,
    11235: 3995,
    11236: 3249,
    11237: 3249,
    11238: 4390,
    11239: 4390,
    11242: 101768,
    11243: 101768,
    11244: 17338,
    11245: 17338,
    11246: 20407,
    11247: 20407,
    11248: 19115,
    11249: 19115,
    11250: 13628,
    11251: 13628,
    11252: 13008,
    11253: 13008,
    11254: 9697,
    11255: 9697,
    11256: 4937,
    11257: 4937,
    11258: 6021,
    11259: 6021,
    11260: 4685,
    11261: 4685,
    11262: 140809,
    11263: 140809,
    11265: 8058,
    11266: 9006,
    11267: 9006,
    11269: 14393,
    11272: 8200,
    11273: 8200,
    11276: 18923,
    11277: 18923,
    11278: 22469,
    11279: 22469,
    11280: 11274,
    11281: 11274,
    11282: 11461,
    11283: 11461,
    11284: 4619,
    11285: 4619,
    11286: 4902,
    11287: 4902,
    11288: 165677,
    11289: 165677,
    11290: 17628,
    11291: 17628,
    11292: 20384,
    11293: 20384,
    11294: 18951,
    11295: 18951,
    11296: 11229,
    11297: 11229,
    11298: 11142,
    11300: 10711,
    11301: 10711,
    11302: 6385,
    11303: 6385,
    11304: 5573,
    11305: 5573,
    11306: 4926,
    11307: 4926,
    11308: 134357,
    11309: 134357,
    11867: 4205,
    11868: 21685,
    20067: 80146,
    20068: 80146,
    20069: 80146,
    20070: 80146,
    20071: 11630,
    20072: 11630,
    20074: 11630,
    20075: 12005,
    20076: 12005,
    20077: 12005,
    20078: 12005,
    20079: 20013,
    20080: 20013,
    20081: 20013,
    20082: 20013,
    20083: 20444,
    20084: 20444,
    20085: 20444,
    20086: 20444,
    20087: 16575,
    20088: 16575,
    20089: 16575,
    20090: 16575,
    20091: 13658,
    20092: 13658,
    20093: 13658,
    20094: 13658,
    20095: 7372,
    20096: 7372,
    20097: 7372,
    20098: 7372,
    20237: 7372,
    20392: 20013,
    20393: 20013,
    20394: 20013,
    20395: 20013,
    21058: 36149,
    21196: 134357,
    21197: 134357,
    21199: 135008,
    21200: 135008,
    21202: 105000,
    21203: 105000,
    21206: 80146,
    21208: 80146,
    21211: 14393,
    21212: 14393,
    21214: 80146,
    21215: 80146,
    21423: 7372,
    21526: 13658,
    21527: 13658,
    21528: 13658,
    21529: 13658,
    21530: 13658,
    21531: 13658,
    21532: 13658,
    21533: 13658,
    21534: 11570,
    21535: 11570,
    21536: 11570,
    21537: 25576,
    21538: 25576,
    21539: 25576,
    21540: 25576,
    21541: 25576,
    21542: 17177,
    21543: 17177,
    21544: 17177,
    21545: 20013,
    21546: 20013,
    21547: 20013,
    21548: 20013,
    21549: 20013,
    21550: 20013,
    21551: 20013,
    21552: 20013,
    21553: 20013,
    21554: 4750,
    21555: 4750,
    21556: 4750,
    21557: 4750,
    21558: 18923,
    21559: 18923,
    21560: 18923,
    21561: 9697,
    21562: 9697,
    21563: 9697,
    21564: 9697,
    21565: 4685,
    21566: 4685,
    21567: 4685,
    21568: 22469,
    21569: 22469,
    21570: 22469,
    21571: 9138,
    21572: 9138,
    21573: 9138,
    21574: 9138,
    21575: 9138,
    21576: 11630,
    21577: 11630,
    21578: 11630,
    21579: 11630,
    21580: 11630,
    21581: 11630,
    21582: 11630,
    21583: 11630,
    21584: 11630,
    21585: 11630,
    21586: 20636,
    21587: 20636,
    21588: 20636,
    21589: 20636,
    21590: 4232,
    21591: 4232,
    21592: 4232,
    21593: 4232,
    21594: 4232,
    21595: 11461,
    21596: 11461,
    21597: 20407,
    21598: 20407,
    21599: 20407,
    21600: 20407,
    21601: 20407,
    21602: 10096,
    21603: 10096,
    21604: 10096,
    21605: 10096,
    21606: 7372,
    21607: 7372,
    21608: 7372,
    21609: 7372,
    21610: 7372,
    21611: 7372,
    21612: 7372,
    21613: 7372,
    21614: 7372,
    21615: 4937,
    21616: 4937,
    21617: 4937,
    21618: 5111,
    21619: 5111,
    21620: 5111,
    21621: 5111,
    21622: 20384,
    21623: 20384,
    21624: 12980,
    21625: 12980,
    21626: 16028,
    21627: 16028,
    21628: 16028,
    21629: 16028,
    21630: 16028,
    21631: 17338,
    21632: 17338,
    21633: 17338,
    21634: 17338,
    21635: 10133,
    21636: 10133,
    21637: 10133,
    21638: 10133,
    21639: 11142,
    21640: 11142,
    21641: 10406,
    21642: 10406,
    21643: 10406,
    21644: 16028,
    21645: 16028,
    21646: 16028,
    21647: 16028,
    21648: 16028,
    21649: 15701,
    21650: 15701,
    21651: 15701,
    21652: 3249,
    21653: 3249,
    21654: 14223,
    21655: 14223,
    21656: 14223,
    21657: 14223,
    21658: 14223,
    21659: 14223,
    21660: 4926,
    21661: 4926,
    21662: 4926,
    21663: 13008,
    21664: 13008,
    21665: 13008,
    21666: 11274,
    21667: 11274,
    21668: 4902,
    21669: 4902,
    21670: 10475,
    21671: 10475,
    21672: 10475,
    21673: 17628,
    21674: 17628,
    21675: 10711,
    21676: 10711,
    21677: 10711,
    21678: 4619,
    21679: 4619,
    21680: 11229,
    21681: 10069,
    21682: 10069,
    21683: 19115,
    21684: 19115,
    21685: 19115,
    21686: 19115,
    21687: 19115,
    21688: 19115,
    21689: 15193,
    21690: 15193,
    21691: 15193,
    21692: 15193,
    21693: 6021,
    21694: 6021,
    21695: 6021,
    21696: 6021,
    21697: 6385,
    21698: 20444,
    21699: 20444,
    21700: 20444,
    21701: 20444,
    21702: 20444,
    21703: 20444,
    21704: 20444,
    21705: 20444,
    21706: 20444,
    21707: 20013,
    21708: 20013,
    21709: 20013,
    21710: 20013,
    21711: 20013,
    21712: 20013,
    21713: 20013,
    21714: 20013,
    21715: 5573,
    21716: 4390,
    21717: 4390,
    21718: 4390,
    21719: 4132,
    21720: 4132,
    21721: 4132,
    21722: 13628,
    21723: 13628,
    21724: 13628,
    21725: 6331,
    21726: 6331,
    21727: 6331,
    21728: 12005,
    21729: 12005,
    21730: 12005,
    21731: 12005,
    21732: 12005,
    21733: 12005,
    21734: 12005,
    21735: 12005,
    21736: 12005,
    21737: 18951,
    21738: 18951,
    21739: 18951,
    21740: 18951,
    21741: 16575,
    21742: 16575,
    21743: 16575,
    21744: 16575,
    21745: 16575,
    21746: 16575,
    21747: 16575,
    21748: 16575,
    21749: 16575,
    21750: 16575,
    21751: 3995,
    21752: 3995,
    22052: 36149,
    25143: 9006,
    27869: 20013,
    27870: 7372,
    28134: 140809,
    28249: 36149,
}

if globals().get('REVERIE_MOD') == 'local-ibis-slot-sync' and REVERIE_DATA.get('visualMounts') is True:
    import uthread
    uthread.new(start_visual_mounts)
