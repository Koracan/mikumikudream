import mmdm
from mmdm import window

AGGREGATE = ('group', 'model')


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def time_view():
    return window.window().property('timeView')


#   The rows the time view draws, in the order it draws them: its own filter over the one row table, which is what the
#   grid paints and what select-all selects.
def drawn_identities():
    #   The rows the view draws are its last publish, so a script that changed the filter in this same run sees the
    #   previous page unless it asks for the publish here.
    window.refresh_widgets()
    model = time_view().property('rowsModel')
    named = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    return [str(model.data(model.index(at, 0), named['identity'])) for at in range(model.rowCount())]


def shown_rows():
    rows = {row['identity']: row for row in call('row_model')['data']['rows']}
    return int(time_view().property('startFrame')), [rows[one] for one in drawn_identities() if one in rows]


def select_every_shown_key():
    start, rows = shown_rows()
    call('clear_key_selection')
    for row in rows:
        #   An aggregate row's key frames are the union of the rows under it, so its diamonds stand for no key a
        #   selection could hold and select_keys refuses them by name.
        if row['kind'] in AGGREGATE:
            continue
        call('select_keys', row=row['identity'], first_frame=start, mode='add')


select_every_shown_key()
