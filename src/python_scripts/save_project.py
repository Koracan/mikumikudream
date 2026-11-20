import mmdm

path = mmdm.invoke_operator('state')['data']['project_path']
if not path:
    asked = mmdm.invoke_operator('ask_path', kind='save-project')
    path = asked['data']['path']
if not path:
    print('nothing was saved: the person cancelled')
else:
    answer = mmdm.invoke_operator('save_project', path=path)
    print(answer['data'])
    if answer['error']:
        print(answer['error'])
