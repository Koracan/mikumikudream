import mmdm

cell = mmdm.invoke_operator('state')['data']
path = cell['project_path']
if not path:
    asked = mmdm.invoke_operator('ask_path', kind='save-project')
    for line in asked['log']:
        print(line)
    path = asked['data']['path']
answer = mmdm.invoke_operator('save_project', path=path)
print(answer['log'][0])
