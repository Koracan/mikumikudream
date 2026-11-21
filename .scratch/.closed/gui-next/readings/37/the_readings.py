"""Ticket 37's readings: the selection carries its own identity.

  1. one add with 10 / 100 / 500 / 2000 keys already held, against the numbers this ticket was opened with;
  2. the two walls a View passes at 1 / 200 / 2000 keys held: set_frame on the frame the cursor already stands on
     (the door hands the view back, so the reading is the View's own copy) and select_bone (a door that builds a View,
     so the reading is its construction - which is where the selection used to be written into canonical bytes). A
     set_frame between two frames is not used for this: what it adds is the frame's own pose, hundreds of
     microseconds that have nothing to do with the selection;
  3. the identity one selection answers, read off appearance.view_key: the value this ticket changes is a reading;
  4. the set itself at every size, one leaf of the vector and above it: add, take out, add back, read through
     time_view.

Every reading is an operator call on one real session (miku.pmx + lamb-long.vmd), made through mmdm.invoke_operator
inside the measured binary's own python entry, so no control-port round trip is in them. One round is CALLS timed
calls and the round's median; the reading is the median of the ROUNDS round medians, every call timed on its own.

Run it from the repository root, once per build:

    <the window binary> python .scratch/gui-next/readings/37/the_readings.py -- \
        <miku.pmx> <lamb-long.vmd> build/readings/37
"""

import json
import os
import statistics
import sys
import time

import mmdm

ROUNDS = 7
CALLS = 51
SIZES = (10, 100, 500, 2000)
DOOR_SIZES = (1, 200, 2000)
SET_SIZE = 1035
SET_TAKEN_OUT = 5


def the_pool(rows):
    keys = []
    for row in rows:
        if row.get('kind') in ('model', 'group'):
            continue
        for frame in row.get('key_frames') or []:
            keys.append((row['identity'], frame))
    return keys


def hold(pool, count):
    mmdm.invoke_operator('clear_key_selection')
    for at in range(count):
        mmdm.invoke_operator('select_key', row=pool[at][0], frame=pool[at][1], mode='add')


def a_round(call, calls=CALLS):
    samples = []
    for index in range(calls):
        began = time.perf_counter()
        call(index)
        samples.append((time.perf_counter() - began) * 1000000.0)
    return samples


def the_reading(rounds):
    medians = [statistics.median(samples) for samples in rounds]
    return {'round_medians_us': [round(value, 3) for value in medians],
            'median_of_medians_us': round(statistics.median(medians), 3)}


def one_add(pool, count):
    fresh = pool[count:count + CALLS]
    return a_round(lambda index: mmdm.invoke_operator('select_key', row=fresh[index][0],
                                                      frame=fresh[index][1], mode='add'))


def the_held_keys():
    shown = mmdm.invoke_operator('time_view')['data']
    return [(one['row'], one['frame']) for one in shown['selected_keys']]


def the_view_key():
    return mmdm.invoke_operator('appearance')['data']['view_key']


def main(argv):
    model = argv[0] if argv else '.dsh/tda/miku.pmx'
    motion = argv[1] if len(argv) > 1 else '.dsh/lamb/lamb-long.vmd'
    shots = argv[2] if len(argv) > 2 else os.path.dirname(os.path.abspath(__file__))
    os.makedirs(shots, exist_ok=True)

    mmdm.invoke_operator('new_project')
    mmdm.invoke_operator('add_model', path=model)
    mmdm.invoke_operator('select_row', row='model:0')
    mmdm.invoke_operator('open_motion', path=motion)
    rows = mmdm.invoke_operator('row_model')['data']['rows']
    pool = the_pool(rows)
    print('== the session: %d row(s), %d key(s) to hold' % (len(rows), len(pool)))
    if len(pool) <= max(SIZES) + CALLS:
        raise SystemExit('this session carries %d key(s) and the largest reading needs %d'
                         % (len(pool), max(SIZES) + CALLS))

    numbers = {'pool': len(pool), 'rounds': ROUNDS, 'calls_per_round': CALLS}

    #   Every size is measured inside every round: a slow spell on this machine lands on all of them instead of on
    #   whichever one happened to be measured while it lasted, so the table reads as a shape and not as the weather.
    print('== one: one add with n keys already held')
    numbers['add'] = {}
    rounds = {count: [] for count in SIZES}
    for _round in range(ROUNDS):
        for count in SIZES:
            hold(pool, count)
            rounds[count].append(one_add(pool, count))
    for count in SIZES:
        record = the_reading(rounds[count])
        numbers['add'][count] = record
        print('  %5d held: one add %10.3f us   (round medians %s)'
              % (count, record['median_of_medians_us'],
                 ' / '.join('%.1f' % one for one in record['round_medians_us'])))

    state = mmdm.invoke_operator('state')['data']
    start, end = state['start_frame'], state['end_frame']
    standing = state['frame']
    print('== two: the doors a View passes through (timeline [%d, %d], the cursor on %d, physics %s)'
          % (start, end, standing, state['physics']))
    numbers['door'] = {'standing': standing, 'start_frame': start, 'end_frame': end}
    mmdm.invoke_operator('switch_physics', on=False)
    doors = (('hands_the_view_back', lambda: mmdm.invoke_operator('set_frame', frame=standing)),
             ('builds_the_view', lambda: mmdm.invoke_operator('select_bone', index=1)))
    rounds = {(label, count): [] for label, _door in doors for count in DOOR_SIZES}
    for _round in range(ROUNDS):
        for label, door in doors:
            for count in DOOR_SIZES:
                hold(pool, count)
                mmdm.invoke_operator('set_frame', frame=standing)
                rounds[(label, count)].append(a_round(lambda _index: door()))
    for label, _door in doors:
        numbers['door'][label] = {}
        for count in DOOR_SIZES:
            record = the_reading(rounds[(label, count)])
            numbers['door'][label][count] = record
            print('  %s, %5d held: %10.3f us   (round medians %s)'
                  % (label, count, record['median_of_medians_us'],
                     ' / '.join('%.1f' % one for one in record['round_medians_us'])))
    mmdm.invoke_operator('switch_physics', on=True)

    print('== three: the identity one selection answers')
    numbers['identity'] = {}
    for count in (1, 200, 2000):
        hold(pool, count)
        numbers['identity'][count] = the_view_key()
        print('  %5d held: view_key %s' % (count, numbers['identity'][count]))
    hold(pool, 3)
    numbers['identity']['the_same_three'] = the_view_key()
    print('  the same three keys held again: view_key %s' % numbers['identity']['the_same_three'])
    hold(pool, 4)
    numbers['identity']['the_first_four'] = the_view_key()
    print('  the first four keys held: view_key %s' % numbers['identity']['the_first_four'])

    print('== four: the set itself, one leaf of the vector and above it')
    hold(pool, SET_SIZE)
    held = the_held_keys()
    as_picked = [(pool[at][0], pool[at][1]) for at in range(SET_SIZE)]
    print('  %d held, read back through time_view: %d key(s), the order is the pick order: %s'
          % (SET_SIZE, len(held), held == as_picked))
    taken_out = [pool[at] for at in range(0, SET_SIZE, SET_SIZE // SET_TAKEN_OUT)]
    for key in taken_out:
        mmdm.invoke_operator('select_key', row=key[0], frame=key[1], mode='remove')
    left = the_held_keys()
    kept = [(pool[at][0], pool[at][1]) for at in range(SET_SIZE) if pool[at] not in taken_out]
    print('  %d taken out one at a time: %d left, in pick order with the gaps closed: %s'
          % (len(taken_out), len(left), left == kept))
    for key in taken_out:
        mmdm.invoke_operator('select_key', row=key[0], frame=key[1], mode='add')
    back = the_held_keys()
    once_each = (len(back) == SET_SIZE and len(set(back)) == SET_SIZE and sorted(back) == sorted(as_picked)
                 and back[-len(taken_out):] == taken_out)
    print('  the same %d keys added again: %d held, every key once, the added ones last in the order of the calls: %s'
          % (len(taken_out), len(back), once_each))
    mmdm.invoke_operator('clear_key_selection')
    numbers['set'] = {'held': len(held), 'as_picked': held == as_picked, 'left': len(left),
                      'gaps_closed': left == kept, 'back': len(back), 'once_each': once_each,
                      'taken_out': [list(key) for key in taken_out]}

    numbers['session'] = {'model': model, 'motion': motion, 'rows': len(rows),
                          'start_frame': start, 'end_frame': end, 'physics': state['physics']}
    with open(os.path.join(shots, 'the_readings.json'), 'w', encoding='utf-8') as handle:
        json.dump({'numbers': numbers}, handle, indent=1, ensure_ascii=False)
    print('== the readings are in %s' % os.path.join(shots, 'the_readings.json'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
