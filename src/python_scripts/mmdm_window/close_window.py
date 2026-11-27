import mmdm
from mmdm import dialogs

QUIT_BUTTONS = (('save', 'dialog.quit.save'), ('discard', 'dialog.quit.discard'), ('cancel', 'dialog.quit.cancel'))


def main():
    if not mmdm.invoke_operator('state')['data']['dirty']:
        return True
    answer = dialogs.choice('dialog.quit.title', 'dialog.quit.question', QUIT_BUTTONS)
    if answer is None:
        print('the window was left open: nobody answered')
        return False
    if answer == 'cancel':
        return False
    if answer == 'save':
        import commands
        commands.the_commands.save_project()
        if mmdm.invoke_operator('state')['data']['dirty']:
            print('the window was left open: the project was not saved')
            return False
    return True


the_window_closes = main()
