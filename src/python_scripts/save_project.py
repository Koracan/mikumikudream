import mmdm
import mmdm_dialogs


def main():
    path = mmdm.invoke_operator('state')['data']['project_path']
    if not path:
        path = mmdm_dialogs.save_path('dialog.save-project.caption', 'dialog.filter.project',
                                      '*.project.json *.json')
        if path is None:
            print('nothing was saved: nobody answered the save dialog')
            return
    answer = mmdm.invoke_operator('save_project', path=path)
    if answer['error']:
        print(answer['error'])


main()
