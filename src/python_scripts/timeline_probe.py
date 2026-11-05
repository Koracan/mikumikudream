import mmdm

FRAMES = (0, 1, 2, 30)


def call(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    for line in answer['log']:
        print(line)
    return answer


for frame in FRAMES:
    call('set_frame', frame=frame)
call('play_pause')
call('play', ticks=2)
call('playback')
call('set_frame', frame=FRAMES[0])
