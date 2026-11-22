import mmdm
import mmdm_dialogs


def save_project():
    path = mmdm.invoke_operator('state')['data']['project_path']
    if not path:
        path = mmdm_dialogs.save_path('dialog.save-project.caption', 'dialog.filter.project',
                                      '*.project.json *.json')
        if path is None:
            return 'nobody answered the save dialog'
    try:
        answer = mmdm.invoke_operator('save_project', path=path)
    except Exception as failure:
        return str(failure)
    return answer['error'] or None


def main():
    problem = save_project()
    if problem:
        print('nothing was saved: ' + problem)


if __name__ == '__main__':
    main()
