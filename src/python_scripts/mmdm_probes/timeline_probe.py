import mmdm

FRAMES = (0, 1, 2, 30)


def call(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    print(answer['data'])
    if answer['error']:
        print(answer['error'])
    return answer


for frame in FRAMES:
    call('set_frame', frame=frame)
call('play_pause')
call('step_frame', frames=2)
call('playback')
call('set_frame', frame=FRAMES[0])
