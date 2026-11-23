import QtQuick

Item {
    id: theRow
    property string theName: ""
    property var theKeyFrames: []
    property bool theMarked: false
    property bool theMain: false
    property bool theAggregate: false
    property var theSelectedFrames: []
    property int theMainKeyFrame: -1

    width: ListView.view ? ListView.view.width : 0
    height: backend.timeView.rowHeight

    Component.onCompleted: backend.timeView.note_a_row_node(true)
    Component.onDestruction: backend.timeView.note_a_row_node(false)

    Rectangle {
        anchors.fill: parent
        //   The band is the row's own place in the whole list, not its place in this page: the page starts at the
        //   scroll row, so the two are one coordinate only when they are added.
        color: (index + backend.timeView.scrollRow) % 2 === 1 ? backend.colorRowBand : "transparent"
    }

    Rectangle {
        width: Math.min(parent.width, backend.timeView.labelWidth)
        height: parent.height
        color: theRow.theMarked ? (theRow.theMain ? backend.colorSelectionMain : backend.colorSelectionMember)
                                : "transparent"
    }

    Text {
        x: 4
        width: Math.max(0, backend.timeView.labelWidth - 8)
        height: parent.height
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        text: theRow.theName
        color: theRow.theMarked ? backend.colorSelectionText : backend.colorWindowText
        font.bold: theRow.theMain
    }

    Canvas {
        anchors.fill: parent

        property int theZoom: backend.timeView.zoom
        property int theHalf: backend.timeView.diamondPaintHalf
        property int theScrollFrame: backend.timeView.scrollFrame
        property int theStartFrame: backend.timeView.startFrame
        property int theLabelWidth: backend.timeView.labelWidth
        property int theLineX: backend.timeView.lineX
        property var theKeys: theRow.theKeyFrames
        property var theSelectedFrames: theRow.theSelectedFrames
        property bool theAggregate: theRow.theAggregate
        property int theMainKeyFrame: theRow.theMainKeyFrame

        onTheMainKeyFrameChanged: requestPaint()
        onTheZoomChanged: requestPaint()
        onTheHalfChanged: requestPaint()
        onTheScrollFrameChanged: requestPaint()
        onTheStartFrameChanged: requestPaint()
        onTheLineXChanged: requestPaint()
        onTheKeysChanged: requestPaint()
        onTheSelectedFramesChanged: requestPaint()
        onTheAggregateChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        onPaint: {
            const ctx = getContext("2d");
            ctx.reset();
            ctx.clearRect(0, 0, width, height);
            const labelWidth = theLabelWidth;
            const zoom = theZoom;
            const scrollFrame = theScrollFrame;
            const lineX = theLineX;
            const lineWidth = 2;
            const selectedFrames = theSelectedFrames || [];
            const half = theHalf;
            const keys = theKeys || [];
            ctx.lineWidth = 1;
            ctx.strokeStyle = backend.colorMid;
            ctx.beginPath();
            ctx.moveTo(0, height - 0.5);
            ctx.lineTo(width, height - 0.5);
            ctx.stroke();
            ctx.beginPath();
            ctx.moveTo(labelWidth - 0.5, 0);
            ctx.lineTo(labelWidth - 0.5, height);
            ctx.stroke();
            //   The playhead crosses this row too: the ground the row paints is the one thing that would hide it, so the
            //   row paints it again over that ground and before its own keys.
            if (lineX >= labelWidth && lineX <= width) {
                ctx.fillStyle = backend.colorHighlight;
                ctx.fillRect(lineX - lineWidth / 2, 0, lineWidth, height);
            }
            for (let at = 0; at < keys.length; ++at) {
                //   The grid begins at the start frame: a key before it is still in the motion and is not drawn.
                if (keys[at] < theStartFrame)
                    continue;
                const x = labelWidth + (keys[at] - scrollFrame) * zoom;
                if (x < labelWidth - 4 || x > width + 4)
                    continue;
                const y = height / 2;
                //   The key the last click landed on is a pixel bigger than the other selected ones and wears a ring
                //   outside that: the hit radius stays the plain diamond's, so the ring is a mark and not a target.
                const isMain = !theAggregate && keys[at] === theMainKeyFrame;
                const reach = isMain ? half + 1 : half;
                const diamond = (radius) => {
                    ctx.beginPath();
                    ctx.moveTo(x, y - radius);
                    ctx.lineTo(x + radius, y);
                    ctx.lineTo(x, y + radius);
                    ctx.lineTo(x - radius, y);
                    ctx.closePath();
                };
                diamond(reach);
                //   An aggregate row's diamond is a derived mark and not a key, so it is drawn hollow: the shape says
                //   it cannot be picked, and the colour channel stays free to say which keys are selected.
                if (theAggregate) {
                    ctx.strokeStyle = backend.colorLink;
                    ctx.stroke();
                } else {
                    ctx.fillStyle = selectedFrames.indexOf(keys[at]) >= 0 ? backend.colorSelectedKey : backend.colorLink;
                    ctx.fill();
                    if (isMain) {
                        ctx.strokeStyle = backend.colorWindowText;
                        diamond(reach + 2);
                        ctx.stroke();
                    }
                }
            }
        }
    }
}
