import traceback

import mmdm
from mmdm import window


#   A refusal is the one answer both a person and a caller can act on: the script writes nothing, and the sentence it says
#   is the line the window shows and the code 'mmdm python' leaves behind, the same way an operator's own refusal is.
Refused = mmdm.OperatorError


def call(_operator, **params):
    try:
        return getattr(mmdm.ops, _operator)(**params)
    except mmdm.OperatorError as failure:
        raise Refused(str(failure)) from None


#   The switch cell the properties reading carries for the selection: the chain whose goal the selection is, the frame
#   that reading stands on, and the records that chain's switch bone holds. A selection that is no chain's goal has no
#   cell at all, and the reading's own sentence says why.
def the_switch_cell():
    reading = call('properties')
    cell = dict(reading['ik'])
    cell['frame'] = reading['frame']
    if not cell['selected']:
        raise Refused("the selection is no IK chain's goal, so it carries no switch to write: %s; nothing was written"
                      % (cell['problem'] or 'select the bone or the controller a chain aims at'))
    return cell


def switch(driven):
    cell = the_switch_cell()
    written = call('ik_set_key', chain=cell['chain'], frame=cell['frame'], driven=driven)
    return {'chain': cell['chain'], 'frame': cell['frame'], 'driven': written['driven'],
            'written': bool(written.get('written'))}


#   The record this frame carries is what this call takes out: ik_set_key with no driven takes it out, and the chain then
#   reads on from the records that are left.
def clear():
    cell = the_switch_cell()
    call('ik_set_key', chain=cell['chain'], frame=cell['frame'])
    return {'chain': cell['chain'], 'frame': cell['frame'],
            'frames': [frame for frame in cell['switch_keys'] if frame != cell['frame']]}

def connect(backend):
    def problem(failure):
        traceback.print_exception(failure)
        backend.show_properties_problem(str(failure).strip().split("\n")[-1])

    def write(driven=None):
        reading = clear() if driven is None else switch(driven)
        backend.show_properties_problem("")
        return reading

    write_in_scope = mmdm.callback(write, on_failure=problem)
    backend.ik_switch_requested.connect(write_in_scope)
    backend.ik_clear_requested.connect(write_in_scope)
