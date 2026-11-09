#include "session/gizmo_session.h"

#include "session/view_write.h"
#include "core/env.h"

#include "eval/ik_apply.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace session {

namespace gizmo_session_detail {

Vec3 rest_local_translation(const DeformSkeleton &skeleton, BoneIndex index) {
    const Bone &bone = skeleton.bones[static_cast<std::size_t>(index)];
    Vec3 parent_origin{};
    if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < skeleton.bones.size()) {
        parent_origin = skeleton.bones[static_cast<std::size_t>(bone.parent)].origin;
    }
    return bone.origin - parent_origin;
}

Quat key_space_rotation(const BonePose &pose) { return pose.anim_rotate; }

Vec3 key_space_translation(const BonePose &pose) { return pose.anim_translate; }

std::string ik_off_without_graph_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to key " + ik_bone_label(skeleton, bone) + " at frame " + std::to_string(frame) +
           ": this motion has that IK SWITCHED OFF at this frame (the judgement is motion_sampler.h's "
           "ik_switch_on -- the only implementation of 'is this IK enabled at this frame'), and a bone only "
           "drives its chain while its IK is enabled: the handle moves on screen and the picture does not "
           "(ticket 19's silent no-op). This session also carries NO constraint graph (no --ik-graph), so "
           "'grab the IK bone = take this frame over' is not available here either. NOTHING was written.";
}

std::string physics_driven_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to key " + ik_bone_label(skeleton, bone) + " at frame " + std::to_string(frame) +
           ": this session's physics world drove that bone's pose on this frame (the write-back in the pose channel"
           " says so), so the key would not reproduce - under physics that bone's pose comes from the world, not"
           " from the key, and the same key would show a different pose the moment the world runs again."
           " The drag itself followed the pointer (the candidate pose is a gesture override, not edit data), and"
           " NOTHING was written: no key, no undo entry.";
}

std::string rotate_handle_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to grab the ROTATE handle of " + ik_bone_label(skeleton, bone) + " at frame " +
           std::to_string(frame) +
           ": MMD's IK is driven by the GOAL POINT's position (the chain follows that "
           "bone's world position), so rotating it moves no link of the chain -- the key would be written and "
           "the picture would not change by one pixel (the silent no-op measured in ticket 19). Move the goal "
           "with the TRANSLATE handle (or key the translation); NOTHING was written.";
}

std::string float_text(float value) { return json::number(value); }

namespace {

std::string the_names_of(const std::vector<std::string> &names) {
    std::string text;
    for (const std::string &name : names) {
        if (!text.empty())
            text += ", ";
        text += "'" + name + "'";
    }
    return text;
}

const char *the_permission_bit_of(bool the_gesture_rotates) {
    return the_gesture_rotates ? "can be rotated" : "can be moved";
}

} // namespace

std::string gesture_skipped_text(bool the_gesture_rotates, const std::vector<GizmoSkippedBone> &skipped,
                                 const Vec3 &gesture_axis) {
    std::vector<std::string> by_bits, by_axis;
    std::string their_axes;
    for (const GizmoSkippedBone &one : skipped) {
        if (one.why == GestureScope::AnotherAxis) {
            by_axis.push_back(one.name);
            if (!their_axes.empty())
                their_axes += ", ";
            their_axes += vec3_values_to_text(one.own_axis);
        } else {
            by_bits.push_back(one.name);
        }
    }
    std::string why;
    if (!by_bits.empty())
        why =
            the_names_of(by_bits) + " (their own bits do not say '" + the_permission_bit_of(the_gesture_rotates) + "')";
    if (!by_axis.empty()) {
        if (!why.empty())
            why += ", and ";
        why += the_names_of(by_axis) + " (they only turn around their own fixed axis (" + their_axes +
               "), and this gesture turns around (" + vec3_values_to_text(gesture_axis) + "))";
    }
    return why;
}

std::string gesture_scope_refusal_text(bool the_gesture_rotates, const std::string &why) {
    return std::string("gizmo: refusing to start a ") + (the_gesture_rotates ? "rotate" : "translate") +
           " gesture: " + why +
           " - this gesture would move nothing; NOTHING was written and the undo stack did not move.";
}

std::string gesture_scope_note_text(bool the_gesture_rotates, std::size_t skipped, const std::string &why,
                                    std::size_t applied) {
    return std::string("[INFO] gizmo: this ") + (the_gesture_rotates ? "rotate" : "translate") +
           " gesture does not apply to " + std::to_string(skipped) +
           " of the selected bones, so the candidate pose does not cover them: " + why +
           "; the candidate pose covers " + std::to_string(applied) + (applied == 1 ? " bone" : " bones");
}

Vec3 world_translation(const Mat4 &matrix) { return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

const std::vector<ModelEvaluation> &edit_pose_pass(TimelineSession &session) {
    return session.evaluator().poses_before_write_back();
}

Vec3 camera_forward(const CameraParameters &camera, float aspect) {
    const CameraViewProjection cvp = camera_view_projection(camera, aspect);
    const Mat4 world = mat4_inverse_rigid(cvp.view);
    return normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));
}

bool parse_float_text(const std::string &text, float *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

bool parse_int_text(const std::string &text, int *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    *out = static_cast<int>(value);
    return true;
}

std::vector<std::string> split(const std::string &text, char separator) {
    std::vector<std::string> parts;
    std::string current;
    for (char c : text) {
        if (c == separator) {
            parts.push_back(current);
            current.clear();
        } else {
            current.push_back(c);
        }
    }
    parts.push_back(current);
    return parts;
}

bool parse_pixel(const std::string &text, float *x, float *y, std::string *error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 2) {
        *error = "'" + text + "' is not a pair of pixels (syntax: <x>,<y>, for example 402.5,318)";
        return false;
    }
    if (!parse_float_text(parts[0], x) || !parse_float_text(parts[1], y)) {
        *error = "'" + text + "' has a coordinate that is not a decimal number (syntax: <x>,<y>)";
        return false;
    }
    return true;
}

bool parse_vec3_text(const std::string &text, Vec3 *out, std::string *error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 3) {
        *error = "'" + text + "' is not three decimal numbers (syntax: x,y,z)";
        return false;
    }
    if (!parse_float_text(parts[0], &out->x) || !parse_float_text(parts[1], &out->y) ||
        !parse_float_text(parts[2], &out->z)) {
        *error = "'" + text + "' has one value that is not a decimal number (syntax: x,y,z)";
        return false;
    }
    return true;
}

bool parse_quat_text(const std::string &text, Quat *out, std::string *error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 4) {
        *error = "'" + text +
                 "' is not four decimal numbers (syntax: x,y,z,w - a quaternion, in the same order as in a VMD file)";
        return false;
    }
    if (!parse_float_text(parts[0], &out->x) || !parse_float_text(parts[1], &out->y) ||
        !parse_float_text(parts[2], &out->z) || !parse_float_text(parts[3], &out->w)) {
        *error = "'" + text + "' has one value that is not a decimal number (syntax: x,y,z,w)";
        return false;
    }
    return true;
}

std::string vec3_values_to_text(const Vec3 &value) {
    return float_text(value.x) + ", " + float_text(value.y) + ", " + float_text(value.z);
}

std::string matrix_json(const Mat4 &matrix) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        if (i != 0)
            out += ",";
        out += float_text(matrix.m[i]);
    }
    return out;
}

std::string upload_evidence_json(const GizmoUploadEvidence &evidence) {
    std::string out = "{";
    out += "\"attempted\":" + std::string(evidence.attempted ? "true" : "false");
    out += ",\"ok\":" + std::string(evidence.ok ? "true" : "false");
    out += ",\"frame\":" + json::integer(evidence.frame);
    out += ",\"instances\":" + json::integer(static_cast<long long>(evidence.instances));
    out += ",\"digest\":" + json::quote(evidence.digest);
    out += ",\"vertex_bytes\":" + json::integer(static_cast<long long>(evidence.vertex_bytes));
    out += ",\"index_bytes\":" + json::integer(static_cast<long long>(evidence.index_bytes));
    out += ",\"bone_matrix_sha256\":" + json::quote(evidence.bone_matrix_sha256);
    out += ",\"bone_matrix_rows\":" + json::integer(static_cast<long long>(evidence.bone_matrix_rows));
    out += ",\"morph_weight_bytes\":" + json::integer(static_cast<long long>(evidence.morph_weight_bytes));
    out += ",\"camera_matrix_sha256\":" + json::quote(evidence.camera_matrix_sha256);
    out += ",\"instance0_vertex_sha256\":" + json::quote(evidence.instance0_vertex_sha256);
    out += ",\"instance0_index_sha256\":" + json::quote(evidence.instance0_index_sha256);
    out += ",\"instance0_vertex_count\":" + json::integer(static_cast<long long>(evidence.instance0_vertex_count));
    out += ",\"instance0_index_count\":" + json::integer(static_cast<long long>(evidence.instance0_index_count));
    out += ",\"instance0_transform\":" + json::quote(evidence.instance0_transform);
    out += ",\"error\":" + json::quote(evidence.error);
    out += "}";
    return out;
}

}

using namespace mmdm::session::gizmo_session_detail;

bool parse_gizmo_op(const std::string &text, GizmoOp *op, std::string *error) {
    const std::vector<std::string> parts = split(text, ':');
    if (parts.empty() || parts[0].empty()) {
        *error = "an empty op (only pick / select / drag are accepted)";
        return false;
    }
    if (parts[0] == "pick") {
        if (parts.size() != 2) {
            *error = "the syntax of pick is pick:<x>,<y> (got " + std::to_string(parts.size() - 1) +
                     " parts; hint: a pixel may not contain a ':')";
            return false;
        }
        op->kind = GizmoOp::Kind::Pick;
        return parse_pixel(parts[1], &op->px, &op->py, error);
    }
    if (parts[0] == "select") {
        if (parts.size() != 2 && parts.size() != 3) {
            *error = "the syntax of select is select:<bone index> or select:<model index>:<bone index>";
            return false;
        }
        op->kind = GizmoOp::Kind::SelectBone;
        const std::string bone_text = parts.back();
        if (parts.size() == 3) {
            if (!parse_int_text(parts[1], &op->model) || op->model < 0) {
                *error = "the model index of select '" + parts[1] + "' is not a non-negative decimal integer";
                return false;
            }
        }
        if (!parse_int_text(bone_text, &op->bone)) {
            *error = "the bone index of select '" + bone_text + "' is not a decimal integer";
            return false;
        }
        if (op->bone < 0) {
            *error = "the bone index of select must be >= 0 (got " + std::to_string(op->bone) + ")";
            return false;
        }
        return true;
    }
    if (parts[0] == "drag") {
        if (parts.size() != 7) {
            *error = "the syntax of drag is drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>"
                     " (split on ':' into 7 parts, got " +
                     std::to_string(parts.size()) + " parts; the handles are listed in " + gizmo_handle_list() +
                     "; space=world|local; constraint=axis|plane|view; snap=0 means no snapping)";
            return false;
        }
        op->kind = GizmoOp::Kind::Drag;
        if (!parse_gizmo_handle(parts[1], &op->handle)) {
            *error = "the handle '" + parts[1] + "' is not recognised (only " + gizmo_handle_list() + ")";
            return false;
        }
        if (!parse_gizmo_space(parts[2], &op->space)) {
            *error = "the space '" + parts[2] + "' is not recognised (only world / local)";
            return false;
        }
        if (!parse_gizmo_constraint(parts[3], &op->constraint)) {
            *error = "the constraint mode '" + parts[3] + "' is not recognised (only axis / plane / view)";
            return false;
        }
        if (!parse_float_text(parts[4], &op->snap) || op->snap < 0.0f) {
            *error = "the snap step '" + parts[4] + "' is not a non-negative decimal number";
            return false;
        }
        std::string why;
        if (!parse_pixel(parts[5], &op->x0, &op->y0, &why) || !parse_pixel(parts[6], &op->x1, &op->y1, &why)) {
            *error = "there is a problem with the two pixel pairs of drag:" + why;
            return false;
        }
        return true;
    }
    if (parts[0] == "keypose") {
        if (parts.size() != 3) {
            *error = "the syntax of keypose is keypose:<bone name>:<frame> (split on ':' into 3 parts, got " +
                     std::to_string(parts.size()) + " parts; a bone name may not contain a ':')";
            return false;
        }
        op->kind = GizmoOp::Kind::KeyPose;
        op->edit_bone = parts[1];
        if (!parse_int_text(parts[2], &op->edit_frame)) {
            *error = "'" + parts[2] + "' is not an integer frame number (syntax: keypose:<bone name>:<frame>)";
            return false;
        }
        return true;
    }
    if (parts[0] == "hit") {
        if (parts.size() != 3) {
            *error = "the syntax of hit is hit:<mode>:<x>,<y> (split on ':' into 3 parts, got " +
                     std::to_string(parts.size()) + " parts; mode=" + gizmo_handle_mode_list() +
                     "; a pixel may not contain a ':')";
            return false;
        }
        op->kind = GizmoOp::Kind::Hit;
        if (!parse_gizmo_handle_mode(parts[1], &op->mode)) {
            *error = "the handle mode '" + parts[1] + "' is not recognised (only " + gizmo_handle_mode_list() + ")";
            return false;
        }
        return parse_pixel(parts[2], &op->px, &op->py, error);
    }
    if (parts[0] == "grab") {
        if (parts.size() != 7) {
            *error = "the syntax of grab is grab:<mode>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>"
                     " (split on ':' into 7 parts, got " +
                     std::to_string(parts.size()) + " parts; mode=" + gizmo_handle_mode_list() +
                     "; space=world|local; constraint=axis|plane|view;"
                     " snap=0 means no snapping)";
            return false;
        }
        op->kind = GizmoOp::Kind::Grab;
        if (!parse_gizmo_handle_mode(parts[1], &op->mode)) {
            *error = "the handle mode '" + parts[1] + "' is not recognised (only " + gizmo_handle_mode_list() + ")";
            return false;
        }
        if (!parse_gizmo_space(parts[2], &op->space)) {
            *error = "the space '" + parts[2] + "' is not recognised (only world / local)";
            return false;
        }
        if (!parse_gizmo_constraint(parts[3], &op->constraint)) {
            *error = "the constraint mode '" + parts[3] + "' is not recognised (only axis / plane / view)";
            return false;
        }
        if (!parse_float_text(parts[4], &op->snap) || op->snap < 0.0f) {
            *error = "the snap step '" + parts[4] + "' is not a non-negative decimal number";
            return false;
        }
        std::string why;
        if (!parse_pixel(parts[5], &op->x0, &op->y0, &why) || !parse_pixel(parts[6], &op->x1, &op->y1, &why)) {
            *error = "there is a problem with the two pixel pairs of grab:" + why;
            return false;
        }
        return true;
    }
    if (parts[0] == "scrub") {
        if (parts.size() != 2) {
            *error = "the syntax of scrub is scrub:<frame> (got " + std::to_string(parts.size() - 1) + " parts)";
            return false;
        }
        op->kind = GizmoOp::Kind::Scrub;
        if (!parse_int_text(parts[1], &op->edit_frame) || op->edit_frame < 0) {
            *error = "the frame number of scrub '" + parts[1] + "' is not a non-negative decimal integer";
            return false;
        }
        return true;
    }
    if (parts[0] == "setkey") {
        if (parts.size() != 5) {
            *error =
                "the syntax of setkey is setkey:<bone name>:<frame>:<tx,ty,tz>:<rx,ry,rz,rw> (split on ':' into 5 parts, got " +
                std::to_string(parts.size()) +
                " parts; a bone name may not contain a ':'; the quaternion is in the same order as in a VMD file)";
            return false;
        }
        op->kind = GizmoOp::Kind::SetKey;
        if (parts[1].empty()) {
            *error = "the bone name of setkey is empty";
            return false;
        }
        op->edit_bone = parts[1];
        if (!parse_int_text(parts[2], &op->edit_frame) || op->edit_frame < 0) {
            *error = "the frame number of setkey '" + parts[2] + "' is not a non-negative decimal integer";
            return false;
        }
        if (!parse_vec3_text(parts[3], &op->edit_transform.translate, error))
            return false;
        if (!parse_quat_text(parts[4], &op->edit_transform.rotate, error))
            return false;
        return true;
    }
    if (parts[0] == "delkey") {
        if (parts.size() != 3) {
            *error = "the syntax of delkey is delkey:<bone name>:<frame> (split on ':' into 3 parts, got " +
                     std::to_string(parts.size()) + " parts)";
            return false;
        }
        op->kind = GizmoOp::Kind::DeleteKey;
        if (parts[1].empty()) {
            *error = "the bone name of delkey is empty";
            return false;
        }
        op->edit_bone = parts[1];
        if (!parse_int_text(parts[2], &op->edit_frame) || op->edit_frame < 0) {
            *error = "the frame number of delkey '" + parts[2] + "' is not a non-negative decimal integer";
            return false;
        }
        return true;
    }
    if (parts[0] == "cancel") {
        if (parts.size() != 1) {
            *error = "cancel takes no argument (got " + std::to_string(parts.size() - 1) +
                     " parts): it is Esc - it drops the candidate pose the drag is holding, and nothing else";
            return false;
        }
        op->kind = GizmoOp::Kind::Cancel;
        return true;
    }
    if (parts[0] == "controllers") {
        if (parts.size() != 1) {
            *error = "controllers takes no argument (got " + std::to_string(parts.size() - 1) +
                     " parts): it builds this model's controllers from the bone names and the hierarchy, in this"
                     " session (the same action the menu row runs), and one transaction";
            return false;
        }
        op->kind = GizmoOp::Kind::Controllers;
        return true;
    }
    if (parts[0] == "undo" || parts[0] == "redo") {
        if (parts.size() != 1) {
            *error =
                parts[0] + " takes no argument (got " + std::to_string(parts.size() - 1) +
                " parts); it undoes / redoes the PREVIOUS gesture (one gesture = one step) and there is nothing else to name";
            return false;
        }
        op->kind = (parts[0] == "undo") ? GizmoOp::Kind::Undo : GizmoOp::Kind::Redo;
        return true;
    }
    *error =
        "the op '" + parts[0] +
        "' is not recognised (only pick / select / drag / hit / grab / scrub / setkey / delkey / keypose / cancel /"
        " controllers / undo / redo)";
    return false;
}

GizmoSession::GizmoSession(TimelineSession &session) : timeline_(session) {}
GizmoSession::~GizmoSession() = default;

void GizmoSession::note(const std::string &line) { log_.push_back(line); }

void GizmoSession::drain_timeline_log() {
    const std::vector<std::string> &lines = timeline().log();
    for (std::size_t i = timeline_log_seen_; i < lines.size(); i++)
        note(lines[i]);
    timeline_log_seen_ = lines.size();
}

bool GizmoSession::validate_request(const GizmoSessionRequest &request, bool require_ops, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    if (require_ops && request.ops.empty()) {
        return fail(
            "not a single --gizmo-op was given: what picking/dragging should run has to be named (the syntax is in --help)");
    }
    return true;
}

void GizmoSession::adopt(const GizmoSessionRequest &request) {
    //   换模型清空手势覆盖：候选姿态属于某一根骨上的那一份姿态，另一份模型里没有它。
    timeline().clear_gesture_override();
    gesture_assembly_ = ViewportAssembly{};
    log_.clear();
    timeline_log_seen_ = 0;
    timeline().take_the_view(write_the_selection(timeline().view(), the_selection_cleared(selection())));
    const SceneCamera first_frame = timeline().camera_at(static_cast<FrameIndex>(request.frame));
    note("[INFO] gizmo: " + std::to_string(timeline().models()) + " model instance(s), frames " +
         std::to_string(timeline().meta().start_frame) + ".." + std::to_string(timeline().meta().end_frame) +
         " (picked at frame " + std::to_string(request.frame) + " frame)");
    note(
        "[INFO] gizmo: scene camera source=" + first_frame.source +
        " from_track=" + (first_frame.from_track ? "true" : "false") + " frame=" + std::to_string(request.frame) +
        " (the viewport and the pick use the SAME scene camera - with a camera track that frame is sampled, without one it falls back to the default camera;"
        " the sampling is one single sample_camera() from eval/motion_sampler.h)" +
        " look_at=" + vec3_values_to_text(first_frame.camera.look_at) +
        " distance=" + float_text(first_frame.camera.distance) + " fov=" + float_text(first_frame.camera.fov_degrees) +
        " eye=" + vec3_values_to_text(first_frame.camera.eye));
    if (!first_frame.from_track) {
        note(
            "[WARN] gizmo: the motion has NOT ONE camera key => the pick uses the VMD camera KEY DEFAULTS"
            " (viewport_default_camera: look_at=(0,10,0) distance=-45 fov=30). This is not a default camera that was read,"
            " it is no camera that was read - the source and this line both say so (the same accounting as in the viewport work).");
    }
    note("[INFO] gizmo: the pixels the pick reads are handed in with each gesture (they are not a cell of this"
         " session): the dump and the pick use the same camera and the pair the call brought");
    if (timeline().has_ik_graph(model_index())) {
        note(
            "[INFO] gizmo: this session holds a CONSTRAINT GRAPH for model " + std::to_string(model_index()) + ":" +
            std::to_string(ik_graph_constraints()) + " constraints / " + std::to_string(ik_graph_driven_frames()) +
            " frame(s) driven by its controllers, text sha256=" + ik_graph_sha256() +
            " (it is a sibling of Scene, it is not in Scene and not in an edit request; a grab keys the controller and never writes this graph)");
    } else {
        note(
            "[INFO] gizmo: this session has NO constraint graph (--ik-graph was not given) => the graph cell of the summary names " +
            timeline().edit_graph_slot() +
            ", while the grab-an-IK-bone-take-over-a-frame gesture does not hold here"
            " (it says so by name); but the NAMED REFUSAL for this IK being off on this frame is independent of the graph - it is a fact of the model"
            " (BoneIk + ik_switch_on)");
    }
    note(
        "[INFO] gizmo: the write-back goes only through the operator '" + std::string(kEditOperatorSetName) + "' / '" +
        std::string(kEditOperatorDeleteName) +
        "' (the only write-back seam, session/edit_seam.h; it goes through the invoke entry - the Scene of the session is lent to the operator,"
        " and the product is written by the session itself with the single encoder in eval/vmd_draft.h); there is no second path that changes data on the GUI side");
    note(
        "[INFO] gizmo: one session (the session is normalised): this class BORROWS the caller's TimelineSession (the one and only Scene);"
        " this class does NOT open a second session (a second one of its own would give every reading here a"
        " different set of bytes, and the two sides could not be compared at all)");
}

TimelineRequest timeline_request_of(const GizmoSessionRequest &request) {
    TimelineRequest timeline;
    timeline.preview = request.preview;
    timeline.start_frame = request.start_frame;
    timeline.end_frame = request.end_frame;
    timeline.profile = request.profile;
    timeline.substeps = request.substeps;
    timeline.frame_cache = true;
    timeline.ik_graph_path = request.ik_graph_path;
    return timeline;
}

bool open_own_gizmo_session(GizmoSession &session, const GizmoSessionRequest &request, const SessionFiles &files,
                            std::string *error) {
    if (!GizmoSession::validate_request(request, true, error))
        return false;
    if (files.model.empty()) {
        if (error != nullptr)
            *error = "--model <pmx> is required: what is picked is the skeleton world position and the skinned vertices"
                     " computed by the evaluator, and without a model there are none";
        return false;
    }
    //   开一份会话与装一份模型是两次调用：这一跑先开一份空工程，再把点名的这几份文件各自走自己的门。
    std::string timeline_error;
    if (!open_and_load(session.timeline(), timeline_request_of(request), files, &timeline_error)) {
        if (error != nullptr)
            *error = "cannot open an evaluation session:" + timeline_error;
        return false;
    }
    session.adopt(request);
    return true;
}

bool GizmoSession::open(const GizmoSessionRequest &request, std::string *error) {
    if (!validate_request(request, true, error))
        return false;
    adopt(request);
    return true;
}

bool GizmoSession::evaluate_at(GizmoGesture &gesture, int frame, std::string *error) {
    //   这一帧算过了没有由驻留的那一份状态自己说（帧、编辑版本与视图的键）：记在手势上的那个帧号答不了
    //   "算的是不是手上这份值"。键换了就在原地把这一帧再算一遍（不推世界、不重放、不挪游标）。
    if (gesture.evaluated_frame == frame) {
        const TimelineSession::SameFrameConditions held = timeline().same_frame_conditions(frame);
        if (held.same_frame && !(held.edit_version_unchanged && held.gesture_unchanged))
            timeline().republish_the_frame(static_cast<FrameIndex>(frame));
        return true;
    }
    timeline().go_to(static_cast<FrameIndex>(frame), timeline().the_start_point_of_the_preview());
    if (!timeline().last_error().empty()) {
        if (error != nullptr)
            *error = timeline().last_error();
        return false;
    }
    gesture.evaluated_frame = frame;
    return true;
}

void GizmoSession::forget_the_gesture(GizmoGesture &gesture) const {
    gesture.dragging = false;
    gesture.transform = GizmoTransform{};
    gesture.drag_start = GizmoTransform{};
    gesture.drag_bones.clear();
    gesture.drag_main = 0;
    gesture.drags_a_controller = false;
    gesture.drags_the_camera = false;
    gesture.drag_controller = GizmoDragController{};
    gesture.group.clear();
    gesture.candidate_seed_bone = -1;
    gesture.candidate_seed_pose_sha256.clear();
    gesture.candidate_seed_bone_world.clear();
}

void GizmoSession::renew_the_gesture(GizmoGesture &gesture) const {
    if (gesture.session_generation == timeline().session_generation())
        return;
    const ViewportSite site = gesture.site;
    gesture = GizmoGesture{};
    gesture.site = site;
    gesture.session_generation = timeline().session_generation();
}

int GizmoSession::the_frame_of(const GizmoGesture &gesture) const {
    if (gesture.frame >= 0)
        return gesture.frame;
    //   还没落帧的那一条手势站在这一份文档打开时站的那一帧上（工程自己记下的那一格）：游标此刻走到哪
    //   都不带走它，与指针那几个入口落帧之后是同一条规矩。
    const int recorded = timeline().project_frame();
    if (recorded >= 0)
        return recorded;
    const int standing = timeline().display_frame();
    return standing >= 0 ? standing : timeline().meta().start_frame;
}

void GizmoSession::land_on_the_displayed_frame(GizmoGesture &gesture) {
    if (timeline().display_frame() >= 0)
        gesture.frame = timeline().display_frame();
}

bool GizmoSession::ensure_frame(GizmoGesture &gesture, std::string *error) {
    //   视口那条路没有"打开时定好帧"这回事：这个类不自己持有一个当前帧。这一条手势还没落过帧，就落在
    //   它第一次算的这一帧上；落过之后它自己站在那一帧上，会话的游标再走也不带走它。
    if (gesture.frame < 0)
        gesture.frame = the_frame_of(gesture);
    return evaluate_at(gesture, gesture.frame, error);
}

SceneCamera GizmoSession::camera_view(const GizmoGesture &gesture) const {
    return timeline().camera_at(static_cast<FrameIndex>(the_frame_of(gesture)));
}

CameraParameters GizmoSession::camera(const GizmoGesture &gesture) const { return camera_view(gesture).camera; }
std::string GizmoSession::camera_source(const GizmoGesture &gesture) const { return camera_view(gesture).source; }
bool GizmoSession::camera_from_track(const GizmoGesture &gesture) const { return camera_view(gesture).from_track; }

GizmoSession::BonePixelProjection GizmoSession::project_bone_pixel(GizmoGesture &gesture, int bone, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    BonePixelProjection out;
    out.bone = bone;
    std::string error;
    if (!ensure_frame(gesture, &error)) {
        out.error = "[FAIL] bone pixel: this frame cannot be evaluated:" + error;
        return out;
    }
    if (gesture.site.width <= 0 || gesture.site.height <= 0) {
        out.error = "[FAIL] bone pixel: the pixels used for picking / projection are " +
                    std::to_string(gesture.site.width) + "x" + std::to_string(gesture.site.height) +
                    " (both width and height must be > 0) - without pixels there is no projection"
                    " (the only source on the window path is the viewport widget's own width()/height())";
        return out;
    }
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(results);
    if (model.asset == nullptr || evaluated == nullptr) {
        out.error = model_out_of_range_text();
        return out;
    }
    const DeformSkeleton &skeleton = model.asset->skeleton;
    if (bone < 0 || static_cast<std::size_t>(bone) >= evaluated->bones.size() ||
        static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        out.error = "[FAIL] bone pixel: the bone index " + std::to_string(bone) + " is out of range (this model has " +
                    std::to_string(skeleton.bones.size()) + " bones)";
        return out;
    }
    const SceneCamera view = camera_view(gesture);
    out.frame = the_frame_of(gesture);
    out.bone_name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    out.width = gesture.site.width;
    out.height = gesture.site.height;
    out.camera_source = view.source;
    out.matrices = camera_view_projection(view.camera, viewport_aspect(gesture));
    out.camera_matrix_sha256 = scene_camera_matrix_sha256(view.camera, viewport_aspect(gesture));
    out.world = world_translation(evaluated->bones[static_cast<std::size_t>(bone)].world);
    if (!project_world_to_pixel(out.matrices.view, out.matrices.projection, out.width, out.height, out.world,
                                &out.pixel, &error)) {
        out.error = "[FAIL] bone pixel: it does not project:" + error;
        return out;
    }
    out.look_at = view.camera.look_at;
    if (!project_world_to_pixel(out.matrices.view, out.matrices.projection, out.width, out.height, out.look_at,
                                &out.look_at_pixel, &error)) {
        out.error = "[FAIL] bone pixel: the look-at point does not project:" + error;
        return out;
    }
    out.ok = true;
    return out;
}

bool GizmoSession::pixel_ray(const GizmoGesture &gesture, float px, float py, Ray *out, std::string *error) const {
    if (gesture.site.width <= 0 || gesture.site.height <= 0) {
        if (error != nullptr) {
            *error = "[FAIL] gizmo: the pixels used for picking are " + std::to_string(gesture.site.width) + "x" +
                     std::to_string(gesture.site.height) +
                     " (both width and height must be > 0) - without pixels there is no ray."
                     " the only source on the window path is the VIEWPORT WIDGET'S OWN width()/height(), handed in with"
                     " each gesture (the placeholder that stood here is gone).";
        }
        return false;
    }
    const float aspect = viewport_aspect(gesture);
    const CameraParameters camera = camera_view(gesture).camera;
    if (!viewport_pixel_ray(camera, aspect, gesture.site.width, gesture.site.height, px, py, out, error)) {
        if (error != nullptr)
            *error = "[FAIL] gizmo: no ray for pixel (" + float_text(px) + ", " + float_text(py) + "): " + *error;
        return false;
    }
    return true;
}

GizmoSession::GizmoModel GizmoSession::the_model() const {
    GizmoModel out;
    const std::size_t index = model_index();
    out.value = timeline().edit().model_at(index);
    out.asset = timeline().asset_of(index);
    return out;
}

const ModelEvaluation *GizmoSession::the_model_pose(const std::vector<ModelEvaluation> &poses) const {
    const std::size_t index = model_index();
    return index < poses.size() ? &poses[index] : nullptr;
}

std::string GizmoSession::model_out_of_range_text() const {
    const std::size_t count = timeline().models();
    return "[FAIL] gizmo: the current model index " + std::to_string(model_index()) +
           " is out of range: the scene has " + std::to_string(count) + " model instance(s)";
}

void GizmoSession::select_morph(const std::string &name, SelectMode mode) {
    timeline().take_the_view(
        write_the_selection(timeline().view(), the_selection_after_a_morph_click(selection(), name, mode)));
}

void GizmoSession::select_camera(SelectMode mode) {
    timeline().take_the_view(
        write_the_selection(timeline().view(), the_selection_after_a_camera_click(selection(), mode)));
}

GizmoSession::TakeoverSubject GizmoSession::takeover_subject_of(const std::string &bone_name, int frame) const {
    TakeoverSubject subject;
    const GizmoModel model = the_model();
    if (model.asset == nullptr)
        return subject;
    const DeformSkeleton &skeleton = model.asset->skeleton;
    const BoneIndex bone = skeleton.find(bone_name);
    if (bone < 0)
        return subject;
    subject.ik_bone = bone;
    subject.is_ik_bone = skeleton.bones[static_cast<std::size_t>(bone)].ik.enabled;
    if (!subject.is_ik_bone)
        return subject;
    MotionSampler sampler(*model.asset, model.value->motion());
    SampledMotion sampled;
    sampled.resize(*model.asset);
    sampler.sample(static_cast<FrameIndex>(frame), sampled);
    subject.ik_on_at_frame = ik_switch_on(sampled, bone);
    if (const IkConstraintGraph *graph = timeline().ik_graph_of(model_index())) {
        std::size_t constraint = 0;
        BoneIndex resolved = -1;
        std::string error;
        if (ik_takeover_resolve_subject(*graph, skeleton, bone_name, constraint, resolved, error)) {
            subject.is_graph_chain = true;
            subject.constraint = constraint;
            subject.chain_token = bone_name;
        }
    }
    if (!subject.ik_on_at_frame) {
        subject.ik_off_message =
            subject.is_graph_chain
                ? ik_takeover_ik_off_message(skeleton, *timeline().ik_graph_of(model_index()), subject.constraint, bone,
                                             static_cast<FrameIndex>(frame))
                : ik_off_without_graph_text(skeleton, bone, static_cast<FrameIndex>(frame));
    }
    return subject;
}

void GizmoSession::refuse_takeover(GizmoOpResult &result, const std::string &why) {
    result.graph_sha_before = timeline().ik_graph_sha256(model_index());
    result.graph_sha_after = result.graph_sha_before;
    result.graph_slot_before = timeline().edit_graph_slot();
    result.graph_slot_after = result.graph_slot_before;
    result.takeover_refused = true;
    result.takeover_problem = why;
    result.ok = false;
    result.error = "[FAIL] " + why;
    note("[WARN] gizmo: " + why);
}

void GizmoSession::run_takeover_for(GizmoOpResult &result, const TakeoverSubject &subject, int frame) {
    result.takeover_attempted = true;
    result.takeover_chain = subject.chain_token;
    result.graph_sha_before = timeline().ik_graph_sha256(model_index());
    result.graph_slot_before = timeline().edit_graph_slot();
    IkTakeoverRequest request;
    request.model = model_index();
    request.chain = subject.chain_token;
    request.frame = frame;
    result.takeover = apply_takeover_request(timeline(), request);
    result.graph_sha_after = timeline().ik_graph_sha256(model_index());
    result.graph_slot_after = timeline().edit_graph_slot();
    note("[INFO] gizmo: the takeover half bone '" + result.bone_name + "' chain='" + subject.chain_token +
         "' frame=" + std::to_string(frame) + "; operator '" + result.takeover.operator_name +
         "' found=" + (result.takeover.operator_found ? "1" : "0") + " status=" + result.takeover.status +
         " wrote_edit=" + (result.takeover.wrote_edit ? "1" : "0") + "; graph text sha256 " +
         (result.graph_sha_before.empty() ? std::string("absent") : result.graph_sha_before) + " -> " +
         (result.graph_sha_after.empty() ? std::string("absent") : result.graph_sha_after) + " (driven frames " +
         std::to_string(ik_graph_driven_frames()) + "; the summary cell " + result.graph_slot_before + " -> " +
         result.graph_slot_after + ")");
    for (const std::string &line : split(result.takeover.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    if (!result.takeover.ok) {
        result.ok = false;
        result.error = "[FAIL] gizmo: the controller key half did not happen:" + result.takeover.problem;
        note(result.error);
    }
}

std::string GizmoSession::pose_digest_at(int frame, int bone, std::string *bone_world) {
    const TimelineFrameSample &sample =
        timeline().go_to(static_cast<FrameIndex>(frame), timeline().the_start_point_of_the_preview());
    if (bone_world != nullptr) {
        Mat4 world = Mat4{};
        const ModelEvaluation *evaluated = the_model_pose(timeline().evaluator().results());
        if (evaluated != nullptr && bone >= 0 && static_cast<std::size_t>(bone) < evaluated->bones.size()) {
            world = evaluated->bones[static_cast<std::size_t>(bone)].world;
        }
        *bone_world = matrix_json(world);
    }
    return sample.frames.pose_sha256;
}

void GizmoSession::fill_range_after_edit(GizmoGesture &gesture, GizmoOpResult &result) {
    const auto finish_upload = [&]() {
        if (!gesture.upload_evidence)
            return;
        result.upload_after = upload_evidence(gesture, result.frame, gesture.site.width, gesture.site.height);
        result.upload_changed =
            (result.upload_before.ok && result.upload_after.ok && !result.upload_before.digest.empty() &&
             result.upload_before.digest != result.upload_after.digest);
        if (result.upload_after.attempted && !result.upload_after.ok) {
            note("[FAIL] gizmo: after the edit the bytes-to-upload cannot be assembled:" + result.upload_after.error);
            return;
        }
        note("[INFO] gizmo: the uploaded bytes frame=" + std::to_string(result.upload_after.frame) +
             " sha256=" + result.upload_before.digest + " -> " + result.upload_after.digest +
             " changed=" + (result.upload_changed ? "true" : "false") +
             " (instance 0 vertices sha256=" + result.upload_before.instance0_vertex_sha256 + " -> " +
             result.upload_after.instance0_vertex_sha256 + "; " + std::to_string(result.upload_after.vertex_bytes) +
             " bytes of vertices + " + std::to_string(result.upload_after.index_bytes) + " bytes of indices)");
    };
    const bool wrote = result.edit.wrote_edit || (result.takeover_attempted && result.takeover.wrote_edit);
    if (!wrote) {
        finish_upload();
        return;
    }
    const MotionRange range = timeline().refresh_after_edit(model_index());
    result.range_recomputed = true;
    result.max_frame_before = static_cast<int>(range.max_frame_before);
    result.max_frame_after = static_cast<int>(range.max_frame_after);
    result.timeline_end_before = static_cast<int>(range.timeline_end_before);
    result.timeline_end_after = static_cast<int>(range.timeline_end_after);
    result.cache_entries_dropped = range.cache_entries_dropped;
    gesture.evaluated_frame = -1;
    const int frame = result.frame;
    result.pose_after_sha256 = pose_digest_at(frame, result.bone, &result.bone_world_after);
    result.pose_changed = (!result.pose_before_sha256.empty() && !result.pose_after_sha256.empty() &&
                           result.pose_before_sha256 != result.pose_after_sha256);
    note("[INFO] gizmo: edit visible frame=" + std::to_string(frame) + " bone #" + std::to_string(result.bone) + " '" +
         result.bone_name + "' world=(" + result.bone_world_before + ") -> (" + result.bone_world_after +
         ") pose_sha256=" + result.pose_before_sha256 + " -> " + result.pose_after_sha256 + " pose_changed=" +
         (result.pose_changed ? "true" : "false") + "; range max_frame " + std::to_string(result.max_frame_before) +
         " -> " + std::to_string(result.max_frame_after) + ", timeline end frame " +
         std::to_string(result.timeline_end_before) + " -> " + std::to_string(result.timeline_end_after) +
         " (frame cache invalidated " + std::to_string(result.cache_entries_dropped) + " entries)");
    finish_upload();
}

ViewportScene GizmoSession::assemble_upload_scene(GizmoGesture &gesture, int frame, int width, int height,
                                                  std::string *error) {
    renew_the_gesture(gesture);
    ViewportScene scene;
    scene.frame = frame;
    std::string eval_error;
    if (!evaluate_at(gesture, frame, &eval_error)) {
        scene.error = eval_error;
        if (error != nullptr)
            *error = eval_error;
        return scene;
    }
    SessionSceneRequest request;
    request.frame = frame;
    request.width = width;
    request.height = height;
    request.world_start = timeline().the_start_point_of_the_preview();
    //   常驻那一份：索引流与材质段按资产身份共享，顶点流原地覆写（不每一拍新建第二份装配）。
    scene = assemble_viewport_scene(request, timeline(), &gesture_assembly_);
    for (const std::string &line : scene.log)
        note(line);
    if (!scene.ok && error != nullptr)
        *error = scene.error;
    return scene;
}

GizmoUploadEvidence GizmoSession::upload_evidence(GizmoGesture &gesture, int frame, int width, int height) {
    renew_the_gesture(gesture);
    const ViewportScene scene = assemble_upload_scene(gesture, frame, width, height, nullptr);
    return upload_evidence_of(scene);
}

void GizmoSession::capture_upload_before(GizmoGesture &gesture, GizmoOpResult &result) {
    if (!gesture.upload_evidence)
        return;
    result.upload_before = upload_evidence(gesture, result.frame, gesture.site.width, gesture.site.height);
}

//  这一族画不画：选择里至少一根骨能做到它才画。控制器不是骨（它自己不带这两个位，两个手势对它都成立），
//  所以选中控制器时两族都画——与上一批一样点得中。读的是与手势判定同一处的那两个位。
GizmoHandleFamilyReading GizmoSession::the_families_to_draw() const {
    GizmoHandleFamilyReading reading;
    const GizmoModel model = the_model();
    if (model.asset != nullptr) {
        const DeformSkeleton &skeleton = model.asset->skeleton;
        for (const BoneIndex bone : selection().bones) {
            if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
                continue;
            const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
            reading.selected += 1;
            reading.can_translate += the_bone_can_be_translated(one) ? 1 : 0;
            reading.can_rotate += the_bone_can_be_rotated(one) ? 1 : 0;
        }
    }
    const bool the_controller_carries_no_bit = selection().bones.empty() && !selection().controller.empty();
    reading.translate_drawn = the_controller_carries_no_bit || reading.can_translate > 0;
    reading.rotate_drawn = the_controller_carries_no_bit || reading.can_rotate > 0;
    reading.families_drawn = (reading.translate_drawn ? 1 : 0) + (reading.rotate_drawn ? 1 : 0);
    return reading;
}

GizmoHandleDrawing GizmoSession::drawn_handles(GizmoGesture &gesture, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoHandleDrawing out;
    out.reading = the_families_to_draw();
    std::string why;
    if (out.reading.translate_drawn) {
        out.translate = handle_geometry(gesture, GizmoHandleMode::Translate, &why);
        out.reading.translate_drawn = out.translate.ok;
    }
    if (out.reading.rotate_drawn) {
        out.rotate = handle_geometry(gesture, GizmoHandleMode::Rotate, &why);
        out.reading.rotate_drawn = out.rotate.ok;
    }
    out.reading.families_drawn = (out.reading.translate_drawn ? 1 : 0) + (out.reading.rotate_drawn ? 1 : 0);
    return out;
}

GizmoOpResult GizmoSession::prepare_result(const GizmoGesture &gesture, const char *kind, int index) const {
    GizmoOpResult result;
    result.index = index;
    result.kind = kind;
    result.frame = the_frame_of(gesture);
    result.handle = gizmo_handle_name(gesture.drag_spec.handle);
    result.space = gizmo_space_name(gesture.drag_spec.space);
    result.constraint = gizmo_constraint_name(gesture.drag_spec.constraint);
    return result;
}

}
}
