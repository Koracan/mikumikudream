import mmdm
from mmdm import window
from mmdm_file import project_files


def main():
    path = mmdm.ops.state()['project_path']
    if not path:
        path = window.save_path('dialog.save-project.caption', project_files.FILTERS)
        if path is None:
            print('nothing was saved: nobody answered the save dialog')
            return
        path = project_files.with_extension(path)
    mmdm.ops.save_project(path=path, encoding=project_files.encoding_of(path))


if __name__ == '__main__':
    main()
