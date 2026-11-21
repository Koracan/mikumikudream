import QtQuick
import QtQuick.Controls

MenuBar {
    id: bar
    objectName: "mmdm_menubar"
    Component.onCompleted: backend.register_named("mmdm_menubar", bar)

    Component {
        id: theSeparator
        MenuSeparator {
        }
    }

    //   One row of the one menu the table still answers for: the words, the tick and whether it can act all come from
    //   the model, and a click lands on the one entry every row of that table lands on.
    Component {
        id: theMenuRow

        ShellMenuRow {
            id: theTableRow
            text: model.label
            checkable: model.checkable
            enabled: model.enabled
            shortcutText: model.shortcut
            property bool separatorBefore: model.separatorBefore

            Binding {
                target: theTableRow
                property: "checked"
                value: model.checked
                when: model.checkable
            }
            onTriggered: backend.menu_row_triggered(model.name)
        }
    }

    //   The File menu is this file's own rows: each of them is an Action, so a criterion finds it by its object name and
    //   triggers it, and the one translation pass fills its words. The six that run a command of the data root are off
    //   while that module is not there; a disabled Action's trigger is not evaluated at all.
    Menu {
        id: fileMenu
        objectName: "mmdm_menu_file"
        Component.onCompleted: backend.register_named("mmdm_menu_file", fileMenu)
        delegate: ShellMenuRow {
        }

        ShellAction {
            objectName: "mmdm_action_new_project"
            onTriggered: backend.newProject()
        }

        ShellAction {
            objectName: "mmdm_action_import_pmx"
            enabled: backend.commandsReady
            onTriggered: commands.import_model()
        }

        ShellAction {
            objectName: "mmdm_action_import_vmd"
            enabled: backend.commandsReady
            onTriggered: commands.import_motion()
        }

        ShellAction {
            objectName: "mmdm_action_open_project"
            enabled: backend.commandsReady
            onTriggered: commands.open_project()
        }

        ShellAction {
            objectName: "mmdm_action_save_project"
            enabled: backend.commandsReady
            onTriggered: commands.save_project()
        }

        ShellAction {
            objectName: "mmdm_action_export_baked_vmd"
            enabled: backend.commandsReady
            onTriggered: commands.export_baked_vmd()
        }

        MenuSeparator {
        }

        ShellAction {
            objectName: "mmdm_action_quit"
            enabled: backend.commandsReady
            onTriggered: commands.quit()
        }
    }

    //   The Edit menu is this file's own rows as well: undo and redo are greyed while the history holds nothing to move,
    //   and the start-frame row runs the data root's dialog command as the File rows do.
    Menu {
        id: editMenu
        objectName: "mmdm_menu_edit"
        Component.onCompleted: backend.register_named("mmdm_menu_edit", editMenu)
        delegate: ShellMenuRow {
        }

        ShellAction {
            objectName: "mmdm_action_undo"
            enabled: backend.canUndo
            onTriggered: backend.undo()
        }

        ShellAction {
            objectName: "mmdm_action_redo"
            enabled: backend.canRedo
            onTriggered: backend.redo()
        }

        ShellAction {
            objectName: "mmdm_action_keypose"
            onTriggered: backend.keypose()
        }

        ShellAction {
            objectName: "mmdm_action_edit_start_frame"
            enabled: backend.commandsReady
            onTriggered: commands.set_start_frame()
        }
    }

    Menu {
        id: viewMenu
        objectName: "mmdm_menu_view"
        Component.onCompleted: backend.register_named("mmdm_menu_view", viewMenu)

        Instantiator {
            model: backend.menuModel.rows_of_menu("mmdm_menu_view")
            delegate: theMenuRow
            onObjectAdded: (index, object) => {
                if (object.separatorBefore)
                    viewMenu.insertItem(viewMenu.count, theSeparator.createObject(null));
                viewMenu.insertItem(viewMenu.count, object);
            }
            onObjectRemoved: (index, object) => viewMenu.removeItem(object)
        }
    }

    Menu {
        id: helpMenu
        objectName: "mmdm_menu_help"
        Component.onCompleted: backend.register_named("mmdm_menu_help", helpMenu)
        delegate: ShellMenuRow {
        }

        ShellAction {
            objectName: "mmdm_action_help_usage"
            onTriggered: backend.helpUsage()
        }

        ShellAction {
            objectName: "mmdm_action_help_about"
            onTriggered: backend.helpAbout()
        }
    }
}
