import QtQuick
import QtQuick.Controls

PanelFrame {
    id: panel
    panelName: "structure"
    title: backend.dockTitles["structure"]
    Component.onCompleted: backend.register_named("mmdm_dock_structure", panel)

    ListView {
        id: theTree
        objectName: "mmdm_structure_tree"
        anchors.fill: parent
        clip: true
        model: backend.rowsModel
        ScrollBar.vertical: ScrollBar {
        }
        Component.onCompleted: backend.register_named("mmdm_structure_tree", theTree)

        delegate: Item {
            width: theTree.width
            height: 20

            Rectangle {
                anchors.fill: parent
                color: model.main ? backend.colorSelectionMain
                                  : (model.marked ? backend.colorSelectionMember : "transparent")
            }

            Label {
                anchors.verticalCenter: parent.verticalCenter
                x: 6 + model.indent * 12
                text: model.name
                color: model.marked ? backend.colorSelectionText : backend.colorWindowText
                font.bold: model.main
            }

            Label {
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: 8
                text: model.kindText
                color: model.marked ? backend.colorSelectionText : backend.colorText
            }
        }
    }

    Label {
        anchors.centerIn: parent
        text: "the rows of this session (the panel's own ticket draws them)"
        color: backend.colorMid
        visible: theTree.count === 0
    }
}
