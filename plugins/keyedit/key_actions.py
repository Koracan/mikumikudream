from keyedit import key_keys
from keyedit import key_rules
from mmdm_edit import key_judges, key_value, key_writes
from mmdm_edit.key_writes import Refused


def move_keys(frames, overwrite=False):
    if frames == 0:
        raise Refused("a move of 0 frames lands every key where it already stands: name a whole number of frames to"
                      " move by; nothing was written")
    keys = key_judges.the_keys_of_the_selection()
    landing = key_rules.moved(keys, frames)
    key_judges.frames_inside(landing)
    if not overwrite:
        key_keys.keys_in_the_way(landing, keys, 'moving %d frame(s)' % frames)
    key_judges.ik_locks(landing)
    reading = key_writes.land(landing)
    key_keys.leave(keys, landing)
    reading['delta'] = frames
    return reading


def scale_keys(percent):
    if percent <= 0:
        raise Refused("a scale of %d percent keeps or turns the window around, and only a share above zero stretches"
                      " or squeezes it in time; nothing was written" % percent)
    keys = key_judges.the_keys_of_the_selection()
    landing = key_rules.scaled(keys, percent)
    key_judges.frames_inside(landing)
    key_keys.one_frame_twice(landing, 'scaling by %d percent' % percent)
    key_keys.keys_in_the_way(landing, keys, 'scaling by %d percent' % percent)
    key_judges.ik_locks(landing)
    reading = key_writes.land(landing)
    key_keys.leave(keys, landing)
    reading['percent'] = percent
    return reading


def reverse_keys():
    keys = key_judges.the_keys_of_the_selection()
    landing = key_rules.reversed_in_time(keys)
    key_judges.frames_inside(landing)
    key_keys.keys_in_the_way(landing, keys, 'reversing')
    key_judges.ik_locks(landing)
    reading = key_writes.land(landing)
    key_keys.leave(keys, landing)
    return reading


def sample_keys(step):
    if step <= 0:
        raise Refused("a sampling step of %d frame(s) is not a step: name a whole number of frames above zero;"
                      " nothing was written" % step)
    keys = key_judges.the_keys_of_the_selection()
    first, last = key_rules.window(keys)
    grid = key_rules.on_a_grid(first, last, step)
    by_row = {key['row']: key for key in keys}
    rows = sorted(by_row)
    key_judges.ik_locks((key_value.at(key, frame) for key in by_row.values() for frame in grid),
                        sampled_pose=True)
    key_keys.select_rows(rows)
    for frame in grid:
        key_writes.call('keypose', frame=frame)
    _keys_off_the_grid(rows, first, last, grid)
    landed = [{'row': row, 'frame': frame} for row in rows for frame in grid]
    key_writes.select(landed)
    return {'keys': len(landed), 'rows': len(rows), 'frames': [grid[0], grid[-1]], 'step': step, 'grid': grid}


def mirror_keys():
    keys = key_judges.the_keys_of_the_selection()
    held = key_writes.rows()
    landing = []
    mirrored = 0
    for key in keys:
        if not key_rules.is_bone(key):
            continue
        partner = key_rules.counterpart(key['name'])
        if not partner:
            landing.append(key_rules.turned_onto(key, key['row'], key['name']))
            continue
        row = key_keys.the_counterpart_of_a_bone(key['name'], partner, key['model'], held)
        landing.append(key_rules.turned_onto(key, row, partner))
        mirrored += 1
    key_judges.frames_inside(landing)
    key_judges.ik_locks(landing)
    reading = key_writes.land(landing)
    reading.update({'mirrored': mirrored, 'in_place': len(landing) - mirrored,
                    'untouched': len(keys) - len(landing)})
    return reading


def fold_records():
    return key_writes.call('fold_records')


def _keys_off_the_grid(rows, first, last, grid):
    keep = set(grid)
    held = key_writes.rows()
    for row in held:
        if row['identity'] not in rows:
            continue
        where = key_writes.place(row['identity'], held)
        for frame in row['key_frames']:
            if first <= frame <= last and frame not in keep:
                key_writes.delete_one({'kind': where['kind'], 'name': where['name'], 'frame': frame})
