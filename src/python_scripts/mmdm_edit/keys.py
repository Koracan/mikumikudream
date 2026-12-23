from mmdm_edit import key_board
from mmdm_edit import key_judges
from mmdm_edit import key_value
from mmdm_edit import key_writes
from mmdm_edit.key_writes import Refused


def copy_keys():
    keys = key_judges.the_keys_of_the_selection()
    state = key_writes.state()
    model = state['model']
    sheet = key_board.hold(keys, state['frame'],
                                {'model': model['identity'] if model is not None else '',
                                 'name': model['name'] if model is not None else '',
                                 'path': model['path'] if model is not None else ''})
    return {'keys': len(keys), 'rows': _rows_of(keys), 'anchor': sheet['anchor'], 'source': sheet['source']['name']}


def cut_keys():
    reading = copy_keys()
    for key in key_board.sheet()['keys']:
        key_writes.delete_one(key)
    reading['deleted'] = reading['keys']
    return reading


def paste_keys():
    sheet = key_board.sheet()
    if sheet is None:
        raise Refused("the key clipboard is empty: copy or cut keys first, and the clipboard this action reads is the"
                      " one this session filled; nothing was written")
    state = key_writes.state()
    model = state['model']
    current = model['identity'] if model is not None else ''
    movement = state['frame'] - sheet['anchor']
    landed = [key_value.at(key, key['from_frame'] + movement) for key in sheet['keys']]
    key_judges.the_same_model(landed, state, sheet['source'])
    key_judges.frames_inside(landed)
    held = key_writes.rows()
    placed = [key if key['kind'] not in key_value.MODEL_KINDS
              else key_judges.the_row_of_a_key(key, current, held) for key in landed]
    key_judges.ik_locks(placed)
    return key_writes.land(placed)


def _rows_of(keys):
    return len({key['row'] for key in keys})
