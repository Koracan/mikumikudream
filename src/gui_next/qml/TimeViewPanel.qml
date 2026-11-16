import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    objectName: "mmdm_time_view"
    color: backend.colorWindow
    border.width: 1
    border.color: backend.colorMid
    Component.onCompleted: backend.register_named("mmdm_time_view", panel)

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 4
        spacing: 4

        //   One line of controls: the same controls the widget row carried, laid out by a flow so a narrow window
        //   wraps them instead of cutting the last one off.
        Flow {
            id: theControls
            Layout.fillWidth: true
            Layout.preferredHeight: implicitHeight
            spacing: 6

            Button {
                id: thePlay
                objectName: "mmdm_time_view_play"
                text: backend.timeView.playLabel
                onClicked: backend.timeView.play_pause_pressed()
                Component.onCompleted: backend.register_named("mmdm_time_view_play", thePlay)
            }

            TextField {
                id: theFrame
                objectName: "mmdm_time_view_frame"
                width: 80
                text: backend.timeView.frameText
                validator: IntValidator {
                }
                onAccepted: backend.timeView.submit_the_frame(text)
                Component.onCompleted: backend.register_named("mmdm_time_view_frame", theFrame)
            }

            Label {
                objectName: "mmdm_time_view_range"
                width: Math.min(implicitWidth, 200)
                text: backend.timeView.rangeText
                color: backend.colorWindowText
                elide: Text.ElideRight
            }

            Label {
                objectName: "mmdm_time_view_time"
                width: Math.min(implicitWidth, 170)
                text: backend.timeView.timeText
                color: backend.colorWindowText
                elide: Text.ElideRight
            }

            Button {
                objectName: "mmdm_time_view_filter_selected"
                text: backend.timeView.filterSelectedLabel
                checkable: true
                checked: backend.timeView.filterName === "selected"
                onClicked: backend.timeView.choose_the_filter("selected")
            }

            Button {
                objectName: "mmdm_time_view_filter_keys"
                text: backend.timeView.filterKeysLabel
                checkable: true
                checked: backend.timeView.filterName === "with-keys"
                onClicked: backend.timeView.choose_the_filter("with-keys")
            }

            Button {
                objectName: "mmdm_time_view_filter_all"
                text: backend.timeView.filterAllLabel
                checkable: true
                checked: backend.timeView.filterName === "all"
                onClicked: backend.timeView.choose_the_filter("all")
            }
        }

        Rectangle {
            id: theGrid
            objectName: "mmdm_time_view_grid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: backend.colorBase
            border.width: 1
            border.color: backend.colorMid
            Component.onCompleted: backend.register_named("mmdm_time_view_grid", theGrid)

            Label {
                anchors.centerIn: parent
                text: "the rows, the keys and the playhead (the panel's own ticket draws them)"
                color: backend.colorMid
            }
        }

        Label {
            objectName: "mmdm_time_view_data"
            text: backend.timeView.dataText
            color: backend.colorWindowText
        }
    }
}
