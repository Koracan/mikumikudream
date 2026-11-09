import mmdm

BONE = 0
DRAG = 20.0


def call(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    for line in answer['log']:
        print(line)
    return answer


call('select_bone', index=BONE)
here = call('pixel_of', bone=BONE)['data']
px, py = here['pixel_x'], here['pixel_y']
call('beat_viewport')
call('gizmo_mouse', phase='press', x=px, y=py)
call('gizmo_mouse', phase='move', x=px + DRAG, y=py)
call('beat_viewport')
call('gizmo_mouse', phase='release', x=px + DRAG, y=py)
call('pixel_of', bone=BONE)
call('beat_viewport')
