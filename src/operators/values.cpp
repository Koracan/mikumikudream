#include "operators/values.h"

#include "io/text_builder.h"

#include "session/edit_data_write.h"
#include "core/editor_camera.h"

#include "session/undo.h"

#include <algorithm>
#include <utility>

namespace mmdm {
namespace operators {

std::size_t camera_keys(const EditData &edit) { return edit.camera_keys().size(); }

FrameIndex camera_track_end(const EditData &edit) {
    const std::optional<FrameIndex> last = edit.camera_keys().last_frame();
    return last.has_value() ? *last : 0;
}

namespace {

FrameIndex live_end(const EditData &edit) {
    FrameIndex live = camera_track_end(edit);
    for (std::size_t model = 0; model < edit.models(); model++) {
        const MotionValue *motion = edit.motion_of(model);
        if (motion != nullptr)
            live = std::max(live, motion->max_frame());
    }
    return live;
}

}

FrameIndex live_end_of(const EditData &edit) {
    const FrameIndex start = edit.start_frame();
    const FrameIndex live = live_end(edit);
    return live > start ? live : start;
}

FrameIndex timeline_end(const EditData &edit) {
    const TimelineValue &timeline = edit.project().timeline();
    return timeline.end_pinned() ? timeline.pinned_end() : live_end_of(edit);
}

ProjectValue project_with_its_ends(const ProjectValue &project, FrameIndex end_record, FrameIndex end_live) {
    const TimelineValue &timeline = project.timeline();
    const TimelineValue settled(timeline.start_frame(), timeline.fps(), timeline.end_pinned(), end_record);
    return ProjectValue(settled, project.identity_cursor(), project.gravity(), project.objects(), project.viewport(),
                        project.session(), project.unknown(), project.transform_unknown(), project.timeline_unknown(),
                        project.scene_unknown(), end_record, end_live);
}

EditData value_with_its_ends_settled(EditData edit) {
    //   The two end cells are the arithmetic of the write this settles, not a second write of the call: this one only
    //   says where the keys of that write begin and end.
    const ProjectValue &project = edit.project();
    const FrameIndex end_live = live_end_of(edit);
    const FrameIndex end_record = project.timeline().end_pinned() ? project.timeline().pinned_end() : end_live;
    //   Those three cells are the whole difference this write would make, so a value that already says them is the
    //   settled value: it comes back as it came in instead of being rebuilt into the same identity.
    if (end_record == project.end_record() && end_live == project.end_live() &&
        project.timeline().pinned_end() == end_record)
        return std::move(edit);
    return write_the_project(edit, project_with_its_ends(project, end_record, end_live));
}

int display_frame(const EditData &edit, const session::View &view) {
    const FrameIndex cursor = view.cursor();
    if (cursor < 0)
        return static_cast<int>(cursor);
    const FrameIndex start = edit.start_frame();
    if (cursor < start)
        return static_cast<int>(start);
    const FrameIndex end = timeline_end(edit);
    return static_cast<int>(cursor > end ? end : cursor);
}

FrameIndex frame_this_session_stands_on(const EditData &edit, const session::View &view) {
    const int displayed = display_frame(edit, view);
    return static_cast<FrameIndex>(displayed >= 0 ? displayed : static_cast<int>(edit.start_frame()));
}

values::SceneCamera scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (const GestureOverrideCamera *candidate = view.candidate().camera_at();
        candidate != nullptr && candidate->camera.frame == frame)
        return values::SceneCamera{candidate->camera, false, "candidate"};
    return values::scene_camera_at(edit.camera_keys(), edit.camera_source(), frame);
}

values::SceneCamera camera_the_viewport_looks_through(const EditData &edit, const session::View &view,
                                                      FrameIndex frame) {
    if (view.attached() || !view.editor_camera().active)
        return scene_camera_at(edit, view, frame);
    values::SceneCamera out;
    out.camera = editor_camera_parameters(view.editor_camera(), frame);
    out.from_track = false;
    out.source = "editor-camera";
    return out;
}

std::size_t index_of_the_model(const EditData &edit, int identity) {
    for (std::size_t index = 0; index < edit.models(); index++) {
        const ModelValue *model = edit.model_at(index);
        if (model != nullptr && model->model_identity() == identity)
            return index;
    }
    return edit.models();
}

std::string model_identity_cell(const EditData &edit, std::size_t index) {
    const ModelValue *model = edit.model_at(index);
    return model == nullptr ? std::string() : model_identity_text(model->model_identity());
}

std::string model_reference(const EditData &edit, std::size_t index) {
    const ModelValue *held = edit.model_at(index);
    if (held == nullptr)
        return std::string();
    return held->record().reference().empty() ? held->record().source_path() : held->record().reference();
}

std::vector<std::string> model_order(const EditData &edit) {
    std::vector<std::string> order;
    order.reserve(edit.models());
    for (std::size_t index = 0; index < edit.models(); index++)
        order.push_back(model_identity_cell(edit, index));
    return order;
}

session::CurrentModel current_model(const EditData &edit, const session::View &view) {
    const std::size_t index = index_of_the_model(edit, view.selection().model_identity);
    session::CurrentModel cell;
    cell.present = index < edit.models();
    cell.index = index;
    return cell;
}

namespace {

//   An identity is written one way: a '#' and a positive whole number. A bare number is a position, and a position is
//   not an identity.
bool identity_shaped(std::string_view text) {
    if (text.size() < 2 || text[0] != '#')
        return false;
    long long value = 0;
    for (std::size_t at = 1; at < text.size(); at++) {
        const char digit = text[at];
        if (digit < '0' || digit > '9')
            return false;
        value = value * 10 + (digit - '0');
        if (value > 1000000000LL)
            return false;
    }
    return value > 0;
}

std::string identities_of(const std::vector<std::string> &order) {
    std::string out;
    for (const std::string &identity : order)
        out += (out.empty() ? "" : ",") + identity;
    return out.empty() ? std::string("(none)") : out;
}

}

bool model_a_call_names(const EditData &edit, const session::View &view, bool written, std::string_view text,
                        std::size_t *index, std::string *refusal) {
    if (index == nullptr || refusal == nullptr)
        return false;
    refusal->clear();
    //   The identities of the whole scene are the words of a refusal and the list a name is matched against; a call that
    //   names no model and stands on a current one never reads them.
    const bool names_a_model = written && text != "None";
    if (!names_a_model) {
        const session::CurrentModel standing = current_model(edit, view);
        if (standing.present) {
            *index = standing.index;
            return true;
        }
        const std::vector<std::string> order = model_order(edit);
        *refusal = "nobody named a model and this scene has no current model (it holds " +
                   std::to_string(order.size()) + " model instance(s): " + identities_of(order) + ")";
        return false;
    }
    for (std::size_t at = 0; at < edit.models(); at++) {
        if (model_identity_cell(edit, at) == text) {
            *index = at;
            return true;
        }
    }
    const std::vector<std::string> order = model_order(edit);
    if (!identity_shaped(text)) {
        *refusal = "'" + std::string(text) +
                   "' is not a model identity: a model is named the way the readings write it down (#3), and a"
                   " position is not an identity (this scene holds " +
                   std::to_string(order.size()) + " model instance(s): " + identities_of(order) + ")";
        return false;
    }
    *refusal = "no model of this scene carries the identity " + std::string(text) + " (the scene holds " +
               std::to_string(order.size()) + " model instance(s): " + identities_of(order) + ")";
    return false;
}

std::string model_cell(const EditData &edit, const ModelAsset *asset, std::size_t index) {
    if (asset == nullptr)
        return std::string("no model");
    io::TextBuilder text;
    text.literal("model ");
    text.integer(static_cast<long long>(index));
    text.literal(" (identity ");
    text.literal(model_identity_cell(edit, index));
    text.literal(", name ");
    if (asset->name.empty()) {
        text.literal("(unnamed)");
    } else {
        text.literal("'");
        text.literal(asset->name);
        text.literal("'");
    }
    text.literal(")");
    return text.take();
}

std::string main_bone_name(const session::View &view, const ModelAsset *standing) {
    const session::Selection &selection = view.selection();
    if (standing == nullptr || selection.bones.empty())
        return std::string();
    const BoneIndex bone = selection.main_bone();
    if (bone < 0 || static_cast<std::size_t>(bone) >= standing->skeleton.bones.size())
        return std::string();
    return standing->skeleton.bones[static_cast<std::size_t>(bone)].name;
}

std::vector<std::string> selected_bone_names(const session::View &view, const ModelAsset *standing) {
    std::vector<std::string> names;
    if (standing == nullptr)
        return names;
    const DeformSkeleton &skeleton = standing->skeleton;
    view.selection().bones.for_each([&](const BoneIndex bone) {
        if (static_cast<std::size_t>(bone) < skeleton.bones.size())
            names.push_back(skeleton.bones[static_cast<std::size_t>(bone)].name);
    });
    return names;
}

std::vector<int> selected_morph_indices(const session::View &view, const ModelAsset *standing) {
    std::vector<int> indices;
    if (standing == nullptr)
        return indices;
    view.selection().morphs.for_each([&](const std::string &name) {
        for (std::size_t index = 0; index < standing->morphs.size(); ++index) {
            if (standing->morphs[index].name != name)
                continue;
            indices.push_back(static_cast<int>(index));
            break;
        }
    });
    return indices;
}

std::vector<std::string> morph_names_of(const std::vector<int> &indices, const ModelAsset *standing) {
    std::vector<std::string> names;
    if (standing == nullptr)
        return names;
    for (const int index : indices)
        names.push_back(standing->morphs[static_cast<std::size_t>(index)].name);
    return names;
}

std::vector<std::string> candidate_bone_names(const session::View &view, const ModelAsset *standing) {
    std::vector<std::string> names;
    if (standing == nullptr)
        return names;
    const GestureOverride &candidate = view.candidate();
    const DeformSkeleton &skeleton = standing->skeleton;
    const int standing_identity = view.selection().model_identity;
    for (const GestureOverrideBone &entry : candidate.bones) {
        if (!candidate.belongs_to(standing_identity) || !entry.holds() ||
            static_cast<std::size_t>(entry.bone) >= skeleton.bones.size())
            continue;
        names.push_back(skeleton.bones[static_cast<std::size_t>(entry.bone)].name);
    }
    return names;
}

std::vector<std::string> candidate_morph_names(const session::View &view) {
    std::vector<std::string> names;
    const GestureOverride &candidate = view.candidate();
    if (!candidate.belongs_to(view.selection().model_identity))
        return names;
    for (const GestureOverrideMorph &entry : candidate.morphs) {
        if (entry.holds())
            names.push_back(entry.name);
    }
    return names;
}

}
}
