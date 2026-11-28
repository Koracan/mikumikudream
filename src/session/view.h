#pragma once

#include "core/model_asset.h"
#include "core/display_options.h"
#include "cpu_render/renderer.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include "core/merkle.h"
#include "core/persistent_vector.h"
#include "session/gizmo_gesture.h"
#include "session/row_identity.h"
#include "session/session_state.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   One key the row model picked: which row and which frame. The row is the identity itself, so a key never has to be
//   parsed back into a row and two keys that name one row are equal as four numbers.
struct SelectedKey {
    values::RowIdentity row;
    FrameIndex frame = -1;
    bool operator==(const SelectedKey &) const = default;
};
//   How one selected key is written into bytes: the row it names and the frame it stands on.
struct SelectedKeyBytes {
    static void write(CanonicalBytes &out, const SelectedKey &value);
};
using SelectedKeys = PersistentVector<SelectedKey, SelectedKeyBytes>;

//   The keys the time view picked, in the order they were picked and once each, with the cell the last click landed
//   on. A shift click lays a block from that anchor to the cell it hits, so the anchor is a cell of this value and not
//   of the widget. It is not an edit and it does not enter a project file, but it is what the next write acts on.
struct KeySelection {
    SelectedKeys keys;
    SelectedKey anchor;

    bool present() const { return !keys.empty(); }
    //   The key the last click landed on: the last one picked, or the anchor when the set holds none.
    const SelectedKey &main() const { return keys.empty() ? anchor : keys.at(keys.size() - 1); }
    bool holds(const SelectedKey &key) const { return keys.index_of(key) != keys.size(); }
    bool operator==(const KeySelection &) const = default;
};

//   What is selected. The model is named by its number in the pool, not by the slot it happens to stand in, so a
//   reorder leaves the selection on the same model. Every set here carries the identity of what it holds, so a view
//   reads one value per set instead of writing the elements out again.
struct Selection {
    int model_identity = 0;
    PersistentVector<BoneIndex> bones;
    std::string controller;
    PersistentVector<std::string> morphs;
    bool on_scene_camera = false;
    KeySelection keys;

    bool empty() const { return bones.empty() && controller.empty() && morphs.empty() && !on_scene_camera; }
    BoneIndex main_bone() const { return bones.empty() ? -1 : bones.at(bones.size() - 1); }
    std::string main_morph() const { return morphs.empty() ? std::string() : morphs.at(morphs.size() - 1); }
};

//   Which of the window's panes are shown. A panel has no scroll position here: that belongs to the window.
struct AppViewFlags {
    bool viewport = true;
    bool timeline = true;
    bool structure = true;
    bool properties = true;
    bool console = false;
    bool help = false;
};

enum class AppPanel { Viewport, Timeline, Structure, Properties, Console, Help };
const char *app_panel_name(AppPanel panel);
bool app_panel_from_name(const std::string &name, AppPanel *out);
std::string app_panel_names_text(const std::string &separator);
//   Every panel this session knows, in the order a reading lists them.
const std::vector<AppPanel> &app_panels();
const bool *panel_cell(const AppViewFlags *views, AppPanel panel);
bool *panel_cell(AppViewFlags *views, AppPanel panel);

//   The view: where the cursor stands, what is selected, which candidate pose is in hand, the gesture the pointer
//   is in the middle of, where the preview starts, whether the viewport looks through the scene camera, the editor
//   camera, the panels that are shown, whether the timeline is playing, the renderer the frames are drawn with and
//   the display switches. Every field is a value; the only way to another view is a write door that builds one.
class View {
  public:
    View();
    View(FrameIndex cursor, Selection selection, GestureOverride candidate, std::string preview, bool attached,
         EditorCamera editor_camera, AppViewFlags panels = AppViewFlags(),
         cpu_render::DisplayOptions display = cpu_render::DisplayOptions(), bool overlay = false, bool playing = false,
         std::string render_device = cpu_render::kCpuRendererName, GizmoGesture gesture = GizmoGesture());

    const Identity &identity() const { return identity_; }
    FrameIndex cursor() const { return cursor_; }
    const Selection &selection() const { return selection_; }
    const GestureOverride &candidate() const { return candidate_; }
    //   The gesture the pointer is in the middle of: it has one home, this cell, so a new value is a new view and
    //   no one has to ask whether the gesture still belongs to the value it was started on.
    const GizmoGesture &gesture() const { return gesture_; }
    const std::string &preview() const { return preview_; }
    bool attached() const { return attached_; }
    const EditorCamera &editor_camera() const { return editor_camera_; }
    const AppViewFlags &panels() const { return panels_; }
    const cpu_render::DisplayOptions &display() const { return display_; }
    bool overlay() const { return overlay_; }
    //   Whether the timeline is playing. It is a cell of this value because the call that flips it writes the view
    //   and nothing else: a session whose cell lived on the host would be written around the operator door.
    bool playing() const { return playing_; }
    //   The renderer this run draws its frames with, for the same reason the play switch is here: the call that
    //   chooses another one writes the view and nothing else.
    const std::string &render_device() const { return render_device_; }
    //   The projection a reader of one frame's bytes declares: the cells that change what that frame evaluates to.
    //   The cursor is not one of them -- the frame is already the key, so scrubbing back to a frame it has been on
    //   reads the answer that frame already has. The gesture is not one of them either: it moves handles, it does
    //   not change what this frame evaluates to.
    const Identity &frame_key() const { return frame_key_; }
    //   The projection the picture declares: the frame it draws and every cell drawing it reads out of the view,
    //   the gesture among them -- a drag draws the handles it is moving -- and the preview, which says how the world
    //   walks to that frame.
    const Identity &picture_key() const { return picture_key_; }

  private:
    Identity compute() const;
    Identity compute_frame_key() const;
    Identity compute_picture_key() const;

    FrameIndex cursor_ = -1;
    Selection selection_;
    GestureOverride candidate_;
    std::string preview_ = kPreviewExport;
    bool attached_ = false;
    EditorCamera editor_camera_;
    AppViewFlags panels_;
    cpu_render::DisplayOptions display_;
    bool overlay_ = false;
    bool playing_ = false;
    std::string render_device_ = cpu_render::kCpuRendererName;
    GizmoGesture gesture_;
    Identity identity_;
    Identity frame_key_;
    Identity picture_key_;
};

}
}
