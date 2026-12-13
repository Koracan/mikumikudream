import mmdm
from mmdm import window
from mmdm_file import project_files


def main():
    path = window.open_path('dialog.open-project.caption', project_files.FILTERS)
    if path is None:
        print('no project was opened: nobody answered')
        return
    mmdm.ops.open_project(path=path)


if __name__ == '__main__':
    main()
