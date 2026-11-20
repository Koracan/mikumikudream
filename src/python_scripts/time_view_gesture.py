import mmdm

AGGREGATE = ('group', 'model')


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def the_rows():
    return call('row_model')['data']['rows']


def the_index_of(rows, identity):
    for at, row in enumerate(rows):
        if row['identity'] == identity:
            return at
    return -1


def the_held_keys():
    return [(one['row'], one['frame']) for one in call('time_view')['data']['selected_keys']]


def the_block(rows, anchor, clicked):
    first = the_index_of(rows, anchor[0])
    last = the_index_of(rows, clicked[0])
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


def add_the_key(key):
    call('select_key', row=key[0], frame=key[1], mode='add')


def a_block_from_the_anchor(clicked):
    shown = call('time_view')['data']
    anchor = (shown['selected_key_anchor_row'], shown['selected_key_anchor_frame'])
    keys = the_block(the_rows(), anchor, clicked)
    for key in keys:
        if key != clicked:
            add_the_key(key)
    add_the_key(clicked)


def a_click(gesture):
    if gesture['aggregate'] or gesture['key_frame'] is None:
        if not gesture['ctrl'] and not gesture['shift']:
            call('clear_key_selection')
        return
    clicked = (gesture['from_row'], gesture['key_frame'])
    if gesture['ctrl']:
        mode = 'remove' if clicked in the_held_keys() else 'add'
        call('select_key', row=clicked[0], frame=clicked[1], mode=mode)
    elif gesture['shift']:
        a_block_from_the_anchor(clicked)
    else:
        call('select_key', row=clicked[0], frame=clicked[1], mode='replace')


def a_rectangle(gesture):
    keys = []
    if gesture['from_row'] is not None:
        keys = the_block(the_rows(), (gesture['from_row'], gesture['from_frame']),
                         (gesture['to_row'], gesture['to_frame']))
    held = []
    if gesture['ctrl'] or gesture['shift']:
        held = the_held_keys()
    else:
        call('clear_key_selection')
    for key in keys:
        if key not in held:
            add_the_key(key)


def the_ruler(gesture):
    if gesture['phase'] == 'drag':
        if gesture['pointer'] != 'names':
            call('set_frame', frame=gesture['to_frame'])
    elif gesture['phase'] == 'release' and not gesture['band']:
        call('set_frame', frame=gesture['from_frame'])


gesture = call('time_gesture')['data']
if gesture['region'] == 'ruler':
    the_ruler(gesture)
elif gesture['region'] == 'grid' and gesture['phase'] == 'release':
    if gesture['band']:
        a_rectangle(gesture)
    else:
        a_click(gesture)
