import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

PanelFrame {
    id: panel
    panelName: "console"
    title: backend.dockTitles["console"]
    Component.onCompleted: backend.register_named("mmdm_dock_console", panel)

    //   The line typed here is handed over on the Enter key and read back at the end of the session, under the prompt
    //   it was typed at.
    function type_a_line() {
        const line = theInput.text;
        theInput.clear();
        backend.consolePanel.hand_typed_line_over(line);
        //   A block that is still open hands the line under it its indentation, so that line is typed one level in
        //   rather than from the margin.
        if (backend.consolePanel.waiting)
            fill_in(backend.consolePanel.indentation());
    }

    function walk_history(step) {
        const line = step < 0 ? backend.consolePanel.earlier_line() : backend.consolePanel.later_line();
        fill_in(line);
    }

    function fill_in(line) {
        theInput.text = line;
        theInput.cursorPosition = theInput.length;
    }

    //   The session stands on the prompt line: the newest line is the one being read, so the page it is read in stays
    //   at its bottom whenever the session grows or the panel is resized.
    function scroll_to_the_bottom() {
        theTranscript.contentY = Math.max(0, theTranscript.contentHeight - theTranscript.height);
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: backend.colorBase

            Flickable {
                id: theTranscript
                objectName: "mmdm_console_output"
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: width
                contentHeight: Math.max(theSession.implicitHeight, height)
                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                }
                Component.onCompleted: backend.register_named("mmdm_console_output", theTranscript)
                onHeightChanged: panel.scroll_to_the_bottom()

                TextEdit {
                    id: theSession
                    //   A short session sits at the bottom of the page, right above the prompt; a longer one fills it
                    //   and scrolls.
                    y: Math.max(0, theTranscript.contentHeight - height)
                    width: theTranscript.width
                    height: implicitHeight
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    font: backend.consolePanel.font
                    color: backend.colorText
                    text: backend.consolePanel.outputText
                    onTextChanged: Qt.callLater(panel.scroll_to_the_bottom)
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: theInput.implicitHeight + 6
            color: backend.colorBase

            RowLayout {
                anchors.fill: parent
                anchors.margins: 3
                spacing: 0

                Label {
                    id: thePrompt
                    objectName: "mmdm_console_prompt"
                    text: backend.consolePanel.prompt
                    font: backend.consolePanel.font
                    color: backend.colorText
                    Component.onCompleted: backend.register_named("mmdm_console_prompt", thePrompt)
                }

                TextField {
                    id: theInput
                    objectName: "mmdm_console_input"
                    Layout.fillWidth: true
                    font: backend.consolePanel.font
                    color: backend.colorText
                    background: Rectangle {
                        color: "transparent"
                    }
                    onAccepted: panel.type_a_line()
                    Keys.onUpPressed: panel.walk_history(-1)
                    Keys.onDownPressed: panel.walk_history(1)
                    Component.onCompleted: backend.register_named("mmdm_console_input", theInput)
                }
            }
        }
    }
}
