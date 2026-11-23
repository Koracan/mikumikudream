import mmdm
import mmdm_dialogs

_FILTERS = [('dialog.filter.project-binary', '*.mmdm'), ('dialog.filter.project-text', '*.json')]


def main():
    path = mmdm_dialogs.open_path('dialog.open-project.caption', _FILTERS)
    if path is None:
        print('no project was opened: nobody answered')
        return
    answer = mmdm.invoke_operator('open_project', path=path)
    if answer['error']:
        print(answer['error'])


main()
