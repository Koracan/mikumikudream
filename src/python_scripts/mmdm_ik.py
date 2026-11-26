import mmdm


#   A refusal is the one answer both a person and a caller can act on: the script writes nothing, and the sentence it says
#   is the line the window shows and the code 'mmdm python' leaves behind, the same way an operator's own refusal is.
Refused = mmdm.ContextRefusedError

_REFUSALS = (mmdm.ContextRefusedError, mmdm.FlagScopeError, mmdm.InvalidParamsError, mmdm.UnknownOperatorError)


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
    except _REFUSALS:
        raise
    except RuntimeError as failure:
        held = getattr(failure, 'result', None)
        raise Refused(held.get('error') or str(failure)) from None
    if answer['error']:
        raise Refused(answer['error'])
    return answer['data']


#   The switch cell the properties reading carries for the selection: the chain whose goal the selection is, the frame
#   that reading stands on, and the records that chain's switch bone holds. A selection that is no chain's goal has no
#   cell at all, and the reading's own sentence says why.
def the_switch_cell():
    cell = call('properties')['ik']
    if not cell['selected']:
        raise Refused("the selection is no IK chain's goal, so it carries no switch to write: %s; nothing was written"
                      % (cell['problem'] or 'select the bone or the controller a chain aims at'))
    return cell


def switch(driven):
    cell = the_switch_cell()
    written = call('ik_key', chain=cell['chain'], frame=cell['frame'], driven=driven)
    return {'chain': cell['chain'], 'frame': cell['frame'], 'driven': written['driven'],
            'written': bool(written.get('written'))}


#   The record this frame carries is what this call takes out: ik_key with no driven takes it out, and the chain then
#   reads on from the records that are left.
def clear():
    cell = the_switch_cell()
    call('ik_key', chain=cell['chain'], frame=cell['frame'])
    return {'chain': cell['chain'], 'frame': cell['frame'],
            'frames': [frame for frame in cell['switch_keys'] if frame != cell['frame']]}
