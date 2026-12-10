import mmdm
from mmdm import window
from mmdm_edit import key_value


class Refused(Exception):
    exit_code = 2


def call(_operator, **params):
    answer = mmdm.invoke_operator(_operator, **params)
    if answer['error']:
        raise Refused(answer['error'])
    return answer['data']


def state():
    return call('state')


def rows():
    return call('row_model')['rows']


def model_identity_of(identity, kind):
    if kind not in key_value.MODEL_KINDS:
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
        if kind in key_value.MODEL_KINDS and model_identity_of(entry['identity'], kind) != model:
            continue
        return entry['identity']
    return ''


def read_one(where, frame):
    if where['kind'] in key_value.MOTION_KINDS:
        return call('motion_key', name=where['name'], frame=frame, model=where['model'])
    if where['kind'] == key_value.MORPH:
        return call('motion_morph_key', morph=where['name'], frame=frame, model=where['model'])
    return call('camera_key', frame=frame)


def write_one(key):
    params = key_value.params_of(key)
    if key['kind'] in key_value.MOTION_KINDS:
        return call('motion_set_key', name=key['name'], model=key['model'], **params)
    if key['kind'] == key_value.MORPH:
        return call('motion_set_morph_key', morph=key['name'], **params)
    return call('camera_set_key', **params)


def delete_one(key):
    if key['kind'] in key_value.MOTION_KINDS:
        return call('motion_delete_key', name=key['name'], frame=key['frame'])
    if key['kind'] == key_value.MORPH:
        return call('motion_delete_morph_key', morph=key['name'], frame=key['frame'])
    return call('camera_delete_key', frame=key['frame'])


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


def select(keys):
    call('clear_key_selection')
    for key in keys:
        call('select_key', row=key['row'], frame=key['frame'], mode='add')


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
