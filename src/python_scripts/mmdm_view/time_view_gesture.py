import json

import mmdm
from mmdm import window

AGGREGATE = ('group', 'model')
#   The cell a key selection stands on when the window publishes no row for its anchor or its main key: the model row
#   at frame -1.
NO_ANCHOR = ('model:0', -1)


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def rows():
    return call('row_model')['data']['rows']


def index_of(rows, identity):
    for at, row in enumerate(rows):
        if row['identity'] == identity:
            return at
    return -1


#   The keys the selection holds, row by row, the cell a block starts from and the main one of them: the three cells
#   the window publishes about its own key selection, read off the one row table both the structure view and the time
#   view stand on.
def selection():
    #   The row table is the window's last publish, so a script that wrote the selection in this same run sees the
    #   previous one unless it asks for the publish here.
    window.refresh_widgets()
    model = window.window().property('rowsModel')
    named = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    held = []
    anchor = NO_ANCHOR
    main = NO_ANCHOR
    for at in range(model.rowCount()):
        index = model.index(at, 0)
        frames = [int(frame) for frame in model.data(index, named['selectedKeyFrames'])]
        frame = int(model.data(index, named['mainKeyFrame']))
        anchor_frame = int(model.data(index, named['anchorKeyFrame']))
        if not frames and frame < 0 and anchor_frame < 0:
            continue
        identity = str(model.data(index, named['identity']))
        held += [(identity, one) for one in frames]
        if anchor_frame >= 0:
            anchor = (identity, anchor_frame)
        if frame >= 0:
            main = (identity, frame)
    return held, anchor, main


def held_keys():
    return selection()[0]


def block(rows, anchor, clicked):
    first = index_of(rows, anchor[0])
    last = index_of(rows, clicked[0])
    if last < 0:
        return []
    if first < 0:
        return [clicked] if clicked[1] in rows[last]['key_frames'] else []
    from_row, to_row = min(first, last), max(first, last)
    from_frame, to_frame = min(anchor[1], clicked[1]), max(anchor[1], clicked[1])
    keys = []
    for row in rows[from_row:to_row + 1]:
        if row['kind'] in AGGREGATE:
            continue
        for frame in row['key_frames']:
            if from_frame <= frame <= to_frame:
                keys.append((row['identity'], frame))
    return keys


def add_key(key):
    call('select_key', row=key[0], frame=key[1], mode='add')


def a_block_from_anchor(clicked):
    keys = block(rows(), selection()[1], clicked)
    for key in keys:
        if key != clicked:
            add_key(key)
    add_key(clicked)


def a_click(gesture):
    if gesture['aggregate'] or gesture['key_frame'] is None:
        if not gesture['ctrl'] and not gesture['shift']:
            call('clear_key_selection')
        return
    clicked = (gesture['from_row'], gesture['key_frame'])
    if gesture['ctrl']:
        mode = 'remove' if clicked in held_keys() else 'add'
        call('select_key', row=clicked[0], frame=clicked[1], mode=mode)
    elif gesture['shift']:
        a_block_from_anchor(clicked)
    else:
        call('select_key', row=clicked[0], frame=clicked[1], mode='replace')


def a_rectangle(gesture):
    keys = []
    if gesture['from_row'] is not None:
        keys = block(rows(), (gesture['from_row'], gesture['from_frame']),
                         (gesture['to_row'], gesture['to_frame']))
    held = []
    if gesture['ctrl'] or gesture['shift']:
        held = held_keys()
    else:
        call('clear_key_selection')
    for key in keys:
        if key not in held:
            add_key(key)


def ruler(gesture):
    if gesture['phase'] == 'drag':
        if gesture['pointer'] != 'names':
            call('set_frame', frame=gesture['to_frame'])
    elif gesture['phase'] == 'release' and not gesture['band']:
        call('set_frame', frame=gesture['from_frame'])


gesture = json.loads(window.window().property('timeView').gestureJson())
if gesture['region'] == 'ruler':
    ruler(gesture)
elif gesture['region'] == 'grid' and gesture['phase'] == 'release':
    if gesture['band']:
        a_rectangle(gesture)
    else:
        a_click(gesture)
