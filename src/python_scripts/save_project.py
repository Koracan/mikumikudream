import mmdm
import mmdm_dialogs
import mmdm_project_files


def main():
    path = mmdm.invoke_operator('state')['data']['project_path']
    if not path:
        path = mmdm_dialogs.save_path('dialog.save-project.caption', mmdm_project_files.FILTERS)
        if path is None:
            print('nothing was saved: nobody answered the save dialog')
            return
        path = mmdm_project_files.with_extension(path)
    answer = mmdm.invoke_operator('save_project', path=path, encoding=mmdm_project_files.encoding_of(path))
    if answer['error']:
        print(answer['error'])


main()
