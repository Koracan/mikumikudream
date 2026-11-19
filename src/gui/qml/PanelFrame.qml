import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: frame
    property string panelName: ""
    property string title: ""
    default property alias contentData: body.data

    color: backend.colorWindow
    border.width: 1
    border.color: backend.colorMid

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(22, theTitle.implicitHeight + 6)
            spacing: 4

            Label {
                id: theTitle
                text: frame.title
                color: backend.colorText
                leftPadding: backend.panelInset
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            ToolButton {
                objectName: "mmdm_dock_close_" + frame.panelName
                text: "\u2715"
                onClicked: backend.close_the_panel(frame.panelName)
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: backend.colorMid
        }

        Item {
            id: body
            Layout.fillWidth: true
            Layout.fillHeight: true
        }
    }
}
