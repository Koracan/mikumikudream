#pragma once

#include "core/model_asset.h"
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

//   The view: where the cursor stands, what is selected, which candidate pose is in hand, where the preview
//   starts, whether the viewport looks through the scene camera, and the editor camera. Every field is a value;
//   the only way to another view is a write door that builds one.
class View {
  public:
    View();
    View(FrameIndex cursor, Selection selection, GestureOverride gesture, std::string preview, bool attached,
         EditorCamera editor_camera);

    const Identity &identity() const { return identity_; }
    FrameIndex cursor() const { return cursor_; }
    const Selection &selection() const { return selection_; }
    const GestureOverride &gesture() const { return gesture_; }
    //   The candidate, but only while it is this frame's and this model's.
    const GestureOverride *the_gesture_at(FrameIndex frame, int model_identity) const;
    const std::string &preview() const { return preview_; }
    bool attached() const { return attached_; }
    const EditorCamera &editor_camera() const { return editor_camera_; }
    //   The projection a reader of one frame's bytes declares: the cells that change what that frame evaluates to.
    //   The cursor is not one of them -- the frame is already the key, so scrubbing back to a frame it has been on
    //   reads the answer that frame already has.
    const Identity &frame_key() const { return frame_key_; }
    //   The projection the picture declares: the frame it draws and every cell drawing it reads out of the view.
    const Identity &picture_key() const { return picture_key_; }

  private:
    Identity compute() const;
    Identity compute_frame_key() const;
    Identity compute_picture_key() const;

    FrameIndex cursor_ = -1;
    Selection selection_;
    GestureOverride gesture_;
    std::string preview_ = kPreviewExport;
    bool attached_ = false;
    EditorCamera editor_camera_;
    Identity identity_;
    Identity frame_key_;
    Identity picture_key_;
};

}
}
