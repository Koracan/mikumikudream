from mmdm_edit import key_value

CURVE_MAXIMUM = 127
LEFT = '左'
RIGHT = '右'
AFFIXES = ('L', 'R')


def window(keys):
    frames = [key['frame'] for key in keys]
    return min(frames), max(frames)


def moved(keys, frames):
    return [key_value.at(key, key['frame'] + frames) for key in keys]


def scaled(keys, percent):
    first, _last = window(keys)
    return [key_value.at(key, first + _rounded((key['frame'] - first) * percent / 100.0)) for key in keys]


def reversed_in_time(keys):
    first, last = window(keys)
    curves = _curves_of_the_turned_segments(keys)
    landed = []
    for key in keys:
        frame = first + last - key['frame']
        one = key_value.at(key, frame)
        held = curves.get((key['row'], frame), {})
        if held:
            one['value'] = {**one['value'], 'interpolation': held}
        landed.append(one)
    return landed


def on_a_grid(first, last, step):
    return list(range(first, last, step)) + [last]


def flipped(curve):
    return [CURVE_MAXIMUM - curve[2], CURVE_MAXIMUM - curve[3], CURVE_MAXIMUM - curve[0], CURVE_MAXIMUM - curve[1]]


def counterpart(name):
    for one, other in ((LEFT, RIGHT), (RIGHT, LEFT)):
        if one in name:
            return name.replace(one, other, 1)
    if name[-1:] in AFFIXES:
        return name[:-1] + ('R' if name[-1] == 'L' else 'L')
    return ''


def turned(key):
    value = dict(key['value'])
    translation = value['translation']
    value['translation'] = [-translation[0], translation[1], translation[2]]
    rotation = value['rotation']
    value['rotation'] = [rotation[0], -rotation[1], -rotation[2], rotation[3]]
    return value


def turned_onto(key, row, name):
    return {**key_value.onto(key, row, name), 'value': turned(key)}


def is_bone(key):
    return key['kind'] == key_value.BONE


def _curves_of(key):
    return key['value'].get('interpolation', {})


def _rounded(number):
    return int(number + 0.5)


#   A segment's curve sits on its later key, so a reversed curve belongs to the frame a key lands on and not to the key
#   that moved: this table is read by the landing frame. The lowest slot keeps the curve the window's first key carried,
#   because the segment it governs lies outside the window and nothing of the window mirrors it.
def _curves_of_the_turned_segments(keys):
    first, last = window(keys)
    by_row = {}
    for key in keys:
        by_row.setdefault(key['row'], []).append(key)
    curves = {}
    for row, held in by_row.items():
        ordered = sorted(held, key=lambda one: one['frame'])
        curves[(row, first + last - ordered[-1]['frame'])] = dict(_curves_of(ordered[0]))
        for at in range(len(ordered) - 1):
            curves[(row, first + last - ordered[at]['frame'])] = {
                channel: flipped(curve) for channel, curve in _curves_of(ordered[at + 1]).items()}
    return curves
