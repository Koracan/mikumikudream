BONE = 'bone'
MORPH = 'morph'
CAMERA = 'camera'

KINDS = (BONE, MORPH, CAMERA)
MODEL_KINDS = (BONE, MORPH)

FIELDS = {
    BONE: ('translation', 'rotation', 'interpolation'),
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
