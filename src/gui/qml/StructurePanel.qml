import QtQuick
import QtQuick.Controls

PanelFrame {
    id: panel
    panelName: "structure"
    title: backend.dockTitles["structure"]

    readonly property var view: backend.structureView

    Component.onCompleted: {
        backend.register_named("mmdm_dock_structure", panel)
        view.set_the_rows_model(backend.rowsModel)
    }

    Rectangle {
        id: header
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        height: 25
        color: backend.colorWindow
        clip: true

        Label {
            x: backend.panelInset
            width: Math.max(0, panel.view.objectWidth - 2 * backend.panelInset)
            height: parent.height
            verticalAlignment: Text.AlignVCenter
            text: panel.view.objectColumnLabel
            color: backend.colorWindowText
            elide: Text.ElideRight
        }

        Label {
            x: panel.view.objectWidth + backend.panelInset
            width: Math.max(0, panel.view.kindWidth - 2 * backend.panelInset)
            height: parent.height
            verticalAlignment: Text.AlignVCenter
            text: panel.view.kindColumnLabel
            color: backend.colorWindowText
            elide: Text.ElideRight
        }

        Label {
            x: panel.view.objectWidth + panel.view.kindWidth + backend.panelInset
            width: Math.max(0, panel.view.keysWidth - 2 * backend.panelInset)
            height: parent.height
            verticalAlignment: Text.AlignVCenter
            text: panel.view.keysColumnLabel
            color: backend.colorWindowText
            elide: Text.ElideRight
        }

        Rectangle {
            x: panel.view.objectWidth
            width: 1
            height: parent.height
            color: backend.colorMid
            visible: x < parent.width
        }

        Rectangle {
            x: panel.view.objectWidth + panel.view.kindWidth
            width: 1
            height: parent.height
            color: backend.colorMid
            visible: x < parent.width
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: backend.colorMid
        }

        MouseArea {
            x: panel.view.objectWidth - 2
            width: 4
            height: parent.height
            visible: pressed || (x + width <= header.width)
            cursorShape: Qt.SplitHCursor
            preventStealing: true
            property real startWidth: 0
            property real pressX: 0
            onPressed: (mouse) => {
                startWidth = panel.view.objectWidth
                pressX = mapToItem(header, mouse.x, 0).x
            }
            onPositionChanged: (mouse) => {
                if (pressed)
                    panel.view.set_the_column_width(0, Math.round(startWidth + mapToItem(header, mouse.x, 0).x - pressX))
            }
        }

        MouseArea {
            x: panel.view.objectWidth + panel.view.kindWidth - 2
            width: 4
            height: parent.height
            visible: pressed || (x + width <= header.width)
            cursorShape: Qt.SplitHCursor
            preventStealing: true
            property real startWidth: 0
            property real pressX: 0
            onPressed: (mouse) => {
                startWidth = panel.view.kindWidth
                pressX = mapToItem(header, mouse.x, 0).x
            }
            onPositionChanged: (mouse) => {
                if (pressed)
                    panel.view.set_the_column_width(1, Math.round(startWidth + mapToItem(header, mouse.x, 0).x - pressX))
            }
        }
    }

    Item {
        id: holder
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: header.bottom
        anchors.bottom: parent.bottom

        ListView {
            id: theTree
            objectName: "mmdm_structure_tree"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: horizontalBar.top
            clip: true
            activeFocusOnTab: true
            boundsBehavior: Flickable.StopAtBounds
            model: panel.view.rowsModel
            ScrollBar.vertical: ScrollBar {
                policy: ScrollBar.AlwaysOn
            }

            property real rowOffset: 0
            readonly property real lineWidth: Math.max(width, panel.view.columnsTotal)

            onContentYChanged: note_the_view()
            onRowOffsetChanged: note_the_view()
            onWidthChanged: clamp_the_offset()
            onLineWidthChanged: clamp_the_offset()

            function clamp_the_offset() {
                const most = Math.max(0, lineWidth - width)
                if (rowOffset > most)
                    rowOffset = most
                note_the_view()
            }

            function note_the_view() {
                panel.view.note_the_view(Math.round(width), Math.round(rowOffset), Math.round(contentY))
            }

            Component.onCompleted: {
                backend.register_named("mmdm_structure_tree", theTree)
                panel.view.note_the_list(theTree)
                note_the_view()
            }

            Keys.onPressed: (event) => handle_the_key(event)

            function handle_the_key(event) {
                if (event.key === Qt.Key_Delete) {
                    panel.view.delete_pressed()
                    event.accepted = true
                } else if (event.key === Qt.Key_Down) {
                    panel.view.move_the_current_row(1)
                    event.accepted = true
                } else if (event.key === Qt.Key_Up) {
                    panel.view.move_the_current_row(-1)
                    event.accepted = true
                } else if (event.key === Qt.Key_Left) {
                    panel.view.left_pressed()
                    event.accepted = true
                } else if (event.key === Qt.Key_Right) {
                    panel.view.right_pressed()
                    event.accepted = true
                } else if (event.key === Qt.Key_PageDown) {
                    scroll_by(height - 18)
                    event.accepted = true
                } else if (event.key === Qt.Key_PageUp) {
                    scroll_by(18 - height)
                    event.accepted = true
                } else if (event.key === Qt.Key_Home) {
                    contentY = 0
                    event.accepted = true
                } else if (event.key === Qt.Key_End) {
                    contentY = Math.max(0, contentHeight - height)
                    event.accepted = true
                }
            }

            function scroll_by(pixels) {
                contentY = Math.max(0, Math.min(Math.max(0, contentHeight - height), contentY + pixels))
            }

            delegate: Item {
                id: row
                width: theTree.width
                height: 18
                Keys.onPressed: (event) => theTree.handle_the_key(event)

                Item {
                    id: theLine
                    x: -theTree.rowOffset
                    width: theTree.lineWidth
                    height: row.height

                    Rectangle {
                        anchors.fill: parent
                        color: !model.marked ? "transparent"
                                               : (model.main ? backend.colorSelectionMain
                                                             : backend.colorSelectionMember)
                    }

                    //   The band is as wide as the gap between the cell and the name, so a press anywhere in it folds the
                    //   row and a press on the name still selects it; the mark stands on the cell's centre, two pixels
                    //   right of the band's.
                    Item {
                        id: indicator
                        objectName: "mmdm_structure_indicator"
                        x: nameText.x - width
                        width: 16
                        height: parent.height
                        visible: model.hasChildren

                        Chevron {
                            x: 4
                            y: (parent.height - height) / 2
                            pointsDown: model.expanded
                            ink: model.expanded ? backend.colorWindowText : backend.colorDisabledText
                        }
                    }

                    Text {
                        id: nameText
                        x: backend.panelInset + (model.indent + 1) * panel.view.indentation + 3
                        width: Math.max(0, panel.view.objectWidth - x)
                        height: parent.height
                        verticalAlignment: Text.AlignVCenter
                        text: model.name
                        elide: Text.ElideRight
                        color: model.marked ? backend.colorSelectionText : backend.colorText
                        font.bold: model.main && model.marked
                        ToolTip.visible: rowMouse.containsMouse && nameText.truncated
                        ToolTip.text: model.name
                        ToolTip.delay: 700
                    }

                    Text {
                        x: panel.view.objectWidth + backend.panelInset
                        width: Math.max(0, panel.view.kindWidth - 2 * backend.panelInset)
                        height: parent.height
                        verticalAlignment: Text.AlignVCenter
                        text: model.kindText
                        elide: Text.ElideRight
                        color: model.marked ? backend.colorSelectionText : backend.colorText
                    }

                    Text {
                        x: panel.view.objectWidth + panel.view.kindWidth + backend.panelInset
                        width: Math.max(0, panel.view.keysWidth - 2 * backend.panelInset)
                        height: parent.height
                        verticalAlignment: Text.AlignVCenter
                        text: model.keyFrames.length
                        elide: Text.ElideRight
                        color: model.marked ? backend.colorSelectionText : backend.colorText
                    }

                    Rectangle {
                        width: Math.min(parent.width, panel.view.objectWidth)
                        height: parent.height
                        color: "transparent"
                        border.width: 1
                        border.color: backend.colorMid
                        visible: theTree.activeFocus && panel.view.currentRow === model.identity
                    }

                    MouseArea {
                        id: rowMouse
                        anchors.fill: parent
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        hoverEnabled: true
                        preventStealing: true

                        onPressed: (mouse) => {
                            if (mouse.button === Qt.LeftButton) {
                                if (model.hasChildren && mouse.x >= indicator.x
                                        && mouse.x < indicator.x + indicator.width)
                                    panel.view.indicator_pressed(model.identity)
                                else
                                    panel.view.row_pressed(model.identity, mouse.modifiers)
                            } else if (mouse.button === Qt.RightButton) {
                                if (panel.view.open_the_row_menu(model.identity))
                                    rowMenu.popup(rowMouse, mouse.x, mouse.y)
                            }
                        }
                    }
                }
            }
        }

        ScrollBar {
            id: horizontalBar
            orientation: Qt.Horizontal
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            policy: ScrollBar.AlwaysOn
            visible: theTree.lineWidth > theTree.width + 0.5
            size: Math.min(1, theTree.width / Math.max(1, theTree.lineWidth))
            onPositionChanged: {
                if (pressed)
                    theTree.rowOffset = Math.max(0, Math.min(theTree.lineWidth - theTree.width,
                                                             position * theTree.lineWidth))
            }
            Binding {
                target: horizontalBar
                property: "position"
                value: theTree.rowOffset / Math.max(1, theTree.lineWidth)
                when: !horizontalBar.pressed
            }
        }
    }

    Connections {
        target: panel.view
        function onThe_current_row_moved(index) {
            theTree.positionViewAtIndex(index, ListView.Contain)
        }
    }

    Menu {
        id: rowMenu
        objectName: "mmdm_structure_row_menu"

        Instantiator {
            model: panel.view.rowMenu
            delegate: MenuItem {
                id: theMenuItem
                text: model.label
                enabled: model.enabled
                checkable: model.checkable
                onTriggered: panel.view.choose_the_menu_item(index)
                Binding {
                    target: theMenuItem
                    property: "checked"
                    value: model.checked
                    when: model.checkable
                }
            }
            onObjectAdded: (index, object) => rowMenu.insertItem(rowMenu.count, object)
            onObjectRemoved: (index, object) => rowMenu.removeItem(object)
        }
    }
}
