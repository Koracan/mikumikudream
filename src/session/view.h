#pragma once

#include "core/model_asset.h"
#include "cpu_render/display_options.h"
#include "eval/gesture_override.h"
#include "session/editor_camera.h"
#include "core/merkle.h"
#include "session/session_state.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   The key the row model last picked: which row and which frame. It is not an edit and it does not enter a
//   project file, but it is what the next write acts on, so it belongs to the view.
struct SelectedKey {
    bool present = false;
    std::string row;
    FrameIndex frame = -1;
};

//   What is selected. The model is named by its number in the pool, not by the slot it happens to stand in, so a
//   reorder leaves the selection on the same model.
struct Selection {
    int model_identity = 0;
    std::vector<BoneIndex> bones;
    std::string controller;
    std::vector<std::string> morphs;
    bool on_the_scene_camera = false;
    SelectedKey key;

    bool empty() const { return bones.empty() && controller.empty() && morphs.empty() && !on_the_scene_camera; }
    BoneIndex main_bone() const { return bones.empty() ? -1 : bones.back(); }
    std::string main_morph() const { return morphs.empty() ? std::string() : morphs.back(); }
};

//   A candidate pose the view carries. It says which frame and which model it belongs to, so a cursor or a model
//   that moved on leaves it stale with nobody having to remember to drop it.
struct GestureValue {
    FrameIndex frame = 0;
    int model_identity = 0;
    std::vector<GestureOverrideBone> bones;
    std::vector<GestureOverrideController> controllers;
    std::vector<GestureOverrideMorph> morphs;
    GestureOverrideCamera camera;

    bool holds() const;
};

//   What the viewport draws. The panel switches and the scroll positions are the window's, not these.
struct DisplaySwitches {
    bool gizmo = true;
    bool grid = true;
    bool axes = true;
    bool overlay = true;
};

//   The view: where the cursor stands, what is selected, which candidate pose is in hand, where the preview
//   starts, what is drawn, whether the viewport looks through the scene camera, and the editor camera. Every
//   field is a value; the only way to another view is a write door that builds one.
class View {
  public:
    View();
    View(FrameIndex cursor, Selection selection, GestureValue gesture, std::string preview, DisplaySwitches display,
         bool attached, EditorCamera editor_camera);

    const Identity &identity() const { return identity_; }
    FrameIndex cursor() const { return cursor_; }
    const Selection &selection() const { return selection_; }
    const GestureValue &gesture() const { return gesture_; }
    //   The candidate, but only while it is this frame's and this model's.
    const GestureValue *the_gesture_at(FrameIndex frame, int model_identity) const;
    const std::string &preview() const { return preview_; }
    const DisplaySwitches &display() const { return display_; }
    bool attached() const { return attached_; }
    const EditorCamera &editor_camera() const { return editor_camera_; }

  private:
    Identity compute() const;

    FrameIndex cursor_ = 0;
    Selection selection_;
    GestureValue gesture_;
    std::string preview_ = kPreviewExport;
    DisplaySwitches display_;
    bool attached_ = false;
    EditorCamera editor_camera_;
    Identity identity_;
};

}
}
