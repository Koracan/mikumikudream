import mmdm_key_value
import mmdm_key_writes
from mmdm_key_writes import Refused

FRAME_END = 1000000
SHOWN = 3


class Collision(Refused):
    def __init__(self, sentence, count):
        super().__init__(sentence)
        self.count = count


def the_keys_of_the_selection():
    chosen = mmdm_key_writes.selection()
    if not chosen:
        raise Refused("no key is selected, and the keys are what this action works on: click the diamonds of the keys"
                      " in the time view, or drag a band over them, and run this again; nothing was written")
    held = mmdm_key_writes.rows()
    current = mmdm_key_writes.state()['model_identity']
    keys = []
    for row, frame in chosen:
        where = mmdm_key_writes.place(row, held)
        if where is None:
            raise Refused("the selected key at frame %d names the row '%s', which this session's row model no longer"
                          " holds (the model or its action changed under the selection); nothing was written"
                          % (frame, row))
        if where['kind'] not in mmdm_key_value.KINDS:
            raise Refused("the selected key is on the row '%s' (%s '%s'), and this action reads bone keys, morph keys"
                          " and the scene camera's key only: a chain's goal row and switch row have no key reader here,"
                          " so leave those rows out of the selection; nothing was written"
                          % (row, where['kind'], where['name']))
        if where['kind'] in mmdm_key_value.MODEL_KINDS and where['model'] != current:
            raise Refused("the selected key is on the row '%s', which belongs to model %s while this session stands on"
                          " model %s: select that model first; nothing was written"
                          % (row, where['model'], current))
        keys.append(key_at(where, frame))
    return keys


def key_at(where, frame):
    data = mmdm_key_writes.read_one(where, frame)
    if not data.get('found'):
        raise Refused("the %s '%s' carries no key at frame %d in this motion any more, so the selection points at"
                      " nothing that could be read; nothing was written"
                      % (where['kind'], where['name'], frame))
    if data.get('records', 1) > 1:
        raise Refused("the %s '%s' carries %d records at frame %d, so that frame's key is ambiguous (the evaluator"
                      " takes the first record in canonical order): fold_records is the one call that folds them, and"
                      " until then this action leaves them alone; nothing was written"
                      % (where['kind'], where['name'], data['records'], frame))
    return mmdm_key_value.a_key(where['kind'], where['name'], where['model'], where['row'], frame, data)


def frames_inside(keys):
    for key in keys:
        if 0 <= key['frame'] <= FRAME_END:
            continue
        raise Refused("the key of %s '%s' would land on frame %d, and no frame number reaches below 0 or above %d;"
                      " nothing was written" % (key['kind'], key['name'], key['frame'], FRAME_END))


def one_frame_twice(keys, action):
    seen = {}
    for key in keys:
        place = (key['row'], key['frame'])
        if place in seen:
            raise Refused("%s puts %s '%s' frame %d and frame %d on one frame (%d), and two keys on one frame have no"
                          " single value to carry; nothing was written"
                          % (action, key['kind'], key['name'], seen[place]['from_frame'], key['from_frame'],
                             key['frame']))
        seen[place] = key


def keys_in_the_way(landing, moving, action):
    held = set()
    for row in mmdm_key_writes.rows():
        for frame in row['key_frames']:
            held.add((row['identity'], frame))
    standing = {(key['from_row'], key['from_frame']) for key in moving}
    blocked = [key for key in landing
               if (key['row'], key['frame']) in held and (key['row'], key['frame']) not in standing]
    if blocked:
        raise Collision("%s would land on %d key(s) this action does not carry (%s); nothing was written"
                        % (action, len(blocked), _places(blocked)), len(blocked))


def the_same_model(keys, current):
    others = sorted({key['model'] for key in keys
                     if key['kind'] in mmdm_key_value.MODEL_KINDS and key['model'] != current})
    if others:
        raise Refused("the key clipboard was filled in model %s and this session stands on model %s, so this clipboard"
                      " does not belong here: a clipboard crosses no model; nothing was written"
                      % (_quoted(others), current))


def the_row_of_a_key(key, current, held):
    row = mmdm_key_writes.row_of(key['kind'], key['name'], current, held)
    if row:
        return mmdm_key_value.onto(key, row, key['name'])
    raise Refused("model %s has no %s named '%s', so the key copied from model %s cannot land here (a key is matched"
                  " by name); nothing was written"
                  % (current, key['kind'], key['name'], key['model']))


def the_counterpart_of_a_bone(name, partner, model, held):
    row = mmdm_key_writes.row_of(mmdm_key_value.BONE, partner, model, held)
    if row:
        return row
    raise Refused("the bone '%s' pairs with '%s' by its name, and model %s carries no bone by that name: a mirrored"
                  " key landing nowhere would be a key dropped; nothing was written" % (name, partner, model))


def ik_locks(keys):
    moving = [key for key in keys
              if key['kind'] == mmdm_key_value.BONE and not mmdm_key_value.stands_where_it_was(key)]
    if not moving:
        return
    cursor = mmdm_key_writes.state()['frame']
    moved = False
    hits = []
    try:
        for model in sorted({key['model'] for key in moving}):
            chains = _chains(model)
            if not chains:
                continue
            walking = {}
            for key in moving:
                if key['model'] != model:
                    continue
                naming = [chain for chain in chains if key['name'] in chain['bones']]
                for chain in naming:
                    if not chain['switch_keys']:
                        hits.append((key['name'], chain['name'], key['frame']))
                if naming and all(chain['switch_keys'] for chain in naming):
                    walking.setdefault(key['frame'], set()).add(key['name'])
            for frame in sorted(walking):
                try:
                    mmdm_key_writes.call('set_frame', frame=frame)
                except Refused:
                    continue
                moved = True
                hits.extend(_locked_at(model, sorted(walking[frame])))
    finally:
        if moved:
            mmdm_key_writes.call('set_frame', frame=cursor)
    if hits:
        raise Refused("the local rotation of %s at %s is produced by the model's own IK %s, which this motion has"
                      " switched on there: switch that chain's IK off at those frames with ik_key, or leave those rows"
                      " out of the selection; nothing was written"
                      % (_quoted(sorted({one[0] for one in hits})),
                         _span(sorted({one[2] for one in hits})),
                         _quoted(sorted({one[1] for one in hits}))))


def _chains(model):
    try:
        reading = mmdm_key_writes.call('ik_chains', model=model)
    except Refused:
        return []
    return [chain for chain in reading['chains'] if chain['kind'] == 'derived']


def _locked_at(model, names):
    try:
        reading = mmdm_key_writes.call('ik_chains', model=model)
    except Refused:
        return []
    hits = []
    for chain in reading['chains']:
        if chain['kind'] != 'derived' or not chain['driven']:
            continue
        for name in names:
            if name in chain['bones']:
                hits.append((name, chain['name'], reading['frame']))
    return hits


def _places(keys):
    shown = ["%s '%s' at frame %d" % (key['kind'], key['name'], key['frame']) for key in keys[:SHOWN]]
    more = '' if len(keys) <= SHOWN else ' and %d more' % (len(keys) - SHOWN)
    return ', '.join(shown) + more


def _quoted(names):
    return ', '.join("'%s'" % name for name in names)


def _span(frames):
    if len(frames) == 1:
        return 'frame %d' % frames[0]
    return 'frames %d to %d' % (frames[0], frames[-1])
