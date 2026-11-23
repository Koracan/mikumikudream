import mmdm
import mmdm_dialogs
import mmdm_project_files


def main():
    path = mmdm_dialogs.open_path('dialog.open-project.caption', mmdm_project_files.FILTERS)
    if path is None:
        print('no project was opened: nobody answered')
        return
    answer = mmdm.invoke_operator('open_project', path=path)
    if answer['error']:
        print(answer['error'])


main()
