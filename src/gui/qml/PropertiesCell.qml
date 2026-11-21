import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

//   One cell of the properties panel: the row's own label above the field that holds its number. The field is the one
//   place a number is typed, and it hands every press to the panel instead of deciding anything itself: typing is a
//   preview, the confirm (Return) is the moment the number closes, and the keyboard leaving the cell is the confirm the
//   hand did not ask for. An arrow at each end of the field and a drag across it are the two other ways to move the
//   number, and both of them are one notch or a count of notches handed to the panel.
Column {
    id: cell

    property var view: null
    property string component: ""
    property string rowLabel: ""
    property string cellText: ""
    property bool canType: true

    //   The pixels one notch of a drag is worth.
    readonly property int the_pixels_of_a_notch: 4

    //   Whether this cell holds the keyboard: the item the window hands keys to, not the focus intent (which survives
    //   the window losing the foreground) and not the activation (which a window behind another one does not have).
    readonly property bool the_keyboard_is_here: field.Window.activeFocusItem === field

    width: parent ? parent.width : 0
    height: visible ? implicitHeight : 0
    spacing: 4

    Label {
        x: backend.panelInset
        width: parent.width - 2 * backend.panelInset
        text: cell.rowLabel
        visible: cell.rowLabel.length > 0
        wrapMode: Text.Wrap
        color: backend.colorWindowText
    }

    RowLayout {
        x: backend.panelInset
        width: parent.width - 2 * backend.panelInset
        spacing: 2

        StepArrow {
            pointsLeft: true
            name: "mmdm_prop_" + cell.component + "_left"
            the_cell_takes_it: cell.canType
            Layout.preferredWidth: implicitWidth
            Layout.fillHeight: true
            onStepped: cell.view.cell_stepped(cell.component, -1)
        }

        Item {
            id: theFieldPlace

            Layout.fillWidth: true
            Layout.preferredHeight: field.implicitHeight

            TextField {
                id: field

                anchors.fill: parent
                objectName: "mmdm_prop_" + cell.component
                text: cell.cellText
                enabled: cell.canType
                selectByMouse: true
                leftPadding: 6
                rightPadding: 6
                topPadding: 4
                bottomPadding: 4

                onTextEdited: cell.view.cell_edited(cell.component, field.text)
                onEditingFinished: cell.view.cell_left(cell.component)

                onActiveFocusChanged: {
                    cell.view.note_the_focus(cell.component, field.activeFocus);
                    if (field.activeFocus)
                        field.selectAll();
                }

                //   The Return a cell takes is the confirm of the number in it, and the item that holds the keyboard
                //   leaves the key to this row: nothing else in this window reads it while a cell has the focus.
                Keys.onReturnPressed: (event) => {
                    cell.view.cell_confirmed(cell.component);
                    field.focus = false;
                    event.accepted = true;
                }
                Keys.onEnterPressed: (event) => {
                    cell.view.cell_confirmed(cell.component);
                    field.focus = false;
                    event.accepted = true;
                }

                Component.onCompleted: backend.register_named(field.objectName, field)
            }

            //   A cell that does not hold the keyboard is a number to drag, not text to select: the press is taken here,
            //   so none of the drag reaches the text and no selection starts under the pointer. A press that moved fewer
            //   pixels than one notch was a click, and a click is what puts the keyboard into the cell.
            MouseArea {
                objectName: "mmdm_prop_" + cell.component + "_number"
                anchors.fill: parent
                enabled: !cell.the_keyboard_is_here && cell.canType
                cursorShape: cell.the_keyboard_is_here ? Qt.IBeamCursor : Qt.SizeHorCursor

                property real the_press_at: 0
                property int the_notches_sent: 0
                property bool the_drag_started: false

                onPressed: (mouse) => {
                    the_press_at = mouse.x;
                    the_notches_sent = 0;
                    the_drag_started = false;
                }
                onPositionChanged: (mouse) => {
                    if (!pressed)
                        return;
                    const dx = mouse.x - the_press_at;
                    if (!the_drag_started && Math.abs(dx) < cell.the_pixels_of_a_notch)
                        return;
                    the_drag_started = true;
                    const notches = Math.round(dx / cell.the_pixels_of_a_notch);
                    if (notches !== the_notches_sent) {
                        cell.view.cell_stepped(cell.component, notches - the_notches_sent);
                        the_notches_sent = notches;
                    }
                }
                onReleased: {
                    if (!the_drag_started)
                        field.forceActiveFocus();
                }
            }
        }

        StepArrow {
            pointsLeft: false
            name: "mmdm_prop_" + cell.component + "_right"
            the_cell_takes_it: cell.canType
            Layout.preferredWidth: implicitWidth
            Layout.fillHeight: true
            onStepped: cell.view.cell_stepped(cell.component, 1)
        }
    }

    //   The panel is the one place a cell's words are kept: when it writes a cell (a refresh, a step or the number a
    //   confirm landed) the scene is told, and this is the cell that hears it.
    Connections {
        target: cell.view

        function onCell_was_written(component, text) {
            if (component === cell.component && field.text !== text)
                field.text = text;
        }
    }
}
