import QtQuick
import QtQuick.Controls

//   One cell of the properties panel: the row's own label above the field that holds its number. The field is the one
//   place a number is typed, and it hands every press to the panel instead of deciding anything itself: typing is a
//   preview, the confirm (Return, or the keyboard leaving) is the moment the number closes.
Column {
    id: cell

    property var view: null
    property string component: ""
    property string rowLabel: ""
    property string cellText: ""
    property bool canType: true

    width: parent ? parent.width : 0
    height: visible ? implicitHeight : 0
    spacing: 2

    Label {
        width: parent.width
        text: cell.rowLabel
        visible: cell.rowLabel.length > 0
        wrapMode: Text.Wrap
        color: backend.colorWindowText
    }

    TextField {
        id: field
        objectName: "mmdm_prop_" + cell.component
        width: parent.width
        text: cell.cellText
        enabled: cell.canType
        selectByMouse: true

        onTextEdited: cell.view.cell_edited(cell.component, field.text)
        onEditingFinished: cell.view.cell_confirmed(cell.component)

        onActiveFocusChanged: {
            cell.view.note_the_focus(cell.component, field.activeFocus);
            if (field.activeFocus)
                field.selectAll();
        }

        //   The Return a cell takes is the confirm of the number in it, and the item that holds the keyboard leaves the
        //   key to this row: nothing else in this window reads it while a cell has the focus.
        Keys.onReturnPressed: (event) => {
            cell.view.cell_confirmed(cell.component);
            event.accepted = true;
        }
        Keys.onEnterPressed: (event) => {
            cell.view.cell_confirmed(cell.component);
            event.accepted = true;
        }

        Component.onCompleted: backend.register_named(field.objectName, field)
    }

    //   The panel is the one place a cell's words are kept: when it writes a cell (a refresh, or the number a confirm
    //   landed) the scene is told, and this is the cell that hears it.
    Connections {
        target: cell.view

        function onThe_cell_was_written(component, text) {
            if (component === cell.component && field.text !== text)
                field.text = text;
        }
    }
}
