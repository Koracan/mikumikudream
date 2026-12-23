import mmdm

FRAMES = (0, 1, 2, 30)


def call(name, **params):
    answer = getattr(mmdm.ops, name)(**params)
    print(answer)
    return answer


for frame in FRAMES:
    call('set_frame', frame=frame)
call('play_pause', playing=True)
call('step_frame', frames=2)
call('playback')
call('set_frame', frame=FRAMES[0])
