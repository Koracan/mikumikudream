import mmdm

AGGREGATE = ('group', 'model')


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def shown_rows():
    shown = call('time_view')['data']
    rows = {row['identity']: row for row in call('row_model')['data']['rows']}
    return shown['start'], [rows[identity] for identity in shown['drawn'] if identity in rows]


def select_every_shown_key():
    start, rows = shown_rows()
    call('clear_key_selection')
    for row in rows:
        #   An aggregate row's key frames are the union of the rows under it, so its diamonds stand for no key a
        #   selection could hold and select_key refuses them by name.
        if row['kind'] in AGGREGATE:
            continue
        for frame in row['key_frames']:
            if frame >= start:
                call('select_key', row=row['identity'], frame=frame, mode='add')


select_every_shown_key()
