import mmdm

asked = mmdm.invoke_operator('ask_path', kind='open-motion')
path = asked['data']['path']
if not path:
    print('nothing was imported: the person cancelled')
else:
    answer = mmdm.invoke_operator('open_motion', path=path)
    for line in answer['log']:
        print(line)
