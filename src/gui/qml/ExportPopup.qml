import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

//   One export's progress, in the middle of the window and over everything else: while it is up no pointer event reaches
//   the window beneath it, and the keyboard gate is the window's own. It is modal and cannot be closed while the bake
//   runs; once the bake has ended its one key closes it.
Popup {
    id: thePopup
    objectName: "mmdm_export_popup"

    parent: Overlay.overlay
    width: 460
    x: Math.round((parent.width - width) / 2)
    y: Math.round((parent.height - height) / 2)
    visible: backend.exportPopup.visible
    modal: true
    dim: true
    focus: false
    closePolicy: Popup.NoAutoClose
    padding: 16

    Overlay.modal: Rectangle {
        objectName: "mmdm_export_popup_dim"
        color: "#66000000"

        MouseArea {
            objectName: "mmdm_export_popup_shield"
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            preventStealing: true
            onWheel: (wheel) => wheel.accepted = true
        }
    }

    background: Rectangle {
        color: backend.colorWindow
        border.width: 1
        border.color: backend.colorMid
        radius: 4
    }

    contentItem: ColumnLayout {
        spacing: 10

        Label {
            objectName: "mmdm_export_popup_title"
            text: backend.exportPopup.title
            color: backend.colorWindowText
            font.bold: true
            Layout.fillWidth: true
        }

        Label {
            objectName: "mmdm_export_popup_text"
            text: backend.exportPopup.text
            color: backend.colorWindowText
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        ProgressBar {
            objectName: "mmdm_export_popup_progress"
            visible: backend.exportPopup.running
            from: 0
            to: Math.max(1, backend.exportPopup.total)
            value: backend.exportPopup.frames
            Layout.fillWidth: true
        }

        Button {
            objectName: "mmdm_export_popup_button"
            text: backend.exportPopup.buttonText
            Layout.alignment: Qt.AlignRight
            onClicked: backend.export_popup_pressed()

            ToolTip.visible: hovered
            ToolTip.text: backend.exportPopup.buttonTooltip
        }
    }
}
