import QtQuick
import QtQuick.Controls

//   A row the scene writes itself: an Action whose two display cells - the sentence a reader is told about it, and the
//   combination the keymap answered - stand here once, so the one translation pass can fill every row the same way.
Action {
    property bool pythonConnected: false
    property string toolTip
    property string shortcutText
    //   The sentence a row carries when the moment cannot take it: a row whose words are a reading of the selection sets
    //   this, and the menu shows it instead of the row's own tip while the row is greyed.
    property string reason
}
