import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

PanelFrame {
    id: panel
    panelName: "console"
    title: backend.dockTitles["console"]
    Component.onCompleted: backend.register_named("mmdm_dock_console", panel)

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 4
        spacing: 2

        ScrollView {
            id: theOutput
            objectName: "mmdm_console_output"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            Component.onCompleted: backend.register_named("mmdm_console_output", theOutput)

            TextArea {
                readOnly: true
                wrapMode: TextArea.Wrap
                color: backend.colorText
                text: backend.consolePanel.outputText
                background: Rectangle {
                    color: backend.colorBase
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 4

            Label {
                objectName: "mmdm_console_prompt"
                text: backend.consolePanel.prompt
                color: backend.colorWindowText
                Component.onCompleted: backend.register_named("mmdm_console_prompt", this)
            }

            TextField {
                id: theInput
                objectName: "mmdm_console_input"
                Layout.fillWidth: true
                placeholderText: backend.consolePanel.hint
                onAccepted: {
                    const code = text;
                    text = "";
                    backend.consolePanel.hand_the_typed_line_over(code);
                }
                Component.onCompleted: backend.register_named("mmdm_console_input", theInput)
            }

            Button {
                id: theRun
                objectName: "mmdm_console_run"
                text: backend.consolePanel.runLabel
                onClicked: {
                    const code = theInput.text;
                    theInput.text = "";
                    backend.consolePanel.hand_the_typed_line_over(code);
                }
                Component.onCompleted: backend.register_named("mmdm_console_run", theRun)
            }
        }
    }
}
