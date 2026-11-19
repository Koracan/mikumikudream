import QtQuick

//   A bar is a request and nothing else: it draws where the view says its handle stands and, while a hand drags it, it
//   says where the hand has taken it. It writes no cell of the view, so the scroll row is still written in one place.
Item {
    id: theBar
    property bool vertical: true
    property real start: 0
    property real handleSize: 1
    signal slid(real position)

    readonly property real theTrack: vertical ? height : width
    readonly property real theHandleLength: Math.min(theTrack, Math.max(12, handleSize * theTrack))
    readonly property real theDrawnStart: dragging ? theDragPosition : start
    readonly property real theHandleOffset: Math.min(theTrack - theHandleLength,
                                                     Math.max(0, theDrawnStart * theTrack))

    property bool dragging: false
    property real theDragPosition: 0

    visible: handleSize < 1

    Rectangle {
        anchors.fill: parent
        color: backend.colorWindow

        Rectangle {
            x: theBar.vertical ? 0 : theBar.theHandleOffset
            y: theBar.vertical ? theBar.theHandleOffset : 0
            width: theBar.vertical ? theBar.width : theBar.theHandleLength
            height: theBar.vertical ? theBar.theHandleLength : theBar.height
            color: backend.colorButton
        }
    }

    MouseArea {
        anchors.fill: parent
        property real theGrip: 0

        onPressed: (mouse) => {
            const at = theBar.vertical ? mouse.y : mouse.x;
            theGrip = Math.max(0, Math.min(theBar.theHandleLength, at - theBar.theHandleOffset));
            theBar.theDragPosition = Math.max(0, Math.min(1 - theBar.handleSize, theBar.theDrawnStart));
            theBar.dragging = true;
        }
        onPositionChanged: (mouse) => {
            if (!theBar.dragging || theBar.theTrack <= 0)
                return;
            const at = theBar.vertical ? mouse.y : mouse.x;
            const wanted = Math.max(0, Math.min(1 - theBar.handleSize, (at - theGrip) / theBar.theTrack));
            if (wanted === theBar.theDragPosition)
                return;
            theBar.theDragPosition = wanted;
            theBar.slid(wanted);
        }
        onReleased: theBar.dragging = false
        onCanceled: theBar.dragging = false
    }
}
