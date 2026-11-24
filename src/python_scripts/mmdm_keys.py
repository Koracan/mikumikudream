import mmdm_key_board
import mmdm_key_frames
import mmdm_key_judges
import mmdm_key_mirror
import mmdm_key_value
import mmdm_key_writes
from mmdm_key_judges import Collision, Refused


def copy_keys():
    keys = mmdm_key_judges.the_keys_of_the_selection()
    state = mmdm_key_writes.state()
    sheet = mmdm_key_board.hold(keys, state['frame'],
                                {'model': state['model_identity'], 'name': state['model_name'],
                                 'path': state['model_path']})
    return {'keys': len(keys), 'rows': _rows_of(keys), 'anchor': sheet['anchor'], 'source': sheet['source']['name']}


def cut_keys():
    reading = copy_keys()
    for key in mmdm_key_board.sheet()['keys']:
        mmdm_key_writes.delete_one(key)
    reading['deleted'] = reading['keys']
    return reading


def paste_keys():
    return _pasted(False)


def paste_keys_relatively():
    return _pasted(True)


def move_keys(frames, overwrite=False):
    if frames == 0:
        raise Refused("a move of 0 frames lands every key where it already stands: name a whole number of frames to"
                      " move by; nothing was written")
    keys = mmdm_key_judges.the_keys_of_the_selection()
    landing = mmdm_key_frames.moved(keys, frames)
    mmdm_key_judges.frames_inside(landing)
    if not overwrite:
        mmdm_key_judges.keys_in_the_way(landing, keys, 'moving %d frame(s)' % frames)
    mmdm_key_judges.ik_locks(landing)
    reading = _landed(landing)
    _left_behind(keys, landing)
    reading['delta'] = frames
    return reading


def scale_keys(percent):
    if percent <= 0:
        raise Refused("a scale of %d percent keeps or turns the window around, and only a share above zero stretches"
                      " or squeezes it in time; nothing was written" % percent)
    keys = mmdm_key_judges.the_keys_of_the_selection()
    landing = mmdm_key_frames.scaled(keys, percent)
    mmdm_key_judges.frames_inside(landing)
    mmdm_key_judges.one_frame_twice(landing, 'scaling by %d percent' % percent)
    mmdm_key_judges.keys_in_the_way(landing, keys, 'scaling by %d percent' % percent)
    mmdm_key_judges.ik_locks(landing)
    reading = _landed(landing)
    _left_behind(keys, landing)
    reading['percent'] = percent
    return reading


def reverse_keys():
    keys = mmdm_key_judges.the_keys_of_the_selection()
    landing = mmdm_key_frames.reversed_in_time(keys)
    mmdm_key_judges.frames_inside(landing)
    mmdm_key_judges.keys_in_the_way(landing, keys, 'reversing')
    mmdm_key_judges.ik_locks(landing)
    reading = _landed(landing)
    _left_behind(keys, landing)
    return reading


def sample_keys(step):
    if step <= 0:
        raise Refused("a sampling step of %d frame(s) is not a step: name a whole number of frames above zero;"
                      " nothing was written" % step)
    keys = mmdm_key_judges.the_keys_of_the_selection()
    first, last = mmdm_key_frames.window(keys)
    grid = mmdm_key_frames.on_a_grid(first, last, step)
    rows = sorted({key['row'] for key in keys})
    mmdm_key_judges.ik_locks([_a_key_landing_on(key, frame) for key in keys for frame in grid])
    mmdm_key_writes.select_rows(rows)
    for frame in grid:
        mmdm_key_writes.keypose(frame)
    _keys_off_the_grid(rows, first, last, grid)
    landed = [{'row': row, 'frame': frame} for row in rows for frame in grid]
    mmdm_key_writes.select(landed)
    return {'keys': len(landed), 'rows': len(rows), 'frames': [grid[0], grid[-1]], 'step': step, 'grid': grid}


def mirror_keys():
    keys = mmdm_key_judges.the_keys_of_the_selection()
    held = mmdm_key_writes.rows()
    landing = []
    mirrored = 0
    for key in keys:
        if not mmdm_key_mirror.is_bone(key):
            continue
        partner = mmdm_key_mirror.counterpart(key['name'])
        if not partner:
            landing.append(mmdm_key_mirror.turned_onto(key, key['row'], key['name']))
            continue
        row = mmdm_key_judges.the_counterpart_of_a_bone(key['name'], partner, key['model'], held)
        landing.append(mmdm_key_mirror.turned_onto(key, row, partner))
        mirrored += 1
    mmdm_key_judges.frames_inside(landing)
    mmdm_key_judges.ik_locks(landing)
    reading = _landed(landing)
    reading.update({'mirrored': mirrored, 'in_place': len(landing) - mirrored,
                    'untouched': len(keys) - len(landing)})
    return reading


def fold_records():
    return mmdm_key_writes.call('fold_records')


def _pasted(relative):
    sheet = mmdm_key_board.sheet()
    if sheet is None:
        raise Refused("the key clipboard is empty: copy or cut keys first, and the clipboard this action reads is the"
                      " one this session filled; nothing was written")
    state = mmdm_key_writes.state()
    current = state['model_identity']
    movement = state['frame'] - sheet['anchor'] if relative else 0
    landed = [mmdm_key_value.at(key, key['from_frame'] + movement) for key in sheet['keys']]
    mmdm_key_judges.the_same_model(landed, current)
    mmdm_key_judges.frames_inside(landed)
    held = mmdm_key_writes.rows()
    placed = [key if key['kind'] not in mmdm_key_value.MODEL_KINDS
              else mmdm_key_judges.the_row_of_a_key(key, current, held) for key in landed]
    mmdm_key_judges.ik_locks(placed)
    reading = _landed(placed)
    reading['relative'] = relative
    return reading


def _landed(keys):
    written = 0
    unchanged = 0
    for key in keys:
        data = mmdm_key_writes.write_one(key)
        if data.get('no_op'):
            unchanged += 1
        else:
            written += 1
    mmdm_key_writes.select(keys)
    first, last = mmdm_key_frames.window(keys)
    return {'keys': len(keys), 'written': written, 'no_op': unchanged, 'frames': [first, last]}


def _left_behind(keys, landing):
    staying = {(key['row'], key['frame']) for key in landing}
    for key in keys:
        if (key['from_row'], key['from_frame']) not in staying:
            mmdm_key_writes.delete_one(mmdm_key_value.at(key, key['from_frame']))


def _keys_off_the_grid(rows, first, last, grid):
    keep = set(grid)
    held = mmdm_key_writes.rows()
    for row in held:
        if row['identity'] not in rows:
            continue
        where = mmdm_key_writes.place(row['identity'], held)
        for frame in row['key_frames']:
            if first <= frame <= last and frame not in keep:
                mmdm_key_writes.delete_one({'kind': where['kind'], 'name': where['name'], 'frame': frame})


def _a_key_landing_on(key, frame):
    landed = dict(key)
    landed['frame'] = frame
    landed['value'] = {}
    return landed


def _rows_of(keys):
    return len({key['row'] for key in keys})
