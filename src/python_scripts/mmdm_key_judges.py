import mmdm_key_value
import mmdm_key_writes
from mmdm_key_writes import Refused

FRAME_END = 1000000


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
            raise Refused("the selected key is on the row '%s' (%s '%s'), and this action reads the keys of bones,"
                          " controllers, morphs and the scene camera only: the model row and the display-frame groups"
                          " stand for every key below them and carry none of their own, so leave those rows out of the"
                          " selection; nothing was written"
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


#   The two models are named by the label the readings give them (identity and the asset's own name): a clipboard
#   filled in one model lands in that one model, and a person reading the refusal has to see which two it means.
def the_same_model(keys, state, source):
    if not any(key['kind'] in mmdm_key_value.MODEL_KINDS and key['model'] != state['model_identity']
               for key in keys):
        return
    raise Refused("the key clipboard was filled in model %s and this session stands on model %s, so this clipboard does"
                  " not belong here: a clipboard crosses no model, and a controller key lands only where that model's"
                  " own plan names its controller; nothing was written"
                  % (_model_label(source['model'], source['name']),
                     _model_label(state['model_identity'], state['model_name'])))


def the_row_of_a_key(key, current, held):
    row = mmdm_key_writes.row_of(key['kind'], key['name'], current, held)
    if row:
        return mmdm_key_value.onto(key, row, key['name'])
    raise Refused("model %s has no %s named '%s', so the key copied from model %s cannot land here (a key is matched"
                  " by name); nothing was written"
                  % (current, key['kind'], key['name'], key['model']))


#   The batch asks the one judgement the write gate asks, per key, before the first one lands: ik_driving answers which
#   chain produces that bone's local rotation on that frame, whichever of the two sources it comes from. A controller is
#   not a bone of the model, so no chain drives one and none is asked about here.
def ik_locks(keys):
    moving = [key for key in keys
              if key['kind'] == mmdm_key_value.BONE and not mmdm_key_value.stands_where_it_was(key)]
    if not moving:
        return
    hits = []
    for key in moving:
        answer = mmdm_key_writes.call('ik_driving', name=key['name'], frame=key['frame'], model=key['model'])
        if answer['driven']:
            hits.append((key['name'], answer['chain'], key['frame']))
    if hits:
        raise Refused("the local rotation of %s at %s is produced by the chain %s, which this motion has switched on"
                      " there: switch that chain's IK off at those frames with ik_key, or leave those rows out of the"
                      " selection; nothing was written"
                      % (_quoted(sorted({one[0] for one in hits})),
                         _span(sorted({one[2] for one in hits})),
                         _quoted(sorted({one[1] for one in hits}))))


def _model_label(identity, name):
    return identity if not name else "%s '%s'" % (identity, name)


def _quoted(names):
    return ', '.join("'%s'" % name for name in names)


def _span(frames):
    if len(frames) == 1:
        return 'frame %d' % frames[0]
    return 'frames %d to %d' % (frames[0], frames[-1])
