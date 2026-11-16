import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ApplicationWindow {
    id: window
    objectName: "mmdm_main_window"
    visible: true
    width: 1280
    height: 800
    title: backend.title
    color: backend.colorWindow

    menuBar: ShellMenuBar {
    }

    SplitView {
        id: theShell
        anchors.fill: parent
        orientation: Qt.Vertical
        //   The second half of the key entry: a press the item that holds the keyboard let go arrives here, and the
        //   window's own table answers it. A press the table does not name stays outside and does nothing. With no
        //   item of the scene holding the keyboard, this one does, so the same entry answers there too.
        focus: true

        Keys.onPressed: (event) => {
            if (backend.key_pressed(event.key, event.modifiers))
                event.accepted = true
        }

        SplitView {
            id: theColumns
            orientation: Qt.Horizontal
            SplitView.minimumHeight: 200

            StructurePanel {
                id: theStructure
                SplitView.preferredWidth: 240
                SplitView.minimumWidth: 120
            }

            SplitView {
                id: theMiddle
                objectName: "mmdm_central"
                orientation: Qt.Vertical
                SplitView.fillWidth: true
                SplitView.minimumWidth: 240

                //   The two panes share the one length the old splitter divided. Until the divider is taken they are
                //   re-divided in the same proportion on every height the window takes; once it is taken the pixels
                //   are the person's and nothing moves them again on its own.
                property bool the_divider_was_taken: false

                function place_the_divider() {
                    if (the_divider_was_taken || height < 16)
                        return;
                    theViewport.SplitView.preferredHeight = height * 0.72;
                    theTimeline.SplitView.preferredHeight = height * 0.28;
                }

                //   The one switch the reset of a divider needs: give up the taken pixels and divide by proportion
                //   again.
                function the_divider_goes_back_to_its_default() {
                    the_divider_was_taken = false;
                    place_the_divider();
                }

                onHeightChanged: place_the_divider()
                Component.onCompleted: backend.register_named("mmdm_central", theMiddle)

                handle: Rectangle {
                    implicitHeight: 4
                    color: backend.colorMid
                    SplitHandle.onPressedChanged: {
                        if (SplitHandle.pressed)
                            theMiddle.the_divider_was_taken = true
                    }
                }

                ViewportPanel {
                    id: theViewport
                    SplitView.minimumHeight: 80
                }

                TimeViewPanel {
                    id: theTimeline
                    SplitView.minimumHeight: 80
                }
            }

            PropertiesPanel {
                id: theProperties
                SplitView.preferredWidth: 320
                SplitView.minimumWidth: 200
            }
        }

        ConsolePanel {
            id: theConsole
            visible: backend.consoleVisible
            SplitView.preferredHeight: 200
            SplitView.minimumHeight: 80
        }

        HelpPanel {
            id: theHelp
            visible: backend.helpVisible
            SplitView.preferredHeight: 160
            SplitView.minimumHeight: 60
        }
    }

    footer: Rectangle {
        id: theStatusBar
        objectName: "mmdm_statusbar"
        color: backend.colorWindow
        implicitHeight: 26
        Component.onCompleted: backend.register_named("mmdm_statusbar", theStatusBar)

        RowLayout {
            anchors.fill: parent
            spacing: 6

            Label {
                objectName: "mmdm_status_text"
                text: backend.statusText
                color: backend.colorWindowText
                elide: Text.ElideRight
                leftPadding: 6
                Layout.fillWidth: true
            }

            Label {
                objectName: "mmdm_statusbar_port"
                text: ""
                color: backend.colorWindowText
                Component.onCompleted: backend.register_named("mmdm_statusbar_port", this)
            }

            Button {
                objectName: "mmdm_statusbar_language"
                text: backend.languageText
                flat: true
                onClicked: backend.language_pressed()
                Component.onCompleted: backend.register_named("mmdm_statusbar_language", this)
            }

            ProgressBar {
                objectName: "mmdm_progress"
                visible: false
                from: 0
                to: 1
                value: 0
                Layout.preferredWidth: 240
                Component.onCompleted: backend.register_named("mmdm_progress", this)
            }

            Button {
                objectName: "mmdm_progress_cancel"
                visible: false
                text: "Cancel"
                onClicked: backend.progress_cancel_pressed()
                Component.onCompleted: backend.register_named("mmdm_progress_cancel", this)
            }
        }
    }

    FileDialog {
        id: theFileDialog
        objectName: "mmdm_file_dialog"
        Component.onCompleted: backend.register_named("mmdm_file_dialog", theFileDialog)
    }

    Connections {
        target: backend

        function onPane_requested(panel, pixels) {
            if (panel === "viewport") {
                theMiddle.the_divider_was_taken = true;
                theViewport.SplitView.preferredHeight = pixels;
            } else if (panel === "timeline") {
                theMiddle.the_divider_was_taken = true;
                theTimeline.SplitView.preferredHeight = pixels;
            } else if (panel === "structure")
                theStructure.SplitView.preferredWidth = pixels;
            else if (panel === "properties")
                theProperties.SplitView.preferredWidth = pixels;
            else if (panel === "console")
                theConsole.SplitView.preferredHeight = pixels;
        }
    }

    Component.onCompleted: {
        backend.register_named("mmdm_main_window", window);
        backend.attach_window(window);
    }
}
