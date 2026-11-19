#include "session/view_write.h"

#include <utility>

namespace mmdm {
namespace session {

View the_birth_view(FrameIndex start_frame, bool a_real_window) {
    return View(start_frame, Selection(), GestureOverride(),
                std::string(a_real_window ? kPreviewRealTime : kPreviewExport), false, EditorCamera());
}

View write_the_cursor(const View &old, FrameIndex frame) {
    if (old.cursor() == frame)
        return old;
    return View(frame, old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_selection(const View &old, const Selection &selection) {
    return View(old.cursor(), selection, old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_candidate(const View &old, const GestureOverride &candidate) {
    return View(old.cursor(), old.selection(), candidate, old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_gesture(const View &old, const GizmoGesture &gesture) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), gesture);
}

View write_the_preview(const View &old, const std::string &preview) {
    return View(old.cursor(), old.selection(), old.candidate(), preview, old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_view_attachment(const View &old, bool attached) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), attached, old.editor_camera(),
                old.panels(), old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_editor_camera(const View &old, const EditorCamera &camera) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), camera, old.panels(),
                old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_panels(const View &old, const AppViewFlags &panels) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                panels, old.display(), old.overlay(), old.playing(), old.gesture());
}

View write_the_display(const View &old, const cpu_render::DisplayOptions &display, bool overlay) {
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), display, overlay, old.playing(), old.gesture());
}

View write_the_ways_of_looking(const View &fresh, const View &standing) {
    return View(fresh.cursor(), fresh.selection(), fresh.candidate(), fresh.preview(), fresh.attached(),
                fresh.editor_camera(), standing.panels(), standing.display(), standing.overlay(), false,
                fresh.gesture());
}

View write_the_playback(const View &old, bool playing) {
    if (old.playing() == playing)
        return old;
    return View(old.cursor(), old.selection(), old.candidate(), old.preview(), old.attached(), old.editor_camera(),
                old.panels(), old.display(), old.overlay(), playing, old.gesture());
}

View write_the_framing_handed_back(const View &old, const EditorCamera &camera) {
    GestureOverride candidate = old.candidate();
    candidate.camera = GestureOverrideCamera{};
    return View(old.cursor(), old.selection(), candidate, old.preview(), old.attached(), camera, old.panels(),
                old.display(), old.overlay(), old.playing(), old.gesture());
}

namespace {

//   One element last and once: one the set already holds moves to the end, a new one joins it there.
template <class T, class Bytes>
PersistentVector<T, Bytes> the_one_last(const PersistentVector<T, Bytes> &values, const T &value, std::size_t at) {
    if (at == values.size())
        return values.push_back(value);
    if (at + 1 == values.size())
        return values;
    return values.erase(at).push_back(value);
}

template <class T, class Bytes>
PersistentVector<T, Bytes> the_one_gone(const PersistentVector<T, Bytes> &values, std::size_t at) {
    return at == values.size() ? values : values.erase(at);
}

}

Selection the_selection_after_a_key_click(const Selection &old, const SelectedKey &clicked,
                                          const std::vector<SelectedKey> &range, values::SelectMode mode, bool extend) {
    Selection next = old;
    SelectedKeys keys = old.keys.keys;
    if (extend) {
        if (mode == values::SelectMode::Replace)
            keys = SelectedKeys();
        for (const SelectedKey &key : range)
            keys = mode == values::SelectMode::Remove ? the_one_gone(keys, keys.index_of(key))
                                                      : the_one_last(keys, key, keys.index_of(key));
        //   The clicked key is the main one whatever the block did: it is the cell this click stands on, and the anchor
        //   the next range starts from. A click that is not a block has already left it last or taken it out.
        if (const std::size_t at = keys.index_of(clicked); at != keys.size())
            keys = the_one_last(keys, clicked, at);
    } else if (mode == values::SelectMode::Replace) {
        keys = SelectedKeys().push_back(clicked);
    } else if (mode == values::SelectMode::Add) {
        keys = the_one_last(keys, clicked, keys.index_of(clicked));
    } else {
        keys = the_one_gone(keys, keys.index_of(clicked));
    }
    next.keys.keys = std::move(keys);
    next.keys.anchor = clicked;
    return next;
}

Selection the_selection_after_a_bone_click(const Selection &old, BoneIndex bone, values::SelectMode mode) {
    if (bone < 0)
        return old;
    Selection next = old;
    next.controller.clear();
    next.morphs = PersistentVector<std::string>();
    next.on_the_scene_camera = false;
    switch (mode) {
    case values::SelectMode::Replace:
        next.bones = PersistentVector<BoneIndex>().push_back(bone);
        return next;
    case values::SelectMode::Add:
        //   A bone already in the set clicked again only becomes the main one: the set never grows a second copy.
        next.bones = the_one_last(next.bones, bone, next.bones.index_of(bone));
        return next;
    case values::SelectMode::Remove:
        next.bones = the_one_gone(next.bones, next.bones.index_of(bone));
        return next;
    }
    return next;
}

Selection the_selection_after_a_controller_click(const Selection &old, const std::string &name,
                                                 values::SelectMode mode) {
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
        next.on_the_scene_camera = false;
        next.controller = name;
        return next;
    }
    return next;
}

Selection the_selection_after_a_morph_click(const Selection &old, const std::string &name, values::SelectMode mode) {
    if (name.empty())
        return old;
    Selection next = old;
    switch (mode) {
    case values::SelectMode::Remove:
        next.morphs = the_one_gone(next.morphs, next.morphs.index_of(name));
        return next;
    case values::SelectMode::Replace:
        next.bones = PersistentVector<BoneIndex>();
        next.controller.clear();
        next.on_the_scene_camera = false;
        next.morphs = PersistentVector<std::string>().push_back(name);
        return next;
    case values::SelectMode::Add:
        next.bones = PersistentVector<BoneIndex>();
        next.controller.clear();
        next.on_the_scene_camera = false;
        next.morphs = the_one_last(next.morphs, name, next.morphs.index_of(name));
        return next;
    }
    return next;
}

Selection the_selection_after_a_camera_click(const Selection &old, values::SelectMode mode) {
    Selection next = old;
    if (mode == values::SelectMode::Remove) {
        next.on_the_scene_camera = false;
        return next;
    }
    next.bones = PersistentVector<BoneIndex>();
    next.controller.clear();
    next.morphs = PersistentVector<std::string>();
    next.on_the_scene_camera = true;
    return next;
}

Selection the_keys_cleared(const Selection &old) {
    Selection next = old;
    next.keys = KeySelection{};
    return next;
}

Selection the_selection_without_its_marks(const Selection &old) {
    Selection next = old;
    next.bones = PersistentVector<BoneIndex>();
    next.controller.clear();
    next.on_the_scene_camera = false;
    return next;
}

Selection the_selection_cleared(const Selection &old) {
    Selection next;
    next.model_identity = old.model_identity;
    return next;
}

Selection the_selection_on_the_model(const Selection &old, int model_identity) {
    Selection next;
    next.model_identity = model_identity;
    return next;
}

Selection the_selection_with_one_bone(const Selection &old, BoneIndex bone) {
    Selection next = old;
    next.bones = PersistentVector<BoneIndex>().push_back(bone);
    return next;
}

}
}
