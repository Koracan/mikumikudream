#include "session/undo.h"

#include "io/json_writer.h"
#include "report/digest.h"

#include <cstdio>
#include <utility>

namespace mmdm {
namespace session {
namespace {

std::string number_text(float value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + "," + number_text(value.y) + "," + number_text(value.z);
}

std::string vec4_text(const Vec4 &value) {
    return number_text(value.x) + "," + number_text(value.y) + "," + number_text(value.z) + "," + number_text(value.w);
}

std::string curve_text(const InterpolationCurve &curve) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%u,%u,%u,%u", static_cast<unsigned>(curve.x1),
                  static_cast<unsigned>(curve.y1), static_cast<unsigned>(curve.x2), static_cast<unsigned>(curve.y2));
    return buffer;
}

std::string bytes_text(const std::vector<std::uint8_t> &bytes) {
    if (bytes.empty())
        return "absent";
    return "len=" + std::to_string(bytes.size()) + ",sha256=" + sha256_of_bytes(bytes);
}

std::string key_text(const BoneKeyframe &key) {
    return "frame=" + std::to_string(static_cast<long long>(key.frame)) + ",tr=(" + vec3_text(key.translation) +
           "),rot=(" + vec4_text(key.rotation) + "),ix=(" + curve_text(key.ix) + "),iy=(" + curve_text(key.iy) +
           "),iz=(" + curve_text(key.iz) + "),irot=(" + curve_text(key.irotation) +
           "),phys=" + (key.physics_simulation_enabled ? "1" : "0") +
           ",file_record=" + std::to_string(key.file_record) + ",raw_name={" + bytes_text(key.raw_name_field) +
           "},raw_interp={" + bytes_text(key.raw_interpolation) + "}";
}

std::string bool_text(bool value) { return value ? "1" : "0"; }

}

std::string graph_image_delta_text(const IkGraphDelta &image) {
    const auto image_text = [](const std::string &text) {
        return "{" + bytes_text(std::vector<std::uint8_t>(text.begin(), text.end())) + "}";
    };
    return "delta[kind=ik_graph,model=" + std::to_string(image.model) + ",source_before={'" + image.source_before +
           "'},source_after={'" + image.source_after + "'},origin_before={'" + image.origin_before +
           "'},origin_after={'" + image.origin_after + "'},graph_before=" + image_text(image.graph_before) +
           ",graph_after=" + image_text(image.graph_after) + "]";
}

std::string controller_key_text(const ControllerKeyframe &key) {
    return "frame=" + std::to_string(static_cast<long long>(key.frame)) + ",pos=(" + vec3_text(key.position) +
           "),rot=(" + vec4_text(key.rotation) + ")";
}

std::string controller_delta_text(const ControllerKeyDelta &controller) {
    return "delta[kind=controller_keys,model=" + std::to_string(controller.model) + ",name='" + controller.name +
           "',had_track=" + bool_text(controller.had_track) + ",has_track=" + bool_text(controller.has_track) +
           ",parent_before={'" + controller.parent_bone_before + "'},parent_after={'" + controller.parent_bone_after +
           "'},rest_before=(" + vec3_text(controller.rest_before) + "),rest_after=(" +
           vec3_text(controller.rest_after) + "),frame=" + std::to_string(static_cast<long long>(controller.frame)) +
           ",had_key=" + bool_text(controller.had_key) + ",has_key=" + bool_text(controller.has_key) + ",before={" +
           controller_key_text(controller.before) + "},after={" + controller_key_text(controller.after) +
           "},keys_before=" + std::to_string(controller.keys_before.size()) + "]";
}

std::string ik_switch_delta_text(const IkSwitchDelta &ik) {
    const auto record_text = [](const IkKeyframe &key) {
        return "frame=" + std::to_string(static_cast<long long>(key.frame)) + ",enabled=" + bool_text(key.enabled);
    };
    return "delta[kind=ik_switch,model=" + std::to_string(ik.model) + ",bone='" + ik.bone +
           "',frame=" + std::to_string(static_cast<long long>(ik.frame)) +
           ",track_created=" + bool_text(ik.track_created) + ",had_key=" + bool_text(ik.had_key) +
           ",has_key=" + bool_text(ik.has_key) + ",before={" + record_text(ik.before) + "},after={" +
           record_text(ik.after) + "}]";
}

std::string morph_delta_text(const MorphKeyDelta &morph) {
    const auto record_text = [](const MorphKeyframe &key) {
        return "frame=" + std::to_string(static_cast<long long>(key.frame)) + ",weight=" + number_text(key.weight) +
               ",raw_name={" + bytes_text(key.raw_name_field) + "}";
    };
    return "delta[kind=morph_key,model=" + std::to_string(morph.model) + ",morph='" + morph.morph +
           "',frame=" + std::to_string(static_cast<long long>(morph.frame)) +
           ",track_created=" + bool_text(morph.track_created) + ",had_key=" + bool_text(morph.had_key) +
           ",has_key=" + bool_text(morph.has_key) + ",before={" + record_text(morph.before) + "},after={" +
           record_text(morph.after) + "}]";
}

//   \u8fd9\u4e24\u53e5\u8bfb\u7684\u662f\u90a3\u4efd\u503c\u81ea\u5df1\uff1a\u8bb0\u5f55\u91cc\u4e0d\u518d\u5e26\u8d44\u4ea7\uff0c\u4e8e\u662f\u9aa8\u6570\u4e0e\u9876\u70b9\u6570\u4e0d\u5728\u8fd9\u91cc\uff08\u8bfb\u5b83\u4eec\u8981\u53bb\u95ee\u90a3\u4e00\u4efd\u8d44\u4ea7\uff09\u3002
std::string model_text(const std::optional<ModelValue> &model) {
    if (!model.has_value())
        return "no-model";
    return "identity=" + model_identity_text(model->model_identity()) + ",reference='" + model->record().source_path() +
           "',graph_bytes=" + std::to_string(model->graph().text().size());
}

std::string model_append_delta_text(const ModelAppendDelta &appended) {
    return "delta[kind=model_append,index=" + std::to_string(appended.index) + "," + model_text(appended.model) + "]";
}

std::string model_remove_delta_text(const ModelRemoveDelta &taken) {
    std::string text = "delta[kind=model_remove,index=" + std::to_string(taken.index) + "," + model_text(taken.model);
    if (taken.model.has_value())
        text += ",morph_keys=" + std::to_string(taken.model->motion().morph_keyframe_count()) +
                ",bone_keys=" + std::to_string(taken.model->motion().bone_keyframe_count());
    return text + "]";
}

std::string model_move_delta_text(const ModelMoveDelta &move) {
    return "delta[kind=model_move,identity=#" + std::to_string(move.identity) + ",from=" + std::to_string(move.from) +
           ",to=" + std::to_string(move.to) + "]";
}

std::string camera_key_text_of(const CameraKeyframe &key) {
    return "frame=" + std::to_string(static_cast<long long>(key.frame)) + ",look_at=(" + vec3_text(key.look_at) +
           "),angle=(" + vec3_text(key.angle) + "),distance=" + number_text(key.distance) +
           ",fov=" + std::to_string(key.fov) + ",perspective=" + bool_text(key.perspective) + ",ix=(" +
           curve_text(key.ix) + "),iy=(" + curve_text(key.iy) + "),iz=(" + curve_text(key.iz) + "),irotation=(" +
           curve_text(key.irotation) + "),idistance=(" + curve_text(key.idistance) + "),ifov=(" + curve_text(key.ifov) +
           ")";
}

std::string camera_delta_text(const CameraKeyDelta &camera) {
    return "delta[kind=camera_key,index=" + std::to_string(camera.index) +
           ",frame=" + std::to_string(static_cast<long long>(camera.frame)) + ",had_key=" + bool_text(camera.had_key) +
           ",has_key=" + bool_text(camera.has_key) + ",before={" + camera_key_text_of(camera.before) + "},after={" +
           camera_key_text_of(camera.after) + "}]";
}

std::string motion_load_delta_text(const MotionLoadDelta &loaded) {
    return "delta[kind=motion_load,model=" + std::to_string(loaded.model) + ",source='" + loaded.source +
           "',bone_keys=" + std::to_string(loaded.bone_keys) + ",morph_keys=" + std::to_string(loaded.morph_keys) + "]";
}

std::string camera_track_load_delta_text(const CameraTrackLoadDelta &loaded) {
    return "delta[kind=camera_track_load,source='" + loaded.source + "',keys=" + std::to_string(loaded.keys) + "]";
}

std::string project_delta_text(const ProjectDelta &project) {
    return "delta[kind=project,before=" + project.before.hex() + ",after=" + project.after.hex() + "]";
}

std::string edit_delta_text(const EditDelta &delta) {
    if (delta.kind == EditDeltaKind::CameraKey)
        return camera_delta_text(delta.camera);
    if (delta.kind == EditDeltaKind::Project)
        return project_delta_text(delta.project);
    if (delta.kind == EditDeltaKind::MotionLoad)
        return motion_load_delta_text(delta.motion_load);
    if (delta.kind == EditDeltaKind::CameraTrackLoad)
        return camera_track_load_delta_text(delta.camera_track_load);
    if (delta.kind == EditDeltaKind::ModelAppend)
        return model_append_delta_text(delta.model_append);
    if (delta.kind == EditDeltaKind::ModelRemove)
        return model_remove_delta_text(delta.model_remove);
    if (delta.kind == EditDeltaKind::ModelMove)
        return model_move_delta_text(delta.model_move);
    if (delta.kind == EditDeltaKind::IkGraph)
        return graph_image_delta_text(delta.graph_image);
    if (delta.kind == EditDeltaKind::MorphKey)
        return morph_delta_text(delta.morph);
    if (delta.kind == EditDeltaKind::ControllerKeys)
        return controller_delta_text(delta.controller);
    if (delta.kind == EditDeltaKind::IkSwitch)
        return ik_switch_delta_text(delta.ik_switch);
    if (delta.kind != EditDeltaKind::BoneKey)
        return "delta[kind=?]";
    const BoneKeyDelta &bone = delta.bone;
    return "delta[kind=bone_key,model=" + std::to_string(bone.model) + ",bone='" + bone.bone +
           "',frame=" + std::to_string(static_cast<long long>(bone.frame)) +
           ",track_created=" + bool_text(bone.track_created) + ",had_key=" + bool_text(bone.had_key) +
           ",has_key=" + bool_text(bone.has_key) + ",before={" + key_text(bone.before) + "},after={" +
           key_text(bone.after) + "}]";
}

std::string UndoEntry::serialized() const {
    std::string out = "entry[label='" + label + "',deltas=" + std::to_string(deltas.size());
    for (const EditDelta &delta : deltas)
        out += "," + edit_delta_text(delta);
    out += "]";
    return out;
}

void EditStack::begin_gesture(std::string label, const EditData &value) {
    if (gesture_open_) {
        nested_gestures_++;
        if (nested_problem_.empty()) {
            nested_problem_ =
                "undo stack: a gesture was opened inside a gesture (outer '" + gesture_label_ + "', inner '" + label +
                "'). They are merged into ONE transaction (one gesture = one undo step), and the count is named here - "
                "nesting is not a normal path";
        }
        return;
    }
    gesture_open_ = true;
    gesture_label_ = label;
    pending_label_ = label;
    pending_.clear();
    pending_before_ = value;
}

void EditStack::begin_a_call(const std::string &label, const EditData &value) {
    ++calls_open_;
    if (calls_open_ > 1 || gesture_open_)
        return;
    begin_gesture(label, value);
    the_call_opened_the_gesture_ = true;
}

void EditStack::end_a_call(const EditData &value) {
    if (calls_open_ == 0)
        return;
    const bool the_outermost = calls_open_ == 1;
    --calls_open_;
    if (!the_outermost || !the_call_opened_the_gesture_)
        return;
    the_call_opened_the_gesture_ = false;
    end_gesture(value);
}

void EditStack::end_gesture(const EditData &value) {
    if (!gesture_open_)
        return;
    gesture_open_ = false;
    if (pending_.empty()) {
        // 0 条 delta 的事务不压栈：一次「拖了没动」不许在历史里留空记录。

        pending_label_.clear();
        return;
    }
    //   The value before the first step is a cell of the history too: it is where the first undo lands.
    if (entries_.empty()) {
        entries_.push_back(UndoEntry{std::string(), std::vector<EditDelta>(), pending_before_});
        cursor_ = 0;
    }
    //   A step taken after an undo ends the redo tail: the values above the cursor go away. The save point is an
    //   identity, not a cell of this list, so nothing here can delete it.
    if (cursor_ + 1 < entries_.size())
        entries_.resize(cursor_ + 1);
    UndoEntry entry{pending_label_.empty() ? gesture_label_ : pending_label_, std::move(pending_), value};
    pending_.clear();
    pending_label_.clear();
    entries_.push_back(std::move(entry));
    cursor_ = entries_.size() - 1;
    if (entries_.size() > kUndoHistoryCells + 1) {
        const std::size_t dropped = entries_.size() - (kUndoHistoryCells + 1);
        entries_.erase(entries_.begin(), entries_.begin() + static_cast<std::ptrdiff_t>(dropped));
        cursor_ = cursor_ >= dropped ? cursor_ - dropped : 0;
    }
}

void EditStack::record(const EditDelta &delta) {
    record_calls_++;
    if (!gesture_open_) {
        dangling_deltas_++;
        if (dangling_problem_.empty()) {
            dangling_problem_ =
                "undo stack: a delta arrived OUTSIDE any transaction (nothing wrapped it in begin_gesture/end_gesture)"
                ":" +
                edit_delta_text(delta) +
                ". That record did NOT go on the stack (merging it silently into the previous transaction would make one undo step remove two records)";
        }
        return;
    }
    pending_.push_back(delta);
}

std::string EditStack::top_serialized() const {
    if (cursor_ == 0 || entries_.empty())
        return std::string();
    return entries_[cursor_].serialized();
}

const UndoEntry *EditStack::entry_above() const {
    if (cursor_ == 0 || cursor_ >= entries_.size())
        return nullptr;
    return &entries_[cursor_];
}

const UndoEntry *EditStack::entry_below() const {
    if (cursor_ + 1 >= entries_.size())
        return nullptr;
    return &entries_[cursor_ + 1];
}

const EditData *EditStack::value_above() const {
    if (cursor_ == 0 || cursor_ > entries_.size())
        return nullptr;
    return &entries_[cursor_ - 1].value;
}

const EditData *EditStack::value_below() const {
    if (cursor_ + 1 >= entries_.size())
        return nullptr;
    return &entries_[cursor_ + 1].value;
}

//   The identity of the value the cursor stands on. A history that holds no cell yet answers the identity of the
//   empty value it starts from: the first cell is made of that value, so the two are the same version.
Identity EditStack::history_cell_identity() const {
    static const Identity the_value_it_starts_from = EditData{}.identity();
    if (entries_.empty())
        return the_value_it_starts_from;
    return entries_[cursor_].value.identity();
}

void EditStack::set_cursor(std::size_t cursor) {
    cursor_ = entries_.empty() ? 0 : (cursor >= entries_.size() ? entries_.size() - 1 : cursor);
}

void EditStack::start_the_history_over(const EditData &value) {
    clear();
    UndoEntry first;
    first.value = value;
    entries_.push_back(std::move(first));
    cursor_ = 0;
}

void EditStack::clear() {
    entries_.clear();
    cursor_ = 0;
    gesture_open_ = false;
    gesture_label_.clear();
    pending_.clear();
    pending_label_.clear();
    pending_before_ = EditData{};
    record_calls_ = 0;
    dangling_deltas_ = 0;
    nested_gestures_ = 0;
    dangling_problem_.clear();
    nested_problem_.clear();
}

}
}
