import mmdm
from mmdm import window

BONE = 0
DRAG = 20.0


def call(name, **params):
    answer = getattr(mmdm.ops, name)(**params)
    print(answer)
    return answer


# One model is named the way the readings write it down: the session keeps no "the model added last", so a script that
# means one model says which one.
MODEL = mmdm.ops.state()['models'][0]['identity']
WIDTH, HEIGHT = window.viewport_canvas()

call('_select_bone', index=BONE, model=MODEL)
here = call('_pixel_of', width=WIDTH, height=HEIGHT, bone=BONE)
px, py = here['pixel_x'], here['pixel_y']
call('beat', width=WIDTH, height=HEIGHT)
call('_pointer_step', phase='press', x=px, y=py, width=WIDTH, height=HEIGHT)
call('_pointer_step', phase='move', button='left', held=True, x=px + DRAG, y=py, width=WIDTH, height=HEIGHT)
call('beat', width=WIDTH, height=HEIGHT)
call('_pointer_step', phase='release', button='left', x=px + DRAG, y=py, width=WIDTH, height=HEIGHT)
call('_pixel_of', width=WIDTH, height=HEIGHT, bone=BONE)
call('beat', width=WIDTH, height=HEIGHT)

