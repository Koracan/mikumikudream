import mmdm
from mmdm import dialogs


def main():
    path = dialogs.open_path('dialog.open-model.caption', [('dialog.filter.model', '*.pmx')])
    if path is None:
        print('no model was imported: nobody answered')
        return
    answer = mmdm.invoke_operator('add_model', path=path)
    if answer['error']:
        print(answer['error'])


main()
