import mmdm

asked = mmdm.invoke_operator('time_start')
if asked['error']:
    print(asked['error'])
text = asked['data']['text']
if not text:
    print('the start frame was not changed: nobody answered')
else:
    try:
        frame = int(text)
    except ValueError:
        print('the start frame was not changed: "%s" is not a whole frame number' % text)
    else:
        answer = mmdm.invoke_operator('set_start_frame', frame=frame)
        print(answer['data'])
        if answer['error']:
            print(answer['error'])
