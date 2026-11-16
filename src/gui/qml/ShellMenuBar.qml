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

    //   One row of any of the four menus. The menus differ only in the rows they are handed, so the row stands here once:
    //   its words on the left, the combination the keymap answered for it on the right, and the height the platform's own
    //   menu gave a row (the font's own height and four above it, four below it). The key text is a hint beside the row,
    //   never a second way in: no shortcut is registered, so the keyboard still reaches this window through one entry.
    Component {
        id: theMenuRow

        MenuItem {
            id: theItem
            text: model.label
            checkable: model.checkable
            enabled: model.enabled
            property bool separatorBefore: model.separatorBefore

            topPadding: 4
            bottomPadding: 4
            leftPadding: 6
            rightPadding: 6

            //   The height of a row is the platform's own rule for one (the font's height and four above it, four
            //   below it), read from the same metrics object the platform's style reads it from.
            implicitHeight: theRowMetrics.height + 8

            FontMetrics {
                id: theRowMetrics
                font: theItem.font
            }

            Binding {
                target: theItem
                property: "checked"
                value: model.checked
                when: model.checkable
            }
            onTriggered: backend.menu_row_triggered(model.name)

            contentItem: Item {
                id: theContent

                //   A row that can hold a tick leaves that column for the indicator the style draws at the same left
                //   padding this content starts at; the words begin after it, the key text sits against the right edge.
                readonly property real theIndicatorRoom: theItem.checkable ? theItem.indicator.width + theItem.spacing : 0

                implicitWidth: theLabel.implicitWidth
                    + (theShortcut.visible ? theShortcut.implicitWidth + theItem.spacing * 2 : 0)
                implicitHeight: Math.max(theLabel.implicitHeight, theShortcut.implicitHeight)

                Text {
                    id: theLabel
                    x: theContent.theIndicatorRoom
                    y: (parent.height - height) / 2
                    text: theItem.text
                    font: theItem.font
                    color: theItem.down || theItem.highlighted ? backend.colorHighlightedText : backend.colorText
                }

                Text {
                    id: theShortcut
                    anchors.right: parent.right
                    y: (parent.height - height) / 2
                    text: model.shortcut
                    visible: text.length > 0
                    font: theItem.font
                    color: theLabel.color
                }
            }
        }
    }

    Menu {
        id: fileMenu
        objectName: "mmdm_menu_file"
        title: backend.menuTitles["mmdm_menu_file"]
        Component.onCompleted: backend.register_named("mmdm_menu_file", fileMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_file")
            delegate: theMenuRow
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
        title: backend.menuTitles["mmdm_menu_view"]
        Component.onCompleted: backend.register_named("mmdm_menu_view", viewMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_view")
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
        title: backend.menuTitles["mmdm_menu_help"]
        Component.onCompleted: backend.register_named("mmdm_menu_help", helpMenu)

        Instantiator {
            model: backend.menuModel.rows_of_the_menu("mmdm_menu_help")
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