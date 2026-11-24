import mmdm_key_value

CURVE_MAXIMUM = 127


def window(keys):
    frames = [key['frame'] for key in keys]
    return min(frames), max(frames)


def unchanged(keys):
    return [mmdm_key_value.at(key, key['frame']) for key in keys]


def moved(keys, frames):
    return [mmdm_key_value.at(key, key['frame'] + frames) for key in keys]


def scaled(keys, percent):
    first, _last = window(keys)
    return [mmdm_key_value.at(key, first + _rounded((key['frame'] - first) * percent / 100.0)) for key in keys]


def reversed_in_time(keys):
    first, last = window(keys)
    curves = _curves_of_the_turned_segments(keys)
    landed = []
    for key in keys:
        frame = first + last - key['frame']
        one = mmdm_key_value.at(key, frame)
        held = curves.get((key['row'], frame), {})
        if held:
            one = mmdm_key_value.with_curves(one, held)
        landed.append(one)
    return landed


def on_a_grid(first, last, step):
    return list(range(first, last, step)) + [last]


def flipped(curve):
    return (CURVE_MAXIMUM - curve[2], CURVE_MAXIMUM - curve[3], CURVE_MAXIMUM - curve[0], CURVE_MAXIMUM - curve[1])


def _rounded(number):
    return int(number + 0.5)


#   A segment's curve sits on its later key, so a reversed key takes the flipped curve of the old segment it now
#   governs; the window's first frame keeps the curve that slot already carried, because the segment it governs lies
#   outside the window and nothing of the window mirrors it.
def _curves_of_the_turned_segments(keys):
    by_row = {}
    for key in keys:
        by_row.setdefault(key['row'], []).append(key)
    curves = {}
    for row, held in by_row.items():
        ordered = sorted(held, key=lambda one: one['frame'])
        for at, key in enumerate(ordered):
            if at == 0:
                curves[(row, key['frame'])] = dict(mmdm_key_value.curves_of(ordered[0]))
                continue
            opposite = ordered[len(ordered) - at]
            curves[(row, key['frame'])] = {channel: flipped(curve)
                                           for channel, curve in mmdm_key_value.curves_of(opposite).items()}
    return curves
