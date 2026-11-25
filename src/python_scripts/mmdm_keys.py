import mmdm_key_board
import mmdm_key_judges
import mmdm_key_value
import mmdm_key_writes
from mmdm_key_judges import Refused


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


def _pasted(relative):
    sheet = mmdm_key_board.sheet()
    if sheet is None:
        raise Refused("the key clipboard is empty: copy or cut keys first, and the clipboard this action reads is the"
                      " one this session filled; nothing was written")
    state = mmdm_key_writes.state()
    current = state['model_identity']
    movement = state['frame'] - sheet['anchor'] if relative else 0
    landed = [mmdm_key_value.at(key, key['from_frame'] + movement) for key in sheet['keys']]
    mmdm_key_judges.the_same_model(landed, state, sheet['source'])
    mmdm_key_judges.frames_inside(landed)
    held = mmdm_key_writes.rows()
    placed = [key if key['kind'] not in mmdm_key_value.MODEL_KINDS
              else mmdm_key_judges.the_row_of_a_key(key, current, held) for key in landed]
    mmdm_key_judges.ik_locks(placed)
    reading = mmdm_key_writes.land(placed)
    reading['relative'] = relative
    return reading


def _rows_of(keys):
    return len({key['row'] for key in keys})
