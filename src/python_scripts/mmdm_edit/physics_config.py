from mmdm_edit import physics_config_dialog


def main():
    if not physics_config_dialog.ask():
        print('nothing was changed: the physics configuration box was not answered')


if __name__ == '__main__':
    main()
