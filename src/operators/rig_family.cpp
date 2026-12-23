#include "operators/rig_family.h"
#include "core/editor_camera.h"
#include "core/path_text.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "core/text_builder.h"
#include "io/text_spelling.h"
#include "operators/derived_store.h"
#include "operators/door_internal.h"
#include "operators/external_parents.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/answer.h"
#include "operators/reading_text.h"
#include "operators/values.h"
#include "report/digest.h"
#include "session/model_assets.h"
#include "operators/model_usage_cells.h"
#include "operators/picture.h"
#include "operators/scene_camera.h"
#include "session/selection.h"

#include <cstddef>
#include <filesystem>
#include <fstream>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

using namespace gizmo_detail;

namespace {

constexpr const char *kTheOneShapeTheBoneExitWrites = "json";

//   The machine and the pose it holds for this frame: asking for the pose is what computes it, and the key on that cell
//   is what makes a second ask free.
const SkeletonEvaluator &machine_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &derived = derived_store();
    derived.pose_at(edit, view, frame);
    return *derived.rig_machine();
}

bool pose_answers_this_frame(const EditData &edit, const session::View &view, FrameIndex frame) {
    return derived_store().pose_stands_at(edit.identity(), view.frame_key(), frame);
}

//   The two permission bits this bone carries, read where the gesture reads them: one judgement, so the panel and the
//   g / r gesture can never disagree about what a bone may do.
void name_cells_this_bone_can_hold(const ModelAsset &asset, int bone, PoseReading *pose) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size())
        return;
    const Bone &one = asset.skeleton.bones[static_cast<std::size_t>(bone)];
    pose->can_translate = session::gesture_applies_to(one, false);
    pose->can_rotate = session::gesture_applies_to(one, true);
}

Vec3 world_position(const Mat4 &matrix) { return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

//   The seven cells of one controller: the translation and the rotation its own key carries, with the gesture candidate
//   the picture follows put over them. False when this model's plan names no such controller, so the caller says why.
bool controller_numbers(const EditData &edit, const session::View &view, const ModelAsset &asset,
                        const MotionValue &motion, std::size_t model, const std::string &name, FrameIndex frame,
                        PoseReading *pose) {
    //   The curves a draft key gives reach this sample the way they reach the evaluator's, so the cells read what the
    //   picture reads while a curve is being dragged.
    const Model *held = edit.model_at(model);
    MotionSampler sampler(asset, motion);
    if (held != nullptr)
        sampler.hold_curves(view.candidate().curves_for(held->model_identity()));
    const ControllerReading reading =
        read_controller_value(asset, motion, planned_controllers_of(asset), name, frame, &sampler);
    if (reading.place.kind != ControllerKind::Controller)
        return false;
    //   The name the cells belong to is the controller's own name: it is the address its key is written under and the
    //   only word by which the panel's sentence tells this subject from a bone.
    pose->bone_name = name;
    pose->tx = reading.value.x;
    pose->ty = reading.value.y;
    pose->tz = reading.value.z;
    pose->rx = reading.rotation.x;
    pose->ry = reading.rotation.y;
    pose->rz = reading.rotation.z;
    pose->rw = reading.rotation.w;
    const GestureOverrideController *candidate = view.candidate().controller_at(name);
    if (held == nullptr || candidate == nullptr || !candidate->holds() ||
        !view.candidate().belongs_to(held->model_identity()))
        return true;
    if (candidate->has_position) {
        pose->tx = candidate->position.x;
        pose->ty = candidate->position.y;
        pose->tz = candidate->position.z;
    }
    if (candidate->has_rotation) {
        pose->rx = candidate->rotation.x;
        pose->ry = candidate->rotation.y;
        pose->rz = candidate->rotation.z;
        pose->rw = candidate->rotation.w;
    }
    return true;
}

//   One subject's seven cells: the translation and the rotation its keys carry, read in key space, which is the space
//   the panel writes them back in. A controller stands on the same seven cells as a bone - its value is the key its own
//   track holds - and only the name its sentence carries differs.
PoseReading pose_of_the_selection(const EditData &edit, const session::View &view, FrameIndex frame,
                                  bool frame_has_to_be_computed) {
    PoseReading pose;
    pose.frame = static_cast<int>(frame);
    pose.bone = view.selection().main_bone();
    if (edit.models() == 0) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const std::size_t model = current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    if (asset == nullptr) {
        pose.problem = "the model this session stands on names no file this session parsed, so there is no skeleton"
                       " this frame's pose could be read off";
        return pose;
    }
    name_cells_this_bone_can_hold(*asset, pose.bone, &pose);
    const std::string controller = view.selection().controller;
    if (pose.bone < 0 && !controller.empty()) {
        const MotionValue *motion = edit.motion_of(model);
        if (motion == nullptr) {
            pose.problem = "the model this session stands on carries no action, so there is no key a controller's value"
                           " could be read off";
            return pose;
        }
        if (!controller_numbers(edit, view, *asset, *motion, model, controller, frame, &pose)) {
            pose.problem = TextBuilder()
                               .literal("the selected controller '")
                               .literal(controller)
                               .literal("' is not one this model's own chains name, so there is no value standing"
                                        " where it did")
                               .take();
            return pose;
        }
        //   A controller is not a bone of the model, so no bone's bits and no fixed axis have anything to say about it:
        //   its two halves are writable and the rotation is its own.
        pose.can_translate = true;
        pose.can_rotate = true;
        pose.ok = true;
        return pose;
    }
    if (pose.bone < 0) {
        pose.problem =
            "nothing is selected (click a bone in the viewport, a controller marker there, or a bone row or a"
            " controller row in the structure view; the model row is the MODEL)";
        return pose;
    }
    if (!frame_has_to_be_computed && !pose_answers_this_frame(edit, view, frame)) {
        pose.problem = "this frame has not been computed yet (the picture is assembled for it later; the fields show"
                       " the last computed frame until then)";
        return pose;
    }
    const std::vector<ModelEvaluation> &rows = machine_of(edit, view, frame).poses_before_write_back();
    if (model >= rows.size() || static_cast<std::size_t>(pose.bone) >= rows[model].bones.size()) {
        pose.problem = TextBuilder().literal("this frame's evaluation carries no bone ").integer(pose.bone).take();
        return pose;
    }
    const BonePose &one = rows[model].bones[static_cast<std::size_t>(pose.bone)];
    pose.tx = one.anim_translate.x;
    pose.ty = one.anim_translate.y;
    pose.tz = one.anim_translate.z;
    pose.rx = one.anim_rotate.x;
    pose.ry = one.anim_rotate.y;
    pose.rz = one.anim_rotate.z;
    pose.rw = one.anim_rotate.w;
    pose.bone_name = asset->skeleton.bones[static_cast<std::size_t>(pose.bone)].name;
    pose.ok = true;
    return pose;
}

//   The weight of the selected morph at this frame: the number the picture reads, so it is the evaluation of that frame
//   that answers it and never a second sampling of the motion.
MorphWeightReading morph_weight_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    MorphWeightReading out;
    out.frame = static_cast<int>(frame);
    if (edit.models() == 0) {
        out.problem = "this scene holds no model - a morph weight is one model's morph at this frame, so there is no"
                      " weight to read here (import a PMX, or open a project that carries one)";
        return out;
    }
    const std::size_t model = current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const std::vector<int> selected = selected_morph_indices(view, asset);
    if (selected.empty()) {
        out.problem = "no morph selected (click a morph row in the structure view)";
        return out;
    }
    out.selected = true;
    out.index = selected.back();
    if (asset == nullptr || static_cast<std::size_t>(out.index) >= asset->morphs.size()) {
        out.problem =
            TextBuilder().literal("the morph #").integer(out.index).literal(" is not one this model carries").take();
        return out;
    }
    out.morph = asset->morphs[static_cast<std::size_t>(out.index)].name;
    //   The evaluation is asked for instead of the pose cache: a candidate of this frame moves the key that cache is
    //   held under, so a check made before the ask would answer that this frame was never computed and the weight would
    //   go blank exactly while it is being typed.
    const std::vector<ModelEvaluation> &rows = machine_of(edit, view, frame).results();
    if (model >= rows.size() || static_cast<std::size_t>(out.index) >= rows[model].morph_weights.size()) {
        out.problem = TextBuilder()
                          .literal("the evaluated pose of frame ")
                          .integer(frame)
                          .literal(" carries no weight for morph #")
                          .integer(out.index)
                          .take();
        return out;
    }
    out.ok = true;
    out.weight = rows[model].morph_weights[static_cast<std::size_t>(out.index)];
    return out;
}

CameraFramingReading camera_framing_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    CameraFramingReading out;
    out.selected = view.selection().on_scene_camera;
    out.frame = static_cast<int>(frame);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    out.source = values::scene_camera_source_name(scene.source);
    out.look_at = scene.camera.look_at;
    out.rotation = scene.camera.rotation;
    out.distance = scene.camera.distance;
    out.fov_degrees = scene.camera.fov_degrees;
    out.perspective = scene.camera.perspective;
    return out;
}

ViewCameraReading view_camera_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                 const ViewportSite &site) {
    ViewCameraReading out;
    out.width = site.width;
    out.height = site.height;
    out.frame = static_cast<int>(frame);
    out.editor_camera = view.editor_camera().active;
    out.view_attached = view.attached();
    out.pivot = view.editor_camera().pivot;
    out.yaw = view.editor_camera().yaw;
    out.pitch = view.editor_camera().pitch;
    out.distance = view.editor_camera().distance;
    const values::SceneCamera looking = camera_viewport_looks_through(edit, view, frame);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    out.camera_source = values::scene_camera_source_name(looking.source);
    out.scene_camera_source = values::scene_camera_source_name(scene.source);
    if (site.known()) {
        const float aspect = site.aspect();
        out.assembly_camera_sha256 = values::scene_camera_matrix_sha256(looking.camera, aspect);
        const values::SceneCamera picking =
            camera_viewport_looks_through(edit, view, frame_gesture_stands_on(edit, view));
        out.picking_camera_sha256 = values::scene_camera_matrix_sha256(picking.camera, aspect);
        out.scene_camera_sha256 = values::scene_camera_matrix_sha256(scene.camera, aspect);
        out.cameras_matched =
            !out.assembly_camera_sha256.empty() && out.assembly_camera_sha256 == out.picking_camera_sha256;
    }
    return out;
}

CameraGizmoReading camera_gizmo_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                   const ViewportSite &site) {
    CameraGizmoReading out;
    out.selected = view.selection().on_scene_camera;
    out.frame = static_cast<int>(frame);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    out.camera_source = values::scene_camera_source_name(scene.source);
    out.eye = scene.camera.eye;
    out.look_at = scene.camera.look_at;
    out.width = site.width;
    out.height = site.height;
    out.radius = values::kOuterRadiusLogicalPixels;
    if (!site.known()) {
        out.problem = TextBuilder()
                          .literal("the real widget pixels of the viewport did not come with this call (now ")
                          .integer(site.width)
                          .literal("x")
                          .integer(site.height)
                          .literal("): the gaze dot is a pixel and a radius, so it wants a pair of pixels")
                          .take();
        return out;
    }
    out.drawn = values::camera_gizmo_of(scene.camera, site.aspect(), out.selected).drawn &&
                values::camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    std::string error;
    if (!session::camera_gaze_pixel(camera_viewport_looks_through(edit, view, frame).camera, scene.camera.look_at,
                                    site.width, site.height, &out.pixel, &error)) {
        out.problem = TextBuilder().literal("camera gizmo: ").literal(error).take();
        return out;
    }
    out.ok = true;
    return out;
}

}

HandleOverlay handle_overlay_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                const ViewportSite &site) {
    HandleOverlay overlay;
    const auto &gesture = view.gesture();
    const auto &drag = gesture.drag_request;
    if (gesture.modal_dragging && values::gizmo_handle_is_rotate(drag.handle)) {
        overlay.feedback.link_pointer = true;
        overlay.feedback.origin = drag.pivot_pixel;
    }
    if (!view.display().gizmo)
        return overlay;
    auto &families = overlay.reading;
    families = families_to_draw(edit, view);
    if (!families.families_drawn)
        return overlay;
    values::GizmoHitRequest request;
    std::string why;
    if (!hit_request_of(edit, view, frame, site, &request, &why)) {
        overlay.translate.error = overlay.rotate.error = why;
    } else {
        const auto &actual = gesture.feedback;
        if (actual.active || gesture.dragging) {
            auto &feedback = overlay.feedback;
            request.basis = drag.basis;
            feedback.handle = drag.handle;
            feedback.space = drag.space;
            feedback.constraint = drag.constraint;
            feedback.fixed = actual.axis_name == "fixed" || length(drag.turn_around) > 0.0f;
            feedback.moving = actual.moved_bones;
            feedback.precise = actual.precision;
            feedback.snapping = actual.snap_step > 0.0f;
            feedback.snap_step = actual.snap_step;
            feedback.angle = actual.amount;
            feedback.displacement = actual.translation;
            feedback.numeric = actual.numeric_text;
            feedback.problem = actual.unavailable;
            const auto project = [&](Vec3 p, Vec2 *pixel) {
                return project_world_to_pixel(request.view, request.projection, site.width, site.height, p, pixel,
                                              &why);
            };
            feedback.dragging = actual.active;
            project(drag.pivot, &feedback.origin);
            project(request.pivot, &feedback.end);
            project(drag.start_ray.origin + drag.start_ray.direction, &feedback.start);
            const bool rotate = values::gizmo_handle_is_rotate(drag.handle);
            const Vec3 axis =
                rotate ? values::gizmo_rotation_axis(drag) : values::gizmo_handle_axis(drag.handle, drag.basis);
            auto anchor = request;
            anchor.pivot = drag.pivot;
            feedback.clockwise = dot(anchor.sightline(), axis) < 0.0f;
            if (drag.constraint == values::GizmoConstraint::Plane) {
                const auto axes = values::gizmo_plane_axes(drag.handle);
                for (std::size_t i = 0; i < axes.size(); ++i)
                    feedback.guides[i] = {anchor.screen_vector(values::gizmo_handle_axis(axes[i], drag.basis)),
                                          axes[i]};
            } else if (drag.constraint == values::GizmoConstraint::Axis || feedback.fixed) {
                feedback.guides[0] = {anchor.screen_vector(axis), drag.handle};
            }
        }
        if (families.translate_drawn)
            overlay.translate = values::gizmo_handle_geometry(request);
        if (families.rotate_drawn) {
            request.mode = values::GizmoHandleMode::Rotate;
            overlay.rotate = values::gizmo_handle_geometry(request);
        }
    }
    families.translate_drawn = overlay.translate.ok;
    families.rotate_drawn = overlay.rotate.ok;
    families.families_drawn = int(families.translate_drawn) + int(families.rotate_drawn);
    return overlay;
}

HandlesReading handles_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site) {
    HandlesReading reading;
    static_cast<HandleOverlay &>(reading) = handle_overlay_of(edit, view, frame, site);
    reading.view = view_camera_of(edit, view, frame, site);
    reading.camera = camera_gizmo_of(edit, view, frame, site);
    reading.edit_digest = edit.identity().hex();
    return reading;
}

namespace {

ModelUsageReading model_usage_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                 std::vector<std::string> *notes) {
    ModelUsageReading out;
    const SkeletonEvaluator &machine = machine_of(edit, view, frame);
    std::vector<Identity> identities;
    identities.reserve(edit.models());
    for (std::size_t model = 0; model < edit.models(); model++) {
        const Model *held = edit.model_at(model);
        identities.push_back(held == nullptr ? Identity() : held->identity());
    }
    const std::vector<values::ModelUsageRow> rows = values::model_usage_rows(machine, identities, notes);
    const values::ModelUsageTotals totals = values::model_usage_totals(machine);
    out.rows = values::model_usage_rebuild_json(rows);
    out.columns = values::model_usage_rebuild_columns(rows, totals);
    out.runtime_builds = totals.runtime_builds;
    out.sampler_builds = totals.sampler_builds;
    out.skins = totals.skins;
    out.world_matrix_updates = totals.world_matrix_updates;
    out.after_physics_world_matrix_updates = totals.after_physics_world_matrix_updates;
    return out;
}

//   The bones of one frame written out as one JSON object per line, the temporary file renamed into place only once the
//   whole text is on disk: a half product is never left behind under the name the call asked for.
BonesReading bones_of(const EditData &edit, const session::View &view, const std::string &path,
                      const std::string &model_pin, const std::string &format) {
    BonesReading out;
    out.path = path;
    if (path.empty()) {
        out.problem = "the bone exit wants a PRODUCT PATH (the output= parameter of the dump_bones operator) - without"
                      " a path there is nothing to write; not one byte was written.";
        return out;
    }
    if (!format.empty() && format != kTheOneShapeTheBoneExitWrites) {
        out.problem = TextBuilder()
                          .literal("the bone exit: format '")
                          .literal(format)
                          .literal("' is not the one shape this entry writes ('")
                          .literal(kTheOneShapeTheBoneExitWrites)
                          .literal("'); not one byte was written.")
                          .take();
        return out;
    }
    if (edit.models() == 0) {
        out.problem = "the bone exit: this scene holds no model - there is no skeleton to hand over (import a .pmx"
                      " first); not one byte was written.";
        return out;
    }
    const std::size_t model = current_model(edit, view).index;
    if (model >= edit.models()) {
        out.problem = TextBuilder()
                          .literal("the bone exit ")
                          .literal(io::quote(path))
                          .literal(": the current model index ")
                          .integer(static_cast<long long>(model))
                          .literal(" is out of range: the scene has ")
                          .integer(static_cast<long long>(edit.models()))
                          .literal(" model instance(s) - not one byte was written.")
                          .take();
        return out;
    }
    const Model *held = edit.model_at(model);
    const std::string standing = held == nullptr ? std::string() : held->record().source_path();
    if (!model_pin.empty() && model_pin != standing) {
        out.problem = TextBuilder()
                          .literal("the bone exit ")
                          .literal(io::quote(path))
                          .literal(": model names ")
                          .literal(io::quote(model_pin))
                          .literal(", which is not the model this session stands on (")
                          .literal(io::quote(standing))
                          .literal("); this entry writes the bones of the frame this session stands on, so a"
                                   " different model would describe a different skeleton. Not one byte was written.")
                          .take();
        return out;
    }
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        out.problem = TextBuilder()
                          .literal("the bone exit ")
                          .literal(io::quote(path))
                          .literal(": the model this session stands on names no file this session parsed, so there"
                                   " is no skeleton to write; not one byte was written.")
                          .take();
        return out;
    }
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const std::vector<ModelEvaluation> &rows = machine_of(edit, view, frame).results();
    if (model >= rows.size()) {
        out.problem = TextBuilder()
                          .literal("the bone exit ")
                          .literal(io::quote(path))
                          .literal(": the current model index ")
                          .integer(static_cast<long long>(model))
                          .literal(" is out of range: the evaluator carries ")
                          .integer(static_cast<long long>(rows.size()))
                          .literal(" result(s) - not one byte was written.")
                          .take();
        return out;
    }
    const Skeleton &skeleton = asset->skeleton;
    if (rows[model].bones.size() != skeleton.bones.size()) {
        out.problem = TextBuilder()
                          .literal("the bone exit ")
                          .literal(io::quote(path))
                          .literal(": the evaluated result does not match the skeleton (the skeleton has ")
                          .integer(static_cast<long long>(skeleton.bones.size()))
                          .literal(" bones, the evaluated result ")
                          .integer(static_cast<long long>(rows[model].bones.size()))
                          .literal(") - that is a defect, not no-model (not one byte was written).")
                          .take();
        return out;
    }
    const std::vector<BonePose> &bones = rows[model].bones;
    TextBuilder product;
    for (std::size_t at = 0; at < bones.size(); at++) {
        product.literal("{\"frame\":")
            .integer(frame)
            .literal(",\"bone\":")
            .text(skeleton.bones[at].name)
            .literal(",\"idx\":")
            .integer(static_cast<long long>(at))
            .literal(",\"m\":[");
        for (int k = 0; k < 16; k++) {
            if (k != 0)
                product.literal(",");
            product.number(bones[at].world.m[k]);
        }
        product.literal("]}\n");
    }
    const std::string text = product.take();
    const std::string digest = sha256_of_text(text);
    const std::string part_path = TextBuilder().literal(path).literal(".part").take();
    {
        std::ofstream file(from_utf8(part_path), std::ios::binary | std::ios::trunc);
        if (!file) {
            out.problem = TextBuilder()
                              .literal("the bone exit ")
                              .literal(io::quote(path))
                              .literal(": the temporary file ")
                              .literal(io::quote(part_path))
                              .literal(" cannot be opened for writing - not one byte was written.")
                              .take();
            return out;
        }
        file.write(text.data(), static_cast<std::streamsize>(text.size()));
        file.close();
        if (!file) {
            std::error_code cleanup_error;
            std::filesystem::remove(from_utf8(part_path), cleanup_error);
            out.problem = TextBuilder()
                              .literal("the bone exit ")
                              .literal(io::quote(path))
                              .literal(": writing to disk failed (the temporary file ")
                              .literal(io::quote(part_path))
                              .literal(" has been deleted - NO half product is left).")
                              .take();
            return out;
        }
    }
    std::error_code fs_error;
    std::filesystem::rename(from_utf8(part_path), from_utf8(path), fs_error);
    if (fs_error) {
        std::error_code cleanup_error;
        std::filesystem::remove(from_utf8(part_path), cleanup_error);
        out.problem = TextBuilder()
                          .literal("the bone exit ")
                          .literal(io::quote(path))
                          .literal(": renaming the temporary file into the product failed: ")
                          .literal(fs_error.message())
                          .literal(" (the temporary file has been deleted - NO half product is left).")
                          .take();
        return out;
    }
    out.ok = true;
    out.frame = static_cast<int>(frame);
    out.bones = bones.size();
    out.bytes = text.size();
    out.sha256 = digest;
    return out;
}

//   One bone's seven cells: which bone it is, the translation and the rotation its key carries, the two bits that say
//   whether a gesture may move it at all, and why the frame answered nothing when it did not.
void write_pose_data(OperatorData data, const PoseReading &pose) {
    data.key("ok").truth(pose.ok);
    data.key("frame").integer(pose.frame);
    data.key("bone").integer(pose.bone);
    data.key("bone_name").text(pose.bone_name);
    data.key("translation").begin_array().number(pose.tx).number(pose.ty).number(pose.tz).end_array();
    data.key("rotation").begin_array().number(pose.rx).number(pose.ry).number(pose.rz).number(pose.rw).end_array();
    data.key("can_translate").truth(pose.can_translate);
    data.key("can_rotate").truth(pose.can_rotate);
    data.key("problem").text(pose.problem);
}

void write_morph_weight_data(OperatorData data, const MorphWeightReading &morph) {
    data.key("ok").truth(morph.ok);
    data.key("selected").truth(morph.selected);
    data.key("index").integer(morph.index);
    data.key("morph").text(morph.morph);
    data.key("frame").integer(morph.frame);
    data.key("weight").number(morph.weight);
    data.key("problem").text(morph.problem);
}

void write_camera_framing_data(OperatorData data, const CameraFramingReading &camera) {
    data.key("selected").truth(camera.selected);
    data.key("frame").integer(camera.frame);
    data.key("source").text(camera.source);
    data.key("look_at")
        .begin_array()
        .number(camera.look_at.x)
        .number(camera.look_at.y)
        .number(camera.look_at.z)
        .end_array();
    data.key("rotation")
        .begin_array()
        .number(camera.rotation.x)
        .number(camera.rotation.y)
        .number(camera.rotation.z)
        .number(camera.rotation.w)
        .end_array();
    data.key("distance").number(camera.distance);
    data.key("fov_degrees").number(camera.fov_degrees);
    data.key("perspective").truth(camera.perspective);
}

void write_ik_switch_cell_data(OperatorData data, const IkSwitchCellReading &ik) {
    data.key("selected").truth(ik.selected);
    data.key("chain").text(ik.chain);
    data.key("switch_bone").text(ik.switch_bone);
    data.key("frame").integer(ik.frame);
    data.key("driven").truth(ik.driven);
    data.key("switch_keys").begin_array();
    for (const FrameIndex key : ik.switch_keys)
        data.integer(static_cast<long long>(key));
    data.end_array();
    data.key("problem").text(ik.problem);
}

//   The external parent cell: the node it stands on, where that node hangs on at this frame, whether that target still
//   stands, the frames it is bound on, whether this frame carries a record of its own, and the models it could hang on
//   here.
void write_external_parent_cell_data(OperatorData data, const ExternalParentCellReading &cell) {
    data.key("selected").truth(cell.selected);
    data.key("model").text(cell.model);
    data.key("node").text(cell.node);
    data.key("frame").integer(cell.frame);
    data.key("bound").truth(cell.bound);
    data.key("target_model").text(cell.target_model);
    data.key("target_bone").text(cell.target_bone);
    data.key("alive").truth(cell.alive);
    data.key("has_record").truth(cell.has_record);
    data.key("bindings").begin_array();
    for (const FrameIndex frame : cell.bindings)
        data.integer(static_cast<long long>(frame));
    data.end_array();
    data.key("models").begin_array();
    for (const ExternalParentTargetModelReading &model : cell.models) {
        data.begin_object();
        data.key("model").text(model.model);
        data.key("label").text(model.label);
        data.key("ring").begin_array();
        for (const std::string &bone : model.ring)
            data.text(bone);
        data.end_array();
        data.end_object();
    }
    data.end_array();
    data.key("problem").text(cell.problem);
}

void write_properties_data(OperatorData data, const PropertiesReading &reading) {
    data.key("pose").begin_object();
    write_pose_data(data, reading.pose);
    data.end_object();
    data.key("computed_pose").begin_object();
    write_pose_data(data, reading.computed);
    data.end_object();
    data.key("morph").begin_object();
    write_morph_weight_data(data, reading.morph);
    data.end_object();
    data.key("camera").begin_object();
    write_camera_framing_data(data, reading.camera);
    data.end_object();
    data.key("ik").begin_object();
    write_ik_switch_cell_data(data, reading.ik);
    data.end_object();
    data.key("external_parent").begin_object();
    write_external_parent_cell_data(data, reading.external_parent);
    data.end_object();
}

void write_handle_family_data(OperatorData data, const values::GizmoHandleGeometry &family) {
    data.key("ok").truth(family.ok);
    data.key("error").text(family.error);
    data.key("mode").text(values::gizmo_handle_mode_name(family.mode));
    data.key("width").integer(family.width);
    data.key("height").integer(family.height);
    data.key("pivot_screen").begin_array().number(family.pivot_screen.x).number(family.pivot_screen.y).end_array();
    data.key("degenerate_count").integer(family.degenerate_count);
    data.key("candidates").begin_array();
    for (const values::GizmoHitCandidate &candidate : family.candidates) {
        data.begin_object();
        data.key("handle").text(candidate.name);
        data.key("screen_a").begin_array().number(candidate.screen_a.x).number(candidate.screen_a.y).end_array();
        data.key("screen_b").begin_array().number(candidate.screen_b.x).number(candidate.screen_b.y).end_array();
        data.key("radius").number(candidate.radius);
        data.key("constraint").text(values::gizmo_constraint_name(candidate.constraint));
        data.key("axis")
            .begin_array()
            .number(candidate.axis.x)
            .number(candidate.axis.y)
            .number(candidate.axis.z)
            .end_array();
        data.key("path").begin_array();
        for (const Vec2 p : candidate.path)
            data.begin_array().number(p.x).number(p.y).end_array();
        data.end_array();
        data.key("degenerate").truth(candidate.degenerate);
        data.end_object();
    }
    data.end_array();
}

//   The handles over the selection, the camera the viewport lays the frame out by, and the scene camera's own gizmo: the
//   three digests are the assembly's, the picking's and the scene camera's, and cameras_matched says whether the first
//   two are one camera.
void write_handles_data(OperatorData data, const HandlesReading &handles) {
    const values::GizmoHandleFamilyReading &reading = handles.reading;
    const ViewCameraReading &view = handles.view;
    const CameraGizmoReading &camera = handles.camera;
    data.key("selected").integer(reading.selected);
    data.key("can_translate").integer(reading.can_translate);
    data.key("can_rotate").integer(reading.can_rotate);
    data.key("families_drawn").integer(reading.families_drawn);
    data.key("translate_drawn").truth(reading.translate_drawn);
    data.key("rotate_drawn").truth(reading.rotate_drawn);
    data.key("translate").begin_object();
    write_handle_family_data(data, handles.translate);
    data.end_object();
    data.key("rotate").begin_object();
    write_handle_family_data(data, handles.rotate);
    data.end_object();
    data.key("editor_camera").truth(view.editor_camera);
    data.key("view_attached").truth(view.view_attached);
    data.key("view_frame").integer(view.frame);
    data.key("camera_source").text(view.camera_source);
    data.key("scene_camera_source").text(view.scene_camera_source);
    data.key("pivot").begin_array().number(view.pivot.x).number(view.pivot.y).number(view.pivot.z).end_array();
    data.key("yaw").number(view.yaw);
    data.key("pitch").number(view.pitch);
    data.key("distance").number(view.distance);
    data.key("assembly_camera_sha256").text(view.assembly_camera_sha256);
    data.key("picking_camera_sha256").text(view.picking_camera_sha256);
    data.key("view_scene_camera_sha256").text(view.scene_camera_sha256);
    data.key("cameras_matched").truth(view.cameras_matched);
    data.key("camera_gizmo_selected").truth(camera.selected);
    data.key("camera_gizmo_drawn").truth(camera.drawn);
    data.key("camera_gizmo_frame").integer(camera.frame);
    data.key("camera_gizmo_ok").truth(camera.ok);
    data.key("camera_gizmo_problem").text(camera.problem);
    data.key("dragging").truth(handles.feedback.dragging);
    data.key("feedback").begin_object();
    data.key("active").truth(handles.feedback.dragging);
    data.key("handle").text(values::gizmo_handle_name(handles.feedback.handle));
    data.key("space").text(handles.feedback.space == values::GizmoSpace::Local ? "local" : "world");
    data.key("constraint").text(values::gizmo_constraint_name(handles.feedback.constraint));
    data.key("fixed").truth(handles.feedback.fixed);
    data.key("moving").integer(handles.feedback.moving);
    data.key("precise").truth(handles.feedback.precise);
    data.key("snapping").truth(handles.feedback.snapping);
    data.key("snap_step").number(handles.feedback.snap_step);
    data.key("angle").number(handles.feedback.angle);
    data.key("displacement")
        .begin_array()
        .number(handles.feedback.displacement.x)
        .number(handles.feedback.displacement.y)
        .number(handles.feedback.displacement.z)
        .end_array();
    data.key("numeric").text(handles.feedback.numeric);
    data.key("problem").text(handles.feedback.problem);
    data.end_object();
    data.key("camera_gizmo_pixel").begin_array().number(camera.pixel.x).number(camera.pixel.y).end_array();
    data.key("camera_gizmo_radius").number(camera.radius);
    data.key("edit_digest").text(handles.edit_digest);
}

//   What rebuilding each model cost: the rows the evaluator wrote (its own product, kept as the text it is), the column
//   line of those rows, and the batch sums. The lines that come with the rows are the evaluator's words, so they land in
//   notes.
void write_model_usage_data(OperatorData data, const ModelUsageReading &usage, const std::vector<std::string> &notes) {
    data.key("model_usage_rows").text(usage.rows);
    data.key("columns").text(usage.columns);
    data.key("runtime_builds").integer(usage.runtime_builds);
    data.key("sampler_builds").integer(usage.sampler_builds);
    data.key("skins").integer(usage.skins);
    data.key("world_matrix_updates").integer(usage.world_matrix_updates);
    data.key("after_physics_world_matrix_updates").integer(usage.after_physics_world_matrix_updates);
    data.key("notes").begin_array();
    for (const std::string &note : notes)
        data.text(note);
    data.end_array();
}

//   The bones one frame wrote: the product on disk and the frame it holds.
void write_bones_data(OperatorData data, const BonesReading &bones) {
    data.key("outputs").begin_array().begin_object();
    data.key("role").text("jsonl");
    data.key("path").text(bones.path);
    data.key("bytes").integer(static_cast<long long>(bones.bytes));
    data.key("sha256").text(bones.sha256);
    data.end_object().end_array();
    data.key("frame").integer(bones.frame);
    data.key("bones").integer(static_cast<long long>(bones.bones));
    data.key("path").text(bones.path);
}

}

//   The IK switch cell the selection stands on: the chain whose goal is the selected bone, or the chain whose goal is
//   the selected controller. Both read the plan the structure view and ik_set_key read. The bone a generated chain's record
//   lives on is its wrist, which is not its goal, so selecting that wrist carries no cell - one fact, one place.
IkSwitchCellReading ik_switch_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    IkSwitchCellReading out;
    out.frame = static_cast<int>(frame);
    if (edit.models() == 0) {
        out.problem = "this scene holds no model - an IK switch is one chain's record on one bone of a model, so there"
                      " is nothing here to drive";
        return out;
    }
    const std::size_t model = current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const MotionValue *motion = edit.motion_of(model);
    if (asset == nullptr || motion == nullptr) {
        out.problem = "the model this session stands on names no file this session parsed, so there is no chain to read"
                      " a switch off";
        return out;
    }
    const BoneIndex bone = view.selection().main_bone();
    const bool a_bone_stands = bone >= 0 && static_cast<std::size_t>(bone) < asset->skeleton.bones.size();
    if (!a_bone_stands && view.selection().controller.empty()) {
        out.problem = "no bone selected (click a bone in the viewport, or a bone row in the structure view)";
        return out;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr) {
        out.problem =
            TextBuilder().literal("this model's own IK cannot be read as chains: ").literal(planned.problem).take();
        return out;
    }
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    const IkChain *chain = chain_of_the_switch_cell(view, *asset, chains);
    if (chain == nullptr)
        return out;
    out.selected = true;
    out.chain = ik_chain_token(chains, *chain);
    out.switch_bone = chain->switch_bone;
    out.driven = read_ik_switch(*asset, *motion, chain->switch_bone, frame).enabled;
    if (const IkTrackValue *switches = ik_track_named(*motion, chain->switch_bone)) {
        switches->keyframes.for_each([&out](const IkKeyframe &key) {
            if (out.switch_keys.empty() || out.switch_keys.back() != key.frame)
                out.switch_keys.push_back(key.frame);
        });
    }
    return out;
}

Answer properties_of_selection(const op::properties &, ReportTo<PropertiesReport> output, const EditData &edit,
                               const session::View &view, const session::EditStack &) {
    bind_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    PropertiesReading reading;
    reading.pose = pose_of_the_selection(edit, view, frame, true);
    reading.computed = pose_of_the_selection(edit, view, frame, false);
    reading.morph = morph_weight_of(edit, view, frame);
    reading.camera = camera_framing_of(edit, view, frame);
    reading.ik = ik_switch_of(edit, view, frame);
    //   The external parent cell stands on the selected node: a bone of this model, or the controller the model's own
    //   chain plan names. Which node that is, is the selection's answer; where it hangs on is the track's, read in one
    //   place - the same one the write refuses from.
    const std::size_t model = current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const BoneIndex bone = view.selection().main_bone();
    std::string node;
    if (asset != nullptr && bone >= 0 && static_cast<std::size_t>(bone) < asset->skeleton.bones.size())
        node = asset->skeleton.bones[static_cast<std::size_t>(bone)].name;
    else
        node = view.selection().controller;
    reading.external_parent = external_parent_cell_of(edit, model, node, frame);
    output(PropertiesReport{reading});
    return Answer();
}

//   The pixel pair this reading lays its handles out on is the pair the call itself names: the canvas belongs to the
//   front end that asked, and this layer reaches no widget.
Answer handles_over_selection(const op::_handles &params, ReportTo<HandlesReport> output, const EditData &edit,
                              const session::View &view, const session::EditStack &) {
    Answer answer;
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "_handles", &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    bind_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    output(HandlesReport{handles_of(edit, view, frame, site)});
    return answer;
}

Answer cost_of_each_model(const op::_model_usage &, ReportTo<ModelUsageReport> output, const EditData &edit,
                          const session::View &view, const session::EditStack &) {
    bind_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    std::vector<std::string> notes;
    ModelUsageReading usage = model_usage_of(edit, view, frame, &notes);
    output(ModelUsageReport{std::move(usage), std::move(notes)});
    return Answer();
}

Answer bones_of_one_frame(const op::dump_bones &params, ReportTo<BonesReport> output, const EditData &edit,
                          const session::View &view, const session::EditStack &) {
    Answer answer;
    bind_assets(edit);
    const BonesReading reading =
        bones_of(edit, view, std::string{*params.output}, std::string{params.model.value_or(std::string_view{})},
                 std::string{params.format.value_or(std::string_view{})});
    if (!reading.ok) {
        answer.refuse(TextBuilder().literal("dump_bones: ").literal(reading.problem));
        return answer;
    }
    output(BonesReport{reading});
    return answer;
}

void PropertiesReport::write(OperatorData data) const { write_properties_data(data, reading); }

void HandlesReport::write(OperatorData data) const { write_handles_data(data, handles); }

void ModelUsageReport::write(OperatorData data) const { write_model_usage_data(data, usage, notes); }

void BonesReport::write(OperatorData data) const { write_bones_data(data, bones); }

std::string dump_bones_format_help() {
    return TextBuilder()
        .literal(kTheOneShapeTheBoneExitWrites)
        .literal(", the one shape this entry writes; any other value is refused by name")
        .take();
}

std::vector<std::string> dump_bones_format_choices() { return {kTheOneShapeTheBoneExitWrites}; }

MMDM_BIND(
    properties, properties_of_selection, nullptr, declare_report<Report>,
    "the numbers the properties panel shows for the selection at this frame, read now: the seven cells of the selected"
    " bone (as they stand, and only if this frame has been computed) or of the selected controller (the value its own"
    " key holds at this frame, with the gesture candidate over it), the selected morph's weight, the scene camera's"
    " framing, the IK switch cell the selection stands on (the one chain whose goal that bone or that controller is,"
    " whether this frame drives it, and the frames that carry that chain's record, which lives on the switch bone even"
    " when the cell does not), and the external parent cell the selection stands on (where that node hangs on at this"
    " frame, whether that target still stands, the frames its own track carries records on, and the other models of"
    " this scene it could hang on). Reading them assembles nothing: a frame that has not been computed says so instead")

MMDM_BIND(
    _handles, handles_over_selection, nullptr, declare_report<Report>,
    "the handles drawn over the selection at this frame, read now: which families are drawn, the screen-space geometry"
    " of each family (its pivot, every candidate's two points and radius, and whether it is degenerate), the camera"
    " gizmo drawn over the scene camera, and the camera this viewport lays the frame out by. It reads the pixel pair"
    " the call itself names (the window reads it off its own viewport widget, a script declares its own), and writes"
    " nothing")

MMDM_BIND(
    _model_usage, cost_of_each_model, nullptr, declare_report<Report>,
    "what rebuilding each model of this scene cost so far, read now: the state it was built with and the sampler bound"
    " to its motion, one row per model in scene order, with the two batch sums of those rows. The rows are the"
    " evaluator's own account, and the skin path's count is not one of them")

MMDM_BIND(
    dump_bones, bones_of_one_frame, nullptr, declare_report<Report>,
    "write the bones of the frame this session stands on, computed by this layer's own evaluator: one JSON object per"
    " bone, carrying that bone's world matrix. It writes the product and nothing else")

}
}
