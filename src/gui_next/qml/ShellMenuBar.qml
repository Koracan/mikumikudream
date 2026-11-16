import QtQuick
import QtQml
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

    Menu {
        id: fileMenu
        objectName: "mmdm_menu_file"
        title: backend.menuTitles["mmdm_menu_file"]
        Component.onCompleted: backend.register_named("mmdm_menu_file", fileMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_file")
            delegate: MenuItem {
                id: theItem
                text: model.label
                checkable: model.checkable
                enabled: model.enabled
                property bool separatorBefore: model.separatorBefore
                Binding {
                    target: theItem
                    property: "checked"
                    value: model.checked
                    when: model.checkable
                }
                onTriggered: backend.menu_row_triggered(model.name)
            }
            onObjectAdded: (index, object) => {
                if (object.separatorBefore)
                    fileMenu.insertItem(fileMenu.count, theSeparator.createObject(null));
                fileMenu.insertItem(fileMenu.count, object);
            }
            onObjectRemoved: (index, object) => fileMenu.removeItem(object)
        }
    }

    Menu {
        id: editMenu
        objectName: "mmdm_menu_edit"
        title: backend.menuTitles["mmdm_menu_edit"]
        Component.onCompleted: backend.register_named("mmdm_menu_edit", editMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_edit")
            delegate: MenuItem {
                id: theItem
                text: model.label
                checkable: model.checkable
                enabled: model.enabled
                property bool separatorBefore: model.separatorBefore
                Binding {
                    target: theItem
                    property: "checked"
                    value: model.checked
                    when: model.checkable
                }
                onTriggered: backend.menu_row_triggered(model.name)
            }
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
        title: backend.menuTitles["mmdm_menu_view"]
        Component.onCompleted: backend.register_named("mmdm_menu_view", viewMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_view")
            delegate: MenuItem {
                id: theItem
                text: model.label
                checkable: model.checkable
                enabled: model.enabled
                property bool separatorBefore: model.separatorBefore
                Binding {
                    target: theItem
                    property: "checked"
                    value: model.checked
                    when: model.checkable
                }
                onTriggered: backend.menu_row_triggered(model.name)
            }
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
        title: backend.menuTitles["mmdm_menu_help"]
        Component.onCompleted: backend.register_named("mmdm_menu_help", helpMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_help")
            delegate: MenuItem {
                id: theItem
                text: model.label
                checkable: model.checkable
                enabled: model.enabled
                property bool separatorBefore: model.separatorBefore
                Binding {
                    target: theItem
                    property: "checked"
                    value: model.checked
                    when: model.checkable
                }
                onTriggered: backend.menu_row_triggered(model.name)
            }
            onObjectAdded: (index, object) => {
                if (object.separatorBefore)
                    helpMenu.insertItem(helpMenu.count, theSeparator.createObject(null));
                helpMenu.insertItem(helpMenu.count, object);
            }
            onObjectRemoved: (index, object) => helpMenu.removeItem(object)
        }
    }
}
