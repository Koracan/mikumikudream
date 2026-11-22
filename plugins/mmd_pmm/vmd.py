import struct

SIGNATURE = b'Vocaloid Motion Data 0002'
CODE_PAGE = 'cp932'
MODEL_NAME_BYTES = 20
NAME_BYTES = 15
IK_NAME_BYTES = 20


def encoded(text):
    return text.encode(CODE_PAGE, 'replace')


def byte_width(text):
    return len(encoded(text))


def names_over(names, limit):
    return sum(1 for name in names if byte_width(name) > limit)


def _cut(text, limit):
    out = bytearray()
    for character in text:
        piece = encoded(character)
        if len(out) + len(piece) > limit:
            break
        out += piece
    return bytes(out)


def _field(text, size):
    raw = _cut(text, size)
    return raw + b'\x00' * (size - len(raw))


def _bone_interpolation(curves):
    x0 = [curve.x0 for curve in curves]
    y0 = [curve.y0 for curve in curves]
    x1 = [curve.x1 for curve in curves]
    y1 = [curve.y1 for curve in curves]
    rows = (
        (x0[0], x0[1], 0, 0, y0[0], y0[1], y0[2], y0[3], x1[0], x1[1], x1[2], x1[3], y1[0], y1[1], y1[2], y1[3]),
        (x0[1], x0[2], x0[3], y0[0], y0[1], y0[2], y0[3], x1[0], x1[1], x1[2], x1[3], y1[0], y1[1], y1[2], y1[3], 0),
        (x0[2], x0[3], y0[0], y0[1], y0[2], y0[3], x1[0], x1[1], x1[2], x1[3], y1[0], y1[1], y1[2], y1[3], 0, 0),
        (x0[3], y0[0], y0[1], y0[2], y0[3], x1[0], x1[1], x1[2], x1[3], y1[0], y1[1], y1[2], y1[3], 0, 0, 0),
    )
    return bytes(value for row in rows for value in row)


def _camera_interpolation(curves):
    return b''.join(bytes((curve.x0, curve.x1, curve.y0, curve.y1)) for curve in curves)


def motion(model_name, bone_keys, morph_keys, ik_keys):
    out = bytearray(SIGNATURE + b'\x00' * (30 - len(SIGNATURE)))
    out += _field(model_name, MODEL_NAME_BYTES)
    out += struct.pack('<i', len(bone_keys))
    for name, frame, translation, rotation, curves in bone_keys:
        out += _field(name, NAME_BYTES)
        out += struct.pack('<I3f4f', frame, translation[0], translation[1], translation[2],
                           rotation[0], rotation[1], rotation[2], rotation[3])
        out += _bone_interpolation(curves)
    out += struct.pack('<i', len(morph_keys))
    for name, frame, weight in morph_keys:
        out += _field(name, NAME_BYTES)
        out += struct.pack('<If', frame, weight)
    out += struct.pack('<iii', 0, 0, 0)
    out += struct.pack('<i', len(ik_keys))
    for frame, visible, entries in ik_keys:
        out += struct.pack('<IBi', frame, 1 if visible else 0, len(entries))
        for name, enabled in entries:
            out += _field(name, IK_NAME_BYTES)
            out += b'\x01' if enabled else b'\x00'
    return bytes(out)


def camera(camera_keys, model_name=''):
    out = bytearray(SIGNATURE + b'\x00' * (30 - len(SIGNATURE)))
    out += _field(model_name, MODEL_NAME_BYTES)
    out += struct.pack('<i', 0)
    out += struct.pack('<i', 0)
    out += struct.pack('<i', len(camera_keys))
    for frame, distance, look_at, angle, curves, fov, perspective in camera_keys:
        out += struct.pack('<If3f3f', frame, distance, look_at[0], look_at[1], look_at[2],
                           angle[0], angle[1], angle[2])
        out += _camera_interpolation(curves)
        out += struct.pack('<iB', fov, 0 if perspective else 1)
    out += struct.pack('<ii', 0, 0)
    out += struct.pack('<i', 0)
    return bytes(out)
