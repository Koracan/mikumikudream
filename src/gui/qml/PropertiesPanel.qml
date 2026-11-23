import QtQuick
import QtQuick.Controls
import QtQuick.Controls.impl

PanelFrame {
    id: panel
    panelName: "properties"
    title: backend.dockTitles["properties"]

    readonly property var view: backend.propertiesPanel

    Component.onCompleted: backend.register_named("mmdm_dock_properties", panel)

    ScrollView {
        id: theBody
        objectName: "mmdm_properties_body"
        anchors.fill: parent
        clip: true
        Component.onCompleted: backend.register_named("mmdm_properties_body", theBody)

        //   The panel's content stands on an item of its own so that the panel has a blank space of its own: a
        //   press that lands on it, and on nothing a cell put there, gives the panel the keyboard, which is what
        //   takes the keyboard out of the cell that held it.
        Item {
            id: theContent
            width: theBody.availableWidth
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

                    CheckBox {
                        id: perspective
                        objectName: "mmdm_prop_camera_perspective"
                        text: panel.view.perspectiveLabel
                        leftPadding: backend.panelInset
                        visible: cameraPage.visible
                        onClicked: panel.view.perspective_toggled(checked)
                        Component.onCompleted: backend.register_named("mmdm_prop_camera_perspective", perspective)

                        //   The box is the window's other checked control, and it wears the same pair of roles the
                        //   timeline's filters wear: the accent fill with the ink the platform puts on it while it is
                        //   on, the canvas and its hairline while it is off. The style's own indicator reads neither, so
                        //   it is drawn here.
                        indicator: Rectangle {
                            x: perspective.leftPadding
                            y: perspective.topPadding + (perspective.availableHeight - height) / 2
                            implicitWidth: 14
                            implicitHeight: 14
                            radius: 2
                            color: perspective.checked ? backend.colorCheckFill : backend.colorBase
                            border.width: perspective.checked ? 0 : 1
                            border.color: backend.colorMid

                            ColorImage {
                                anchors.centerIn: parent
                                visible: perspective.checked
                                color: backend.colorCheckText
                                source: "qrc:/qt-project.org/imports/QtQuick/Controls/Fusion/images/checkmark.png"
                            }
                        }
                    }
                }
            }
        }
    }

    //   The switch is not a number: a click hands the door the two numbers it takes for one (1 is on, 0 is off), and
    //   the reading is what puts the box back, so a refusal leaves it showing the framing the frame still has.
    Connections {
        target: panel.view

        function onChanged() {
            if (perspective.checked !== panel.view.perspective)
                perspective.checked = panel.view.perspective;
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