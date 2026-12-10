import mmdm
from mmdm import window

BONE = 'bone'
MORPH = 'morph'
CAMERA = 'camera'
CONTROLLER = 'controller'

#   The keys that live in a motion track: a bone's own track and a controller's carry the same record, and one door
#   addressed by name reads and writes both, so a key of either kind is one motion key here.
MOTION_KINDS = (BONE, CONTROLLER)
KINDS = (BONE, MORPH, CAMERA, CONTROLLER)
MODEL_KINDS = (BONE, MORPH, CONTROLLER)
MOTION_FIELDS = ('translation', 'rotation', 'interpolation')
FIELDS = {
    BONE: MOTION_FIELDS,
    CONTROLLER: MOTION_FIELDS,
    MORPH: ('weight',),
    CAMERA: ('look_at', 'rotation', 'distance', 'fov', 'perspective', 'interpolation'),
}
FRAME_END = 1000000
SHOWN = 3


class Refused(Exception):
    pass


class Collision(Refused):
    def __init__(self, sentence, count):
        super().__init__(sentence)
        self.count = count


def call(_operator, **params):
    answer = mmdm.invoke_operator(_operator, **params)
    if answer['error']:
        raise Refused(answer['error'])
    return answer['data']


def a_key(kind, name, model, row, frame, data):
    value = {field: data[field] for field in FIELDS[kind] if field in data}
    return {'kind': kind, 'name': name, 'model': model, 'row': row, 'frame': data['frame'],
            'from_row': row, 'from_frame': frame, 'value': value,
            'from_file': bool(data.get('interpolation_from_file', False))}


def at(key, frame):
    moved = dict(key)
    moved['frame'] = frame
    return moved


def onto(key, row, name):
    moved = dict(key)
    moved['row'] = row
    moved['name'] = name
    return moved


def with_value(key, value):
    moved = dict(key)
    moved['value'] = value
    return moved


def curves_of(key):
    return key['value'].get('interpolation', {})


def with_curves(key, curves):
    value = dict(key['value'])
    value['interpolation'] = curves
    return with_value(key, value)


def params_of(key):
    written = dict(key['value'])
    written['frame'] = key['frame']
    return written


def stands_where_it_was(key):
    return key['row'] == key['from_row'] and key['frame'] == key['from_frame']


def state():
    return call('state')


def rows():
    return call('row_model')['rows']


def selection():
    handle = window.window()
    if isinstance(handle, str):
        return []
    #   The row table is the window's last publish, so a script that wrote the selection in this same run sees the
    #   previous one unless it asks for the publish here.
    window.refresh_widgets()
    model = handle.property('rowsModel')
    named = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    chosen = []
    for at in range(model.rowCount()):
        index = model.index(at, 0)
        frames = model.data(index, named['selectedKeyFrames'])
        if not frames:
            continue
        identity = str(model.data(index, named['identity']))
        chosen += [(identity, int(frame)) for frame in frames]
    held = int(handle.property('curveSection').property('selectedKeys'))
    if len(chosen) != held:
        raise Refused("the selection holds %d key(s) and the row table this window publishes carries %d of them (the"
                      " rest stand on a row or a frame this session no longer has, and a key stays selected after it is"
                      " deleted), so what this action would write is not the set that was picked; pick the keys again;"
                      " nothing was written" % (held, len(chosen)))
    return chosen


def model_identity_of(identity, kind):
    if kind not in MODEL_KINDS:
        return ''
    order = state()['models']
    head, slash, _rest = identity.partition('/')
    number = int(head[len('model:'):]) if slash and head.startswith('model:') else 0
    return order[number]['identity'] if number < len(order) else ''


def place(identity, held=None):
    found = rows() if held is None else held
    one = next((entry for entry in found if entry['identity'] == identity), None)
    if one is None:
        return None
    return {'row': identity, 'kind': one['kind'], 'name': one['name'],
            'model': model_identity_of(identity, one['kind'])}


def row_of(kind, name, model, held=None):
    found = rows() if held is None else held
    for entry in found:
        if entry['kind'] != kind or entry['name'] != name:
            continue
        if kind in MODEL_KINDS and model_identity_of(entry['identity'], kind) != model:
            continue
        return entry['identity']
    return ''


def read_one(where, frame):
    if where['kind'] in MOTION_KINDS:
        return call('motion_key', name=where['name'], frame=frame, model=where['model'])
    if where['kind'] == MORPH:
        return call('motion_morph_key', morph=where['name'], frame=frame, model=where['model'])
    return call('camera_key', frame=frame)


def write_one(key):
    params = params_of(key)
    if key['kind'] in MOTION_KINDS:
        return call('motion_set_key', name=key['name'], model=key['model'], **params)
    if key['kind'] == MORPH:
        return call('motion_set_morph_key', morph=key['name'], **params)
    return call('camera_set_key', **params)


def delete_one(key):
    if key['kind'] in MOTION_KINDS:
        return call('motion_delete_key', name=key['name'], frame=key['frame'])
    if key['kind'] == MORPH:
        return call('motion_delete_morph_key', morph=key['name'], frame=key['frame'])
    return call('camera_delete_key', frame=key['frame'])


def select(keys):
    call('clear_key_selection')
    for key in keys:
        call('select_key', row=key['row'], frame=key['frame'], mode='add')


def select_rows(rows):
    for index, row in enumerate(rows):
        call('select_row', row=row, mode='replace' if index == 0 else 'add')


def keypose(frame):
    return call('keypose', frame=frame)


def the_keys_of_the_selection():
    chosen = selection()
    if not chosen:
        raise Refused("no key is selected, and the keys are what this action works on: click the diamonds of the keys"
                      " in the time view, or drag a band over them, and run this again; nothing was written")
    held = rows()
    current = state()['model_identity']
    keys = []
    for row, frame in chosen:
        where = place(row, held)
        if where is None:
            raise Refused("the selected key at frame %d names the row '%s', which this session's row model no longer"
                          " holds (the model or its action changed under the selection); nothing was written"
                          % (frame, row))
        if where['kind'] not in KINDS:
            raise Refused("the selected key is on the row '%s' (%s '%s'), and this action reads the keys of bones,"
                          " controllers, morphs and the scene camera only: the model row and the display-frame groups"
                          " stand for every key below them and carry none of their own, so leave those rows out of the"
                          " selection; nothing was written"
                          % (row, where['kind'], where['name']))
        if where['kind'] in MODEL_KINDS and where['model'] != current:
            raise Refused("the selected key is on the row '%s', which belongs to model %s while this session stands on"
                          " model %s: select that model first; nothing was written"
                          % (row, where['model'], current))
        keys.append(key_at(where, frame))
    return keys


def key_at(where, frame):
    data = read_one(where, frame)
    if not data.get('found'):
        raise Refused("the %s '%s' carries no key at frame %d in this motion any more, so the selection points at"
                      " nothing that could be read; nothing was written"
                      % (where['kind'], where['name'], frame))
    if data.get('records', 1) > 1:
        raise Refused("the %s '%s' carries %d records at frame %d, so that frame's key is ambiguous (the evaluator"
                      " takes the first record in canonical order): fold_records is the one call that folds them, and"
                      " until then this action leaves them alone; nothing was written"
                      % (where['kind'], where['name'], data['records'], frame))
    return a_key(where['kind'], where['name'], where['model'], where['row'], frame, data)


def frames_inside(keys):
    for key in keys:
        if 0 <= key['frame'] <= FRAME_END:
            continue
        raise Refused("the key of %s '%s' would land on frame %d, and no frame number reaches below 0 or above %d;"
                      " nothing was written" % (key['kind'], key['name'], key['frame'], FRAME_END))


def one_frame_twice(keys, action):
    seen = {}
    for key in keys:
        place = (key['row'], key['frame'])
        if place in seen:
            raise Refused("%s puts %s '%s' frame %d and frame %d on one frame (%d), and two keys on one frame have no"
                          " single value to carry; nothing was written"
                          % (action, key['kind'], key['name'], seen[place]['from_frame'], key['from_frame'],
                             key['frame']))
        seen[place] = key


def keys_in_the_way(landing, moving, action):
    held = set()
    for row in rows():
        for frame in row['key_frames']:
            held.add((row['identity'], frame))
    standing = {(key['from_row'], key['from_frame']) for key in moving}
    blocked = [key for key in landing
               if (key['row'], key['frame']) in held and (key['row'], key['frame']) not in standing]
    if blocked:
        raise Collision("%s would land on %d key(s) this action does not carry (%s); nothing was written"
                        % (action, len(blocked), _places(blocked)), len(blocked))


def the_counterpart_of_a_bone(name, partner, model, held):
    row = row_of(BONE, partner, model, held)
    if row:
        return row
    raise Refused("the bone '%s' pairs with '%s' by its name, and model %s carries no bone by that name: a mirrored"
                  " key landing nowhere would be a key dropped; nothing was written" % (name, partner, model))


#   A bone key whose value carries a rotation: the one claim a chain's own solve would overwrite. A key that names no
#   value at all is the one keypose writes, which is the frame's whole pose, rotation included. A controller is not a
#   bone of the model, so no chain drives one and its rotation is nobody's but its own.
def carries_a_rotation(key):
    if key['kind'] != BONE:
        return False
    return 'rotation' in key['value'] or not key['value']


#   The batch asks the one judgement the write gate asks, per key, before the first one lands: ik_driving answers which
#   chain produces that bone's local rotation on that frame, whichever of the two sources it comes from.
def ik_locks(keys):
    moving = [key for key in keys if carries_a_rotation(key) and not stands_where_it_was(key)]
    if not moving:
        return
    hits = []
    for key in moving:
        answer = call('ik_driving', name=key['name'], frame=key['frame'], model=key['model'])
        if answer['driven']:
            hits.append((key['name'], answer['chain'], key['frame']))
    if hits:
        raise Refused("the local rotation of %s at %s is produced by the chain %s, which this motion has switched on"
                      " there: switch that chain's IK off at those frames with ik_key, or leave those rows out of the"
                      " selection; nothing was written"
                      % (_quoted(sorted({one[0] for one in hits})),
                         _span(sorted({one[2] for one in hits})),
                         _quoted(sorted({one[1] for one in hits}))))


def _places(keys):
    shown = ["%s '%s' at frame %d" % (key['kind'], key['name'], key['frame']) for key in keys[:SHOWN]]
    more = '' if len(keys) <= SHOWN else ' and %d more' % (len(keys) - SHOWN)
    return ', '.join(shown) + more


def _quoted(names):
    return ', '.join("'%s'" % name for name in names)


def _span(frames):
    if len(frames) == 1:
        return 'frame %d' % frames[0]
    return 'frames %d to %d' % (frames[0], frames[-1])


def land(keys):
    written = 0
    unchanged = 0
    for key in keys:
        data = write_one(key)
        if data.get('no_op'):
            unchanged += 1
        else:
            written += 1
    select(keys)
    frames = [key['frame'] for key in keys]
    return {'keys': len(keys), 'written': written, 'no_op': unchanged, 'frames': [min(frames), max(frames)]}


def leave(keys, landing):
    staying = {(key['row'], key['frame']) for key in landing}
    for key in keys:
        if (key['from_row'], key['from_frame']) not in staying:
            delete_one(at(key, key['from_frame']))
