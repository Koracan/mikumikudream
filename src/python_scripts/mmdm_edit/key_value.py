BONE = 'bone'
MORPH = 'morph'
CAMERA = 'camera'
CONTROLLER = 'controller'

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
