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

    //   One row of the three menus the table still answers for: the words, the tick and whether it can act all come from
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

    Menu {
        id: editMenu
        objectName: "mmdm_menu_edit"
        Component.onCompleted: backend.register_named("mmdm_menu_edit", editMenu)

        Instantiator {
            model: backend.menuModel.rows_of_menu("mmdm_menu_edit")
            delegate: theMenuRow
            onObjectAdded: (index, object) => {
                if (object.separatorBefore)
                    editMenu.insertItem(editMenu.count, theSeparator.createObject(null));
                editMenu.insertItem(editMenu.count, object);
            }
            onObjectRemoved: (index, object) => editMenu.removeItem(object)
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

        Instantiator {
            model: backend.menuModel.rows_of_menu("mmdm_menu_help")
            delegate: theMenuRow
            onObjectAdded: (index, object) => {
                if (object.separatorBefore)
                    helpMenu.insertItem(helpMenu.count, theSeparator.createObject(null));
                helpMenu.insertItem(helpMenu.count, object);
            }
            onObjectRemoved: (index, object) => helpMenu.removeItem(object)
        }
    }
}
