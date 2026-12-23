import mmdm
from mmdm_edit import key_value


class Refused(Exception):
    exit_code = 2


def call(_operator, **params):
    return getattr(mmdm.ops, _operator)(**params)


def state():
    return call('state')


def rows():
    return call('row_model')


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
        return call('motion_set_morph_key', morph=key['name'], model=key['model'], **params)
    return call('camera_set_key', **params)


def delete_one(key):
    if key['kind'] in key_value.MOTION_KINDS:
        return call('motion_delete_key', name=key['name'], frame=key['frame'])
    if key['kind'] == key_value.MORPH:
        return call('motion_delete_morph_key', morph=key['name'], frame=key['frame'])
    return call('camera_delete_key', frame=key['frame'])


def selection_state():
    reading = call('_key_selection')

    def cell(key):
        return key['row'], key['frame']

    return [cell(key) for key in reading['held']], cell(reading['anchor']), cell(reading['main'])


def select(keys):
    call('clear_key_selection')
    for key in keys:
        call('_select_key', row=key['row'], frame=key['frame'], mode='add')


def land(keys):
    written = 0
    unchanged = 0
    # A controller key can activate IK; write bone keys under the same locks the batch checked.
    for key in sorted(keys, key=lambda key: key['kind'] == key_value.CONTROLLER):
        current = read_one(key, key['frame'])
        same = len(current) == 1 and all(current[0].get(field) == value
                                         for field, value in key['value'].items())
        write_one(key)
        if same:
            unchanged += 1
        else:
            written += 1
    select(keys)
    frames = [key['frame'] for key in keys]
    return {'keys': len(keys), 'written': written, 'no_op': unchanged, 'frames': [min(frames), max(frames)]}
