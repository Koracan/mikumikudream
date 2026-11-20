import mmdm

asked = mmdm.invoke_operator('ask_path', kind='open-project')
path = asked['data']['path']
if not path:
    print('nothing was opened: the person cancelled')
else:
    answer = mmdm.invoke_operator('open_project', path=path)
    print(answer['data'])
    if answer['error']:
        print(answer['error'])
