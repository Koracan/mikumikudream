from mmdm_edit import key_value, key_writes
from mmdm_edit.key_writes import Refused

SHOWN = 3


class Collision(Refused):
    def __init__(self, sentence, count):
        super().__init__(sentence)
        self.count = count


def select_rows(rows):
    for index, row in enumerate(rows):
        key_writes.call('select_row', row=row, mode='replace' if index == 0 else 'add')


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
    for row in key_writes.rows():
        for frame in row['key_frames']:
            held.add((row['identity'], frame))
    standing = {(key['from_row'], key['from_frame']) for key in moving}
    blocked = [key for key in landing
               if (key['row'], key['frame']) in held and (key['row'], key['frame']) not in standing]
    if blocked:
        raise Collision("%s would land on %d key(s) this action does not carry (%s); nothing was written"
                        % (action, len(blocked), _places(blocked)), len(blocked))


def the_counterpart_of_a_bone(name, partner, model, held):
    row = key_writes.row_of(key_value.BONE, partner, model, held)
    if row:
        return row
    raise Refused("the bone '%s' pairs with '%s' by its name, and model %s carries no bone by that name: a mirrored"
                  " key landing nowhere would be a key dropped; nothing was written" % (name, partner, model))


def _places(keys):
    shown = ["%s '%s' at frame %d" % (key['kind'], key['name'], key['frame']) for key in keys[:SHOWN]]
    more = '' if len(keys) <= SHOWN else ' and %d more' % (len(keys) - SHOWN)
    return ', '.join(shown) + more


def leave(keys, landing):
    staying = {(key['row'], key['frame']) for key in landing}
    for key in keys:
        if (key['from_row'], key['from_frame']) not in staying:
            key_writes.delete_one(key_value.at(key, key['from_frame']))
