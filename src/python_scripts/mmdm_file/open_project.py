import mmdm
from mmdm import dialogs
from mmdm_file import project_files


def main():
    path = dialogs.open_path('dialog.open-project.caption', project_files.FILTERS)
    if path is None:
        print('no project was opened: nobody answered')
        return
    answer = mmdm.invoke_operator('open_project', path=path)
    if answer['error']:
        print(answer['error'])


main()
