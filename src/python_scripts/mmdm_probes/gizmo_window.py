import mmdm
from mmdm import window

BONE = 0
DRAG = 20.0


def call(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    print(answer['data'])
    if answer['error']:
        print(answer['error'])
    return answer


# One model is named the way the readings write it down: the session keeps no "the model added last", so a script that
# means one model says which one.
MODEL = mmdm.invoke_operator('state')['data']['models'][0]['identity']
WIDTH, HEIGHT = window.viewport_canvas()

call('select_bone', index=BONE, model=MODEL)
here = call('pixel_of', width=WIDTH, height=HEIGHT, bone=BONE)['data']
px, py = here['pixel_x'], here['pixel_y']
call('beat', width=WIDTH, height=HEIGHT)
call('pointer_step', phase='press', x=px, y=py, width=WIDTH, height=HEIGHT)
call('pointer_step', phase='move', button='left', held=True, x=px + DRAG, y=py, width=WIDTH, height=HEIGHT)
call('beat', width=WIDTH, height=HEIGHT)
call('pointer_step', phase='release', button='left', x=px + DRAG, y=py, width=WIDTH, height=HEIGHT)
call('pixel_of', width=WIDTH, height=HEIGHT, bone=BONE)
call('beat', width=WIDTH, height=HEIGHT)

