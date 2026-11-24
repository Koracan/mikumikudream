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
    followed = _curves_that_follow(keys)
    landed = []
    for index, key in enumerate(keys):
        one = mmdm_key_value.at(key, first + last - key['frame'])
        if index in followed:
            one = mmdm_key_value.with_curves(one, followed[index])
        landed.append(one)
    return landed


def on_a_grid(first, last, step):
    return list(range(first, last, step)) + [last]


def flipped(curve):
    return (CURVE_MAXIMUM - curve[2], CURVE_MAXIMUM - curve[3], CURVE_MAXIMUM - curve[0], CURVE_MAXIMUM - curve[1])


def _rounded(number):
    return int(number + 0.5)


#   The key at the window's first frame keeps its own curve: after the reversal the segment it governs lies outside
#   the window, and no segment of the window mirrors it.
def _curves_that_follow(keys):
    by_row = {}
    for index, key in enumerate(keys):
        by_row.setdefault(key['row'], []).append(index)
    followed = {}
    for places in by_row.values():
        ordered = sorted(places, key=lambda index: keys[index]['frame'])
        for at in range(1, len(ordered)):
            before = keys[ordered[at - 1]]
            followed[ordered[at]] = {channel: flipped(curve)
                                     for channel, curve in mmdm_key_value.curves_of(before).items()}
    return followed
