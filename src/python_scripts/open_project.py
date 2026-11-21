import mmdm
import mmdm_dialogs


def main():
    path = mmdm_dialogs.open_path('dialog.open-project.caption', 'dialog.filter.project', '*.project.json *.json')
    if path is None:
        print('no project was opened: nobody answered')
        return
    answer = mmdm.invoke_operator('open_project', path=path)
    if answer['error']:
        print(answer['error'])


main()
