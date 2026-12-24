module;

#include <algorithm>
#include <utility>
#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

namespace mmdm {
namespace session {

View birth_view(FrameIndex start_frame, bool a_real_window) {
    return View(start_frame, Selection(), GestureOverride(),
                std::string(a_real_window ? kPreviewRealTime : kPreviewExport), false, EditorCamera(), AppViewFlags(),
                cpu_render::DisplayOptions(), false, false,
                std::string(a_real_window ? cpu_render::kGpuRendererName : cpu_render::kCpuRendererName));
}

View write_cursor(const View &old, FrameIndex frame) {
    if (old.cursor() == frame)
        return old;
    return View(frame, old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_selection(const View &old, const Selection &selection) {
    return View(old.cursor(), selection, old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_candidate(const View &old, const GestureOverride &candidate) {
    return View(old.cursor(), old.selection(), candidate, old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_gesture(const View &old, const GizmoGesture &gesture) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.render_device(), gesture);
}

View write_preview(const View &old, const std::string &preview) {
    return View(old.cursor(), old.selection(), old.candidate(), preview, old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_view_attachment(const View &old, bool attached) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), attached, old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_editor_camera(const View &old, const EditorCamera &camera) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), camera, old.panels(),
                old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_panels(const View &old, const AppViewFlags &panels) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                panels, old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

View write_display(const View &old, const cpu_render::DisplayOptions &display, bool overlay) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), display, overlay, old.playing(), old.render_device(), old.gesture());
}

View write_render_device(const View &old, const std::string &device) {
    if (old.render_device() == device)
        return old;
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), device, old.gesture());
}

View write_playback(const View &old, bool playing) {
    if (old.playing() == playing)
        return old;
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), playing, old.render_device(), old.gesture());
}

View write_framing_handed_back(const View &old, const EditorCamera &camera) {
    GestureOverride candidate = old.candidate();
    candidate.camera = GestureOverrideCamera{};
    return View(old.cursor(), old.selection(), candidate, old.preview(), old.attached(), camera, old.panels(),
                old.display(), old.overlay(), old.playing(), old.render_device(), old.gesture());
}

namespace {

//   One element last and once: one the set already holds moves to the end, a new one joins it there.
template <class T, class Bytes>
PersistentVector<T, Bytes> one_last(const PersistentVector<T, Bytes> &values, const T &value, std::size_t at) {
    if (at == values.size())
        return values.push_back(value);
    if (at + 1 == values.size())
        return values;
    return values.erase(at).push_back(value);
}

template <class T, class Bytes>
PersistentVector<T, Bytes> one_gone(const PersistentVector<T, Bytes> &values, std::size_t at) {
    return at == values.size() ? values : values.erase(at);
}

//   A key stream of one row that arrives in frame order is one walk of the block's frames; one that steps backwards
//   falls back to a search of the range for the rest of the stream.
class BlockFrames {
  public:
    explicit BlockFrames(const std::vector<FrameIndex> &frames) : frames_(frames) {}

    bool holds(const SelectedKey &key, const values::RowIdentity &row) {
        if (key.row != row)
            return false;
        if (ordered_) {
            if (seen_ && key.frame < last_) {
                ordered_ = false;
            } else {
                seen_ = true;
                last_ = key.frame;
                while (at_ < frames_.size() && frames_[at_] < key.frame)
                    at_++;
                return at_ < frames_.size() && frames_[at_] == key.frame;
            }
        }
        return std::binary_search(frames_.begin(), frames_.end(), key.frame);
    }

  private:
    const std::vector<FrameIndex> &frames_;
    std::size_t at_ = 0;
    FrameIndex last_ = 0;
    bool seen_ = false;
    bool ordered_ = true;
};

}

Selection selection_after_a_key_click(const Selection &old, const SelectedKey &clicked,
                                      const std::vector<SelectedKey> &range, values::SelectMode mode, bool extend) {
    Selection next = old;
    SelectedKeys keys = old.keys.keys;
    if (extend) {
        if (mode == values::SelectMode::Replace)
            keys = SelectedKeys();
        for (const SelectedKey &key : range)
            keys = mode == values::SelectMode::Remove ? one_gone(keys, keys.index_of(key))
                                                      : one_last(keys, key, keys.index_of(key));
        //   The clicked key is the main one whatever the block did: it is the cell this click stands on, and the anchor
        //   the next range starts from. A click that is not a block has already left it last or taken it out.
        if (const std::size_t at = keys.index_of(clicked); at != keys.size())
            keys = one_last(keys, clicked, at);
    } else if (mode == values::SelectMode::Replace) {
        keys = SelectedKeys().push_back(clicked);
    } else if (mode == values::SelectMode::Add) {
        keys = one_last(keys, clicked, keys.index_of(clicked));
    } else {
        keys = one_gone(keys, keys.index_of(clicked));
    }
    next.keys.keys = std::move(keys);
    next.keys.anchor = clicked;
    return next;
}

Selection selection_after_a_key_block(const Selection &old, const values::RowIdentity &row,
                                      const std::vector<FrameIndex> &frames, values::SelectMode mode) {
    if (frames.empty())
        return old;
    std::vector<SelectedKey> block;
    block.reserve(frames.size());
    for (FrameIndex frame : frames)
        block.push_back(SelectedKey{row, frame});
    Selection next = old;
    next.keys.anchor = block.back();
    if (mode == values::SelectMode::Replace) {
        next.keys.keys = SelectedKeys::from_a_sequence(block);
        return next;
    }
    std::size_t held_in_block = 0;
    {
        BlockFrames in_block(frames);
        old.keys.keys.for_each([&](const SelectedKey &key) {
            if (in_block.holds(key, row))
                held_in_block++;
        });
    }
    //   A block the set holds nothing of is the tail of the set and the nodes under it are shared, so this is the one
    //   path that writes the keys already selected not at all - a fresh selection walks it for every row it adds.
    if (held_in_block == 0) {
        if (mode == values::SelectMode::Add)
            next.keys.keys = old.keys.keys.push_back_all(block);
        return next;
    }
    std::vector<SelectedKey> kept;
    kept.reserve(old.keys.keys.size() - held_in_block);
    BlockFrames in_block(frames);
    old.keys.keys.for_each([&](const SelectedKey &key) {
        if (!in_block.holds(key, row))
            kept.push_back(key);
    });
    if (mode == values::SelectMode::Add)
        kept.insert(kept.end(), block.begin(), block.end());
    next.keys.keys = SelectedKeys::from_a_sequence(kept);
    return next;
}

Selection selection_after_a_bone_click(const Selection &old, BoneIndex bone, values::SelectMode mode) {
    if (bone < 0)
        return old;
    Selection next = old;
    next.controller.clear();
    next.morphs = PersistentVector<std::string>();
    next.on_scene_camera = false;
    switch (mode) {
    case values::SelectMode::Replace:
        next.bones = PersistentVector<BoneIndex>().push_back(bone);
        return next;
    case values::SelectMode::Add:
        //   A bone already in the set clicked again only becomes the main one: the set never grows a second copy.
        next.bones = one_last(next.bones, bone, next.bones.index_of(bone));
        return next;
    case values::SelectMode::Remove:
        next.bones = one_gone(next.bones, next.bones.index_of(bone));
        return next;
    }
    return next;
}

Selection selection_after_a_controller_click(const Selection &old, const std::string &name, values::SelectMode mode) {
    if (name.empty())
        return old;
    Selection next = old;
    switch (mode) {
    case values::SelectMode::Remove:
        if (next.controller == name)
            next.controller.clear();
        return next;
    case values::SelectMode::Replace:
    case values::SelectMode::Add:
        next.bones = PersistentVector<BoneIndex>();
        next.morphs = PersistentVector<std::string>();
        next.on_scene_camera = false;
        next.controller = name;
        return next;
    }
    return next;
}

Selection selection_after_a_morph_click(const Selection &old, const std::string &name, values::SelectMode mode) {
    if (name.empty())
        return old;
    Selection next = old;
    switch (mode) {
    case values::SelectMode::Remove:
        next.morphs = one_gone(next.morphs, next.morphs.index_of(name));
        return next;
    case values::SelectMode::Replace:
        next.bones = PersistentVector<BoneIndex>();
        next.controller.clear();
        next.on_scene_camera = false;
        next.morphs = PersistentVector<std::string>().push_back(name);
        return next;
    case values::SelectMode::Add:
        next.bones = PersistentVector<BoneIndex>();
        next.controller.clear();
        next.on_scene_camera = false;
        next.morphs = one_last(next.morphs, name, next.morphs.index_of(name));
        return next;
    }
    return next;
}

Selection selection_after_a_camera_click(const Selection &old, values::SelectMode mode) {
    Selection next = old;
    if (mode == values::SelectMode::Remove) {
        next.on_scene_camera = false;
        return next;
    }
    next.bones = PersistentVector<BoneIndex>();
    next.controller.clear();
    next.morphs = PersistentVector<std::string>();
    next.on_scene_camera = true;
    return next;
}

Selection keys_cleared(const Selection &old) {
    Selection next = old;
    next.keys = KeySelection{};
    return next;
}

Selection selection_without_its_marks(const Selection &old) {
    Selection next = old;
    next.bones = PersistentVector<BoneIndex>();
    next.controller.clear();
    next.on_scene_camera = false;
    return next;
}

Selection selection_cleared(const Selection &old) {
    Selection next;
    next.model_identity = old.model_identity;
    return next;
}

Selection selection_on_model(const Selection &old, int model_identity) {
    Selection next;
    next.model_identity = model_identity;
    return next;
}

}
}
