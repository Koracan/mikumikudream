#include "session/gizmo_session.h"

#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "session/edit_seam.h"
#include "session/undo.h"

#include <cstddef>
#include <string>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace gui {

using namespace mmdm::gui::gizmo_session_detail;

//  属性面板的数值格：一个组件一次落笔。它是编辑面的一格，所以先问骨自己这一门手势成不成立
//  （平移读"能平移"、旋转读"能旋转"）——与按 g / r 那条手势入口同一处判定。
GizmoOpResult GizmoSession::edit_pose_component(const GizmoPoseEditRequest &request, int index) {
    GizmoOpResult result = prepare_result("panel_edit", index);
    result.frame = request.frame;
    const auto fail = [&](const std::string &why) {
        result.ok = false;
        result.error = why;
        return result;
    };
    if (timeline_ == nullptr)
        return fail("[FAIL] gizmo: there is no session yet - changing a number writes into a motion");
    const int slot = pose_component_slot(request.component);
    if (slot < 0) {
        return fail("[FAIL] gizmo: the component name '" + request.component + "' is not recognised (only " +
                    pose_component_names_text(" / ") + ")");
    }
    EditGesture gesture(timeline().undo_stack(), "panel-edit");
    std::string error;
    if (!evaluate_at(request.frame, &error))
        return fail(error);
    const ModelInstance *model = the_model();
    if (model == nullptr)
        return fail(model_out_of_range_text());
    const DeformSkeleton &skeleton = model->skeleton();
    const BoneIndex bone = skeleton.find(request.bone_name);
    if (bone < 0) {
        return fail("[FAIL] gizmo: the bone named by the number change '" + request.bone_name +
                    "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)");
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    const ModelEvaluation *evaluated = the_model_pose(results);
    if (evaluated == nullptr || static_cast<std::size_t>(bone) >= evaluated->bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(request.frame) + "");
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = request.bone_name;
    //   面板的数值格与手势读同一处判定：这一格属于平移还是旋转由组件自己说，成不成立由骨自己说。
    const bool rotation_component = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    if (!the_gesture_applies_to(skeleton.bones[static_cast<std::size_t>(bone)], rotation_component)) {
        return fail(
            std::string("[FAIL] gizmo: refusing to write the ") + (rotation_component ? "rotation" : "translation") +
            " component " + request.component + " of bone #" + std::to_string(bone) + " '" + request.bone_name +
            "': this bone's own bits say it cannot be " + (rotation_component ? "rotated" : "moved") +
            ", so the panel's number does not apply to it; NOTHING was written and the undo stack did not move");
    }
    selection_.bones.assign(1, bone);

    const BonePose &pose = evaluated->bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space{key_space_translation(pose), key_space_rotation(pose)};
    const int translation_slots = pose_translation_component_count();
    if (slot < translation_slots) {
        float *value = &key_space.translate.x;
        value[slot] = static_cast<float>(request.value);
    } else {
        float *value = &key_space.rotate.x;
        value[slot - translation_slots] = static_cast<float>(request.value);
    }
    if (rotation_component) {
        //  骨自己写下的那一根轴：写下去的那一份旋转从这里折过去（预览那一条走同一处），于是键里只绕那一根。
        result.projection =
            project_onto_the_fixed_axis(skeleton.bones[static_cast<std::size_t>(bone)], key_space.rotate);
        key_space.rotate = result.projection.rotation;
    }
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);
    result.pose_before_sha256 = pose_digest_at(request.frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    EditRequest edit;
    edit.model = model_index();
    edit.kind = EditKind::Set;
    edit.frame = request.frame;
    edit.bone = result.bone;
    edit.bone_name = request.bone_name;
    edit.transform = key_space;
    edit.has_translation = !rotation_component;
    edit.has_rotation = rotation_component;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    fill_range_after_edit(result);
    result.ok = result.edit.ok && !result.edit.bypassed;
    result.error = result.ok ? std::string() : result.edit.problem;
    note("[INFO] gizmo: panel number change bone #" + std::to_string(result.bone) + " '" + result.bone_name +
         "' frame=" + std::to_string(request.frame) + " component " + request.component + " = " +
         float_text(static_cast<float>(request.value)) + " (the pose seen on this frame translate=(" +
         vec3_values_to_text(key_space.translate) + ") rotate=(" + float_text(key_space.rotate.x) + ", " +
         float_text(key_space.rotate.y) + ", " + float_text(key_space.rotate.z) + ", " +
         float_text(key_space.rotate.w) + ")" + "); write-back seam: operator '" + result.edit.operator_name +
         "' found=" + (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status +
         " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    return result;
}

}
}
