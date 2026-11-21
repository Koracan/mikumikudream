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
            //   The three lanes share one height with the console and the help pages: this one keeps what those two
            //   leave, and never the other way round, so switching a page on takes its own pixels and not the picture's.
            SplitView.fillHeight: true

            StructurePanel {
                id: theStructure
                visible: backend.structureVisible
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
                property bool divider_was_taken: false

                function place_divider() {
                    if (divider_was_taken || height < 16)
                        return;
                    theViewport.SplitView.preferredHeight = height * 0.72;
                    theTimeline.SplitView.preferredHeight = height * 0.28;
                }

                //   The one switch the reset of a divider needs: give up the taken pixels and divide by proportion
                //   again.
                function divider_goes_back_to_its_default() {
                    divider_was_taken = false;
                    place_divider();
                }

                onHeightChanged: place_divider()
                Component.onCompleted: backend.register_named("mmdm_central", theMiddle)

                handle: Rectangle {
                    implicitHeight: 4
                    color: backend.colorMid
                    SplitHandle.onPressedChanged: {
                        if (SplitHandle.pressed)
                            theMiddle.divider_was_taken = true
                    }
                }

                ViewportPanel {
                    id: theViewport
                    visible: backend.viewportVisible
                    SplitView.minimumHeight: 80
                }

                TimeViewPanel {
                    id: theTimeline
                    visible: backend.timelineVisible
                    SplitView.minimumHeight: 80
                }
            }

            PropertiesPanel {
                id: theProperties
                visible: backend.propertiesVisible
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

    //   The one question this window puts to a person: the answers are the call's own, so the buttons are built from
    //   the cells the call filled in, and one of them is the answer the call comes back with.
    Dialog {
        id: theChoice
        objectName: "mmdm_choice_dialog"
        visible: backend.choiceDialog.up
        title: backend.choiceDialog.question
        modal: true
        standardButtons: Dialog.NoButton
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.width - 120, 520)

        onRejected: backend.choiceDialog.dismiss()

        Component.onCompleted: backend.register_named("mmdm_choice_dialog", theChoice)

        ColumnLayout {
            spacing: 8

            Label {
                Layout.fillWidth: true
                text: backend.choiceDialog.question
                color: backend.colorText
                wrapMode: Text.Wrap
            }

            Repeater {
                model: backend.choiceDialog.options

                delegate: Button {
                    Layout.fillWidth: true
                    text: modelData
                    focus: index === 0
                    onClicked: backend.choiceDialog.choose(index)
                }
            }
        }
    }

    //   The one box this window puts a number in: the words it starts on are the caller's, and what comes back is the
    //   words the person accepted. A dismissal is an answer of the same shape (the empty string), so nothing here decides
    //   what an empty answer means.
    Dialog {
        id: theNumber
        objectName: "mmdm_number_dialog"
        visible: backend.numberDialog.up
        title: backend.numberDialog.question
        modal: true
        standardButtons: Dialog.NoButton
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.width - 120, 420)

        onRejected: backend.numberDialog.dismiss()
        onVisibleChanged: {
            if (visible) {
                theNumberField.text = backend.numberDialog.value;
                theNumberField.selectAll();
                theNumberField.forceActiveFocus();
            }
        }

        Component.onCompleted: backend.register_named("mmdm_number_dialog", theNumber)

        ColumnLayout {
            spacing: 8

            TextField {
                id: theNumberField
                objectName: "mmdm_number_field"
                Layout.fillWidth: true
                validator: IntValidator {
                }
                onAccepted: backend.numberDialog.accept(text)
                Keys.onEscapePressed: (event) => {
                    backend.numberDialog.dismiss();
                    event.accepted = true;
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Item {
                    Layout.fillWidth: true
                }

                Button {
                    objectName: "mmdm_number_dismiss"
                    text: backend.numberDialog.dismissLabel
                    onClicked: backend.numberDialog.dismiss()
                }

                Button {
                    objectName: "mmdm_number_accept"
                    text: backend.numberDialog.acceptLabel
                    onClicked: backend.numberDialog.accept(theNumberField.text)
                    Component.onCompleted: backend.register_named("mmdm_number_accept", this)
                }
            }
        }
    }

    FileDialog {
        id: theFileDialog
        objectName: "mmdm_file_dialog"
        Component.onCompleted: backend.register_named("mmdm_file_dialog", theFileDialog)
    }

    //   One pane takes the pixels a call named and the length it shares is divided again around them: the split view
    //   divides its panes on the layout it runs when it is first shown or resized, so the sizes it would write are
    //   written here and the preferred cells are kept in step for the next one. What a pane declares as its floor is
    //   honoured here as well, because the floor lives in this scene and nowhere else.
    Connections {
        target: backend

        function onPane_requested(panel, pixels) {
            if (panel === "viewport" || panel === "timeline") {
                theMiddle.divider_was_taken = true;
                const shared = theViewport.height + theTimeline.height;
                const viewport = panel === "viewport" ? pane_pixels(theViewport, pixels, false)
                                                      : shared - pane_pixels(theTimeline, pixels, false);
                theViewport.SplitView.preferredHeight = viewport;
                theTimeline.SplitView.preferredHeight = shared - viewport;
                theViewport.height = viewport;
                theTimeline.height = shared - viewport;
            } else if (panel === "structure" || panel === "properties") {
                const lane = panel === "structure" ? theStructure : theProperties;
                const taken = pane_pixels(lane, pixels, true);
                const change = taken - lane.width;
                lane.SplitView.preferredWidth = taken;
                lane.width = taken;
                theMiddle.width = theMiddle.width - change;
            } else if (panel === "console") {
                const taken = pane_pixels(theConsole, pixels, false);
                theConsole.SplitView.preferredHeight = taken;
                theConsole.height = taken;
            }
        }

        function pane_pixels(pane, pixels, horizontal) {
            const floor = horizontal ? pane.SplitView.minimumWidth : pane.SplitView.minimumHeight;
            return Math.max(pixels, floor);
        }
    }

    Component.onCompleted: {
        backend.register_named("mmdm_main_window", window);
        backend.attach_window(window);
    }
}
