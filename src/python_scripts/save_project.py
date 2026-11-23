import os

import mmdm
import mmdm_dialogs

_FILTERS = [('dialog.filter.project-binary', '*.mmdm'), ('dialog.filter.project-text', '*.json')]


def _with_extension(path):
    return path if os.path.splitext(path)[1] else path + '.mmdm'


def _encoding(path):
    return 'text' if os.path.splitext(path)[1].lower() == '.json' else 'binary'


def main():
    path = mmdm.invoke_operator('state')['data']['project_path']
    if not path:
        path = mmdm_dialogs.save_path('dialog.save-project.caption', _FILTERS)
        if path is None:
            print('nothing was saved: nobody answered the save dialog')
            return
        path = _with_extension(path)
    answer = mmdm.invoke_operator('save_project', path=path, encoding=_encoding(path))
    if answer['error']:
        print(answer['error'])


main()
