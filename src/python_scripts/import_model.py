import mmdm
import mmdm_dialogs


def main():
    path = mmdm_dialogs.open_path('dialog.open-model.caption', [('dialog.filter.model', '*.pmx')])
    if path is None:
        print('no model was imported: nobody answered')
        return
    answer = mmdm.invoke_operator('add_model', path=path)
    if answer['error']:
        print(answer['error'])


main()
