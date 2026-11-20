import mmdm

asked = mmdm.invoke_operator('ask_path', kind='export-baked-vmd')
path = asked['data']['path']
if not path:
    print('nothing was exported: the person cancelled')
else:
    answer = mmdm.invoke_operator('export_baked_vmd', path=path)
    print(answer['data'])
    if answer['error']:
        print(answer['error'])
