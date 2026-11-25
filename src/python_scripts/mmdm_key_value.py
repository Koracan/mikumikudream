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


def params_of(key):
    written = dict(key['value'])
    written['frame'] = key['frame']
    return written


def stands_where_it_was(key):
    return key['row'] == key['from_row'] and key['frame'] == key['from_frame']
