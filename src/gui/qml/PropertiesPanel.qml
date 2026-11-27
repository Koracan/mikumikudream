import QtQuick
import QtQuick.Controls
import QtQuick.Controls.impl

PanelFrame {
    id: panel
    panelName: "properties"
    title: backend.dockTitles["properties"]

    readonly property var view: backend.propertiesPanel
    //   The pixels one notch of the wheel moves the panel by: the wheel is answered here so that a turn moves the panel
    //   at once, on any item of it, and the bar follows the same number.
    readonly property int wheelStep: 60
    //   The lane the bar stands in, kept out of the content at every width: the bar is drawn over the panel and the
    //   panel's own readings keep their right edge beside it rather than under it.
    readonly property int barLane: 12

    Component.onCompleted: backend.register_named("mmdm_dock_properties", panel)

    ScrollView {
        id: theBody
        objectName: "mmdm_properties_body"
        anchors.fill: parent
        clip: true
        Component.onCompleted: backend.register_named("mmdm_properties_body", theBody)

        //   The body is as tall as what it carries, so the view knows there is something below it to scroll to. A
        //   viewport with no height of its own would answer every turn of the wheel with the same pixels.
        contentWidth: availableWidth
        contentHeight: theContent.height

        ScrollBar.vertical: ScrollBar {
            id: theBar

            objectName: "mmdm_properties_scrollbar"
            parent: theBody
            x: theBody.mirrored ? 0 : theBody.width - width
            y: theBody.topPadding
            width: panel.barLane
            height: theBody.availableHeight
            policy: ScrollBar.AsNeeded
            //   The bar stands only while the content is taller than the viewport, and its handle stands with it
            //   instead of fading until someone happens to scroll.
            visible: size < 1.0
            active: size < 1.0
            Component.onCompleted: backend.register_named("mmdm_properties_scrollbar", theBar)
        }

        //   The wheel is answered by the panel and not left to the view's own animation: one notch moves the content by
        //   one step whatever item of the panel the pointer stands on (a channel button, a number cell, the plot, the
        //   blank space below the last cell), it stops at the two ends, and it is done before the call that turned it
        //   returns. It stands on the view rather than beside it, because the item under the pointer is what is asked
        //   first and a handler above the view would hear the turn only after the view had taken it.
        WheelHandler {
            id: theWheel

            onWheel: (event) => {
                const content = theBody.contentItem;
                if (content === null)
                    return;
                const moved = event.pixelDelta.y !== 0 ? event.pixelDelta.y
                                                      : event.angleDelta.y / 120 * panel.wheelStep;
                const last = Math.max(0, content.contentHeight - content.height);
                content.contentY = Math.max(0, Math.min(last, content.contentY - moved));
            }
        }

        //   The panel's content stands on an item of its own so that the panel has a blank space of its own: a
        //   press that lands on it, and on nothing a cell put there, gives the panel the keyboard, which is what
        //   takes the keyboard out of the cell that held it.
        Item {
            id: theContent
            width: Math.max(0, theBody.availableWidth - panel.barLane)
            height: Math.max(theColumn.implicitHeight, theBody.availableHeight)

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton

                onPressed: () => panel.forceActiveFocus()
            }

            Column {
                id: theColumn
                width: parent.width
                spacing: 6

                Label {
                    objectName: "mmdm_properties_state"
                    width: parent.width
                    padding: backend.panelInset
                    wrapMode: Text.Wrap
                    color: backend.colorWindowText
                    visible: text.length > 0
                    text: panel.view.stateText
                }

                //   The sentence a field's call refused with stands above the pages, because the page it was typed
                //   on is hidden in the very case a refusal comes from (no camera, no morph, no model) and would carry
                //   the sentence off with it.
                Label {
                    objectName: "mmdm_prop_problem_line"
                    width: parent.width
                    padding: backend.panelInset
                    wrapMode: Text.Wrap
                    color: backend.colorWindowText
                    visible: text.length > 0
                    text: panel.view.problem
                }

                //   The curve of the main selected key stands above the pages: the address of the key, its channels,
                //   the plot of one of them and that channel's four numbers. A key of another address brings the
                //   paragraph back to its first line, and a refresh of the same key does not.
                CurveSegment {
                    id: curvePage
                    view: panel.view
                }

                Column {
                    id: bonePage
                    objectName: "mmdm_prop_bone_page"
                    width: parent.width
                    spacing: 4
                    visible: panel.view.bonePage
                    height: visible ? implicitHeight : 0

                    Label {
                        objectName: "mmdm_prop_pose_line"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        wrapMode: Text.Wrap
                        color: backend.colorWindowText
                        text: panel.view.poseLine
                    }

                }

                //   The switch of the chain the selection is the goal of: it follows the bone's page and also stands on
                //   its own when a goal controller is the whole selection (a controller has no page of its own), so it
                //   belongs to no page. Three cells say what this frame carries - on, off, and none for a frame with no
                //   record - and the line under them says which frames carry that chain's record. The cell already
                //   chosen asks for nothing, because that record is the one already there.
                Column {
                    id: ikPage

                    readonly property int cellWidth: 34

                    width: parent.width
                    spacing: 4
                    visible: panel.view.ikPage
                    height: visible ? implicitHeight : 0

                    Row {
                        id: ikCells

                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        spacing: 4

                        //   The name of this one row stands on the cells' own line, taking what they leave: the three
                        //   words are one choice beside a label, not a section of three wide boxes.
                        Label {
                            objectName: "mmdm_prop_ik_label"
                            width: Math.max(0, ikCells.width - 3 * ikPage.cellWidth - 3 * ikCells.spacing)
                            height: ikOn.implicitHeight
                            text: panel.view.ikLabel
                            font.bold: true
                            color: backend.colorWindowText
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }

                        PanelChoice {
                            id: ikOn

                            objectName: "mmdm_prop_ik_on"
                            text: panel.view.ikOnLabel
                            width: ikPage.cellWidth
                            active: panel.view.ikState === "ik_on"
                            onClicked: if (!active) backend.ik_switch_on()
                            Component.onCompleted: backend.register_named("mmdm_prop_ik_on", ikOn)
                        }

                        PanelChoice {
                            id: ikOff

                            objectName: "mmdm_prop_ik_off"
                            text: panel.view.ikOffLabel
                            width: ikPage.cellWidth
                            active: panel.view.ikState === "ik_off"
                            onClicked: if (!active) backend.ik_switch_off()
                            Component.onCompleted: backend.register_named("mmdm_prop_ik_off", ikOff)
                        }

                        PanelChoice {
                            id: ikNone

                            objectName: "mmdm_prop_ik_none"
                            text: panel.view.ikNoneLabel
                            width: ikPage.cellWidth
                            active: panel.view.ikState === "ik_none"
                            onClicked: if (!active) backend.ik_switch_clear()
                            Component.onCompleted: backend.register_named("mmdm_prop_ik_none", ikNone)
                        }
                    }

                    Label {
                        objectName: "mmdm_prop_ik_records"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        wrapMode: Text.Wrap
                        color: backend.colorWindowText
                        visible: text.length > 0
                        text: panel.view.ikRecords
                        Component.onCompleted: backend.register_named("mmdm_prop_ik_records", this)
                    }
                }

                //   The external parent cell: where the selected node hangs on at this frame, the two dropdowns a bind
                //   names its target by, and the line saying which frames its own track carries a record on. The three
                //   words are the three states - bound to a target, bound to nothing, and a record whose target is gone -
                //   and the two cells under the dropdowns ask for one write each. The lists are the other models of this
                //   scene and their bones: a record naming this node's own model is an append parent's job.
                Column {
                    id: externalParentPage

                    readonly property int cellWidth: 64

                    width: parent.width
                    spacing: 4
                    visible: panel.view.externalParentPage
                    height: visible ? implicitHeight : 0

                    Label {
                        objectName: "mmdm_prop_external_parent_label"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        text: panel.view.externalParentLabel
                        font.bold: true
                        color: backend.colorWindowText
                        elide: Text.ElideRight
                    }

                    Label {
                        objectName: "mmdm_prop_external_parent_state"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        wrapMode: Text.Wrap
                        color: backend.colorWindowText
                        text: panel.view.externalParentText
                        Component.onCompleted: backend.register_named("mmdm_prop_external_parent_state", this)
                    }

                    PanelDropDown {
                        id: externalParentModel

                        objectName: "mmdm_prop_external_parent_model"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        model: panel.view.externalParentModelLabels
                        onPicked: (index) => backend.external_parent_model_chosen(index)
                        Component.onCompleted: backend.register_named("mmdm_prop_external_parent_model", this)
                    }

                    PanelDropDown {
                        id: externalParentBone

                        objectName: "mmdm_prop_external_parent_bone"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        model: panel.view.externalParentBones
                        onPicked: (index) => backend.external_parent_bone_chosen(index)
                        Component.onCompleted: backend.register_named("mmdm_prop_external_parent_bone", this)
                    }

                    Row {
                        id: externalParentCells

                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        spacing: 4

                        PanelChoice {
                            id: externalParentBind

                            objectName: "mmdm_prop_external_parent_bind"
                            text: panel.view.externalParentBindLabel
                            width: externalParentPage.cellWidth
                            enabled: panel.view.externalParentCanBind
                            onClicked: backend.external_parent_bound()
                            Component.onCompleted: backend.register_named("mmdm_prop_external_parent_bind", this)
                        }

                        PanelChoice {
                            id: externalParentUnbind

                            objectName: "mmdm_prop_external_parent_unbind"
                            text: panel.view.externalParentUnbindLabel
                            width: externalParentPage.cellWidth
                            enabled: panel.view.externalParentBound
                            onClicked: backend.external_parent_unbound()
                            Component.onCompleted: backend.register_named("mmdm_prop_external_parent_unbind", this)
                        }
                    }

                    Label {
                        objectName: "mmdm_prop_external_parent_records"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        wrapMode: Text.Wrap
                        color: backend.colorWindowText
                        visible: text.length > 0
                        text: panel.view.externalParentRecords
                        Component.onCompleted: backend.register_named("mmdm_prop_external_parent_records", this)
                    }
                }

                Column {
                    id: transformPage
                    objectName: "mmdm_prop_transform_page"
                    width: parent.width
                    spacing: 8
                    visible: panel.view.transformPage
                    height: visible ? implicitHeight : 0

                    Repeater {
                        model: panel.view.poseModel

                        delegate: PropertiesCell {
                            view: panel.view
                            component: model.component
                            rowLabel: model.label
                            cellText: model.text
                            canType: model.enabled
                            visible: transformPage.visible
                        }
                    }
                }

                Column {
                    id: morphPage
                    objectName: "mmdm_prop_morph_page"
                    width: parent.width
                    spacing: 8
                    visible: panel.view.morphPage
                    height: visible ? implicitHeight : 0

                    Label {
                        objectName: "mmdm_prop_morph_line"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        wrapMode: Text.Wrap
                        color: backend.colorWindowText
                        text: panel.view.morphLine
                    }

                    Repeater {
                        model: panel.view.morphModel

                        delegate: PropertiesCell {
                            view: panel.view
                            component: model.component
                            rowLabel: model.label
                            cellText: model.text
                            canType: model.enabled
                            visible: morphPage.visible
                        }
                    }
                }

                Column {
                    id: cameraPage
                    objectName: "mmdm_prop_camera_page"
                    width: parent.width
                    spacing: 8
                    visible: panel.view.cameraPage
                    height: visible ? implicitHeight : 0

                    Label {
                        objectName: "mmdm_prop_camera_line"
                        x: backend.panelInset
                        width: parent.width - 2 * backend.panelInset
                        wrapMode: Text.Wrap
                        color: backend.colorWindowText
                        text: panel.view.cameraLine
                    }

                    Repeater {
                        model: panel.view.cameraModel

                        delegate: PropertiesCell {
                            view: panel.view
                            component: model.component
                            rowLabel: model.label
                            cellText: model.text
                            canType: model.enabled
                            visible: cameraPage.visible
                        }
                    }

                    PanelCheckBox {
                        id: perspective
                        objectName: "mmdm_prop_camera_perspective"
                        text: panel.view.perspectiveLabel
                        visible: cameraPage.visible
                        onClicked: panel.view.perspective_toggled(checked)
                        Component.onCompleted: backend.register_named("mmdm_prop_camera_perspective", perspective)
                    }
                }
            }
        }
    }

    //   A switch is not a number: one click writes the record the frame it stands on takes, and the reading is what puts
    //   the box back, so a refusal leaves it showing the state the frame still has. The IK cells take no box back: their
    //   fill is a binding of the panel's own state, so nothing here writes it.
    Connections {
        target: panel.view

        function onChanged() {
            if (perspective.checked !== panel.view.perspective)
                perspective.checked = panel.view.perspective;
            //   The two dropdowns of the external parent cell follow the choice the panel holds: a model this scene lost
            //   takes its list down with it, and the boxes are told rather than keeping an entry nothing answers.
            if (externalParentModel.currentIndex !== panel.view.externalParentModelIndex)
                externalParentModel.currentIndex = panel.view.externalParentModelIndex;
            if (externalParentBone.currentIndex !== panel.view.externalParentBoneIndex)
                externalParentBone.currentIndex = panel.view.externalParentBoneIndex;
        }
    }

    //   The scroll view keeps its own place, so the paragraph above the pages is asked for it: another key starts at
    //   the top of the panel, and the same key refreshed where the reader left it.
    Connections {
        target: backend.curveSection

        function onAddress_changed() {
            if (theBody.contentItem)
                theBody.contentItem.contentY = 0;
        }
    }
}
