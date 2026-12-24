module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/camera.h"
#include "core/path_text.h"
#include "report/manifest.h"
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>
#include <vector>
#include <algorithm>
#include "io/data_sink_declaring.h"
#include <array>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.cpu_render;
import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

//   The bones the frame's picture is drawn from: the store's own evaluation of that frame, which is asked for at the
//   export rule's world - walked from the start frame with the pre-roll on - whatever the view's preview cell says. A
//   picture that changed with the road the world happened to arrive by is not the value's picture, and this is the one
//   cell that can make it one. No bone is evaluated here.
const std::vector<ModelEvaluation> &pose_picture_stands_on(const EditData &edit, const session::View &view,
                                                           FrameIndex frame) {
    const session::View export_rule = session::write_preview(view, session::kPreviewExport);
    world_stands_on_frame(edit, export_rule, frame);
    return derived_store().pose_at(edit, export_rule, frame);
}

void write_pick_data(OperatorData data, bool hit, std::string_view model, std::string_view shape,
                     const std::optional<int> &bone, const std::optional<std::string> &bone_name,
                     const std::optional<std::string> &controller) {
    const OperatorData root = data.nullable(hit);
    root.begin_object();
    root.key("model").text(model);
    root.key("shape").text(shape);
    root.key("bone").nullable(bone.has_value()).integer(bone.value_or(-1));
    root.key("bone_name").nullable(bone_name.has_value()).text(bone_name.value_or(std::string()));
    root.key("controller").nullable(controller.has_value()).text(controller.value_or(std::string()));
    root.end_object();
}

void declare_pick_data(io::DataSink &sink) {
    write_pick_data(OperatorData(sink), false, std::string_view{}, std::string_view{}, std::nullopt, std::nullopt,
                    std::nullopt);
}

//   The pixel one bone stands on: which bone of which model, the frame, the pair of pixels it was laid out on and the
//   world position it was drawn at.
void write_pixel_of_data(OperatorData &data, const BonePixel &where) {
    data.key("model").text(where.model_cell);
    data.key("bone").integer(where.bone);
    data.key("bone_name").text(where.bone_name);
    data.key("frame").integer(where.frame);
    data.key("size").text(TextBuilder().integer(where.width).literal("x").integer(where.height).take());
    data.key("pixel_x").number(where.pixel_x);
    data.key("pixel_y").number(where.pixel_y);
    data.key("world").begin_array();
    data.number(where.world.x);
    data.number(where.world.y);
    data.number(where.world.z);
    data.end_array();
}

//   The candidate the decision came out of: the same bone (or the same controller) and a marker the pixel is inside,
//   which is the only row decide_pick_core can have taken.
const session::PickCandidate *candidate_that_won(const session::PickResult &pick) {
    for (const session::PickCandidate &candidate : pick.candidates) {
        if (!candidate.pickable || !candidate.inside)
            continue;
        if (candidate.bone == pick.decision.bone && candidate.controller == pick.decision.controller)
            return &candidate;
    }
    return nullptr;
}

//   The path is a cell of the call, so it is judged before the implementation runs. The device is not: whether this
//   build carries that renderer is the renderer table's answer, and that is asked of the table itself.
std::string frame_call_names(const op::render_frame &params) {
    if (params.output->empty())
        return TextBuilder()
            .literal(name_of(params.operator_id))
            .literal(": refusing: it has to name output: a picture that is written nowhere is not a picture;"
                     " nothing was drawn")
            .take();
    return {};
}

//   The device this call names: without one this run draws with the renderer the view holds. A name is not checked
//   here - the table below is the one place that answers whether this build carries it.
std::string device_this_call_names(const op::render_frame &params, const session::View &view) {
    const std::string named{params.device.value_or(std::string_view{})};
    return named.empty() ? view.render_device() : named;
}

//   The batch this picture is drawn from: the same assembly the viewport draws, so both renderers get one geometry, one
//   material section and one overlay fact set, and neither of them is built a second time here.
std::string batch_of_this_picture(OperatorId op, const EditData &edit, const session::View &view, int width, int height,
                                  session::ViewportScene *scene) {
    session::SessionSceneRequest request;
    request.width = width;
    request.height = height;
    //   渲染帧那一条永远点名那个世界的走法：同一份值同一帧画出同一批字节。
    request.world_start = values::WorldStartPoint::StartFrame;
    request.overlay = view.overlay();
    const std::size_t selected = index_of_model(edit, view.selection().model_identity);
    request.selected_model = selected < edit.models() ? selected : 0;
    view.selection().bones.for_each([&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
    request.selected_controller = view.selection().controller;
    request.main_bone = view.selection().main_bone();
    request.camera_selected = view.selection().on_scene_camera;
    *scene = session::assemble_viewport_scene(request, edit, view);
    if (!scene->ok)
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: the batch this picture is drawn from was not assembled: ")
            .literal(scene->error)
            .take();
    return {};
}

//   The request the renderer table's entry is handed: both halves of every instance are borrowed from that batch, and
//   the texture tables outlive the draw because a renderer reads them through a pointer.
cpu_render::RenderRequest request_of(const session::ViewportScene &scene, int width, int height,
                                     const cpu_render::DisplayOptions &display,
                                     std::vector<std::vector<const char *>> *texture_tables) {
    cpu_render::RenderRequest request;
    request.width = width;
    request.height = height;
    request.view = scene.matrices.view;
    request.projection = scene.matrices.projection;
    request.eye = scene.camera.eye;
    request.display = display;
    request.bone_overlay = &scene.bone_overlay;
    texture_tables->clear();
    texture_tables->resize(scene.instances.size());
    request.instances.reserve(scene.instances.size());
    for (std::size_t at = 0; at < scene.instances.size(); at++) {
        const session::ViewportInstanceData &given = scene.instances[at];
        const session::AssetGeometry *geometry = given.still.geometry.get();
        cpu_render::RenderInstanceView instance;
        instance.vertices = given.still.vertices.data();
        instance.vertex_count = given.still.vertices.size() / cpu_render::kViewportVertexFloats;
        instance.skin_attributes =
            geometry != nullptr && !geometry->still.attributes.empty() ? geometry->still.attributes.data() : nullptr;
        instance.morph_hits =
            geometry != nullptr && !geometry->still.morph_hits.empty() ? geometry->still.morph_hits.data() : nullptr;
        instance.morph_hit_count = geometry != nullptr ? geometry->still.morph_hit_count() : 0;
        instance.bone_matrices = given.beat.bone_matrices.empty() ? nullptr : given.beat.bone_matrices.data();
        instance.bone_count = given.beat.bone_matrices.empty() ? 0 : given.beat.bone_matrices.size() - 1;
        instance.morph_weights = given.beat.morph_weights.empty() ? nullptr : given.beat.morph_weights.data();
        instance.morph_weight_count = given.beat.morph_weights.size();
        instance.material_values = given.beat.material_values.empty() ? nullptr : given.beat.material_values.data();
        instance.material_value_count = given.beat.material_values.size();
        instance.bone_stream_version = given.beat.version.c_str();
        instance.indices = given.still.indices.data();
        instance.index_count = given.still.indices.size();
        instance.materials = given.still.materials.data();
        instance.material_count = given.still.materials.size();
        instance.asset_geometry_id = geometry != nullptr ? geometry->id : 0;
        for (const std::string &texture : given.textures)
            (*texture_tables)[at].push_back(texture.c_str());
        instance.textures = (*texture_tables)[at].data();
        instance.texture_count = (*texture_tables)[at].size();
        instance.model_path = given.model_path.c_str();
        request.instances.push_back(instance);
    }
    return request;
}

struct RenderedPartColour {
    long long group = 0;
    std::string material;
    long long red = 0;
    long long green = 0;
    long long blue = 0;
};

//   The table a part-coloured picture is drawn by, one row per material segment of the batch in the order the renderer
//   draws them. The colour comes out of the one palette the shader reads too, so a patch and the row naming it cannot be
//   coloured from two places, and a segment index is all it takes to move a colour to another group.
std::vector<RenderedPartColour> part_colours_of(const session::ViewportScene &scene) {
    std::vector<RenderedPartColour> rows;
    for (const session::ViewportInstanceData &instance : scene.instances) {
        const std::size_t segments = instance.still.materials.size();
        for (std::size_t slot = 0; slot < segments; slot++) {
            RenderedPartColour row;
            row.group = static_cast<long long>(slot);
            row.material = instance.still.materials[slot].name;
            const cpu_render::PartColour colour = cpu_render::part_colour_of(slot);
            row.red = colour.red;
            row.green = colour.green;
            row.blue = colour.blue;
            rows.push_back(row);
        }
    }
    return rows;
}

void write_rendered_frame_data(OperatorData data, std::string_view path, long long bytes, std::string_view sha256,
                               long long width, long long height,
                               const std::optional<std::vector<RenderedPartColour>> &part_colours,
                               const std::vector<std::string> &notes) {
    data.key("path").text(path);
    data.key("bytes").integer(bytes);
    data.key("sha256").text(sha256);
    data.key("width").integer(width);
    data.key("height").integer(height);
    const OperatorData colour_data = data.key("part_colours").nullable(part_colours.has_value());
    colour_data.begin_array();
    const std::vector<RenderedPartColour> none;
    const std::vector<RenderedPartColour> &rows = part_colours ? *part_colours : none;
    for (const RenderedPartColour &row : colour_data.each(rows)) {
        colour_data.begin_object();
        colour_data.key("group").integer(row.group);
        colour_data.key("material").text(row.material);
        colour_data.key("colour").begin_object();
        colour_data.key("red").integer(row.red);
        colour_data.key("green").integer(row.green);
        colour_data.key("blue").integer(row.blue);
        colour_data.end_object();
        colour_data.end_object();
    }
    colour_data.end_array();
    data.key("notes").begin_array();
    for (const std::string &note : data.each(notes))
        data.text(note);
    data.end_array();
}

void declare_rendered_frame_data(io::DataSink &sink) {
    write_rendered_frame_data(OperatorData(sink), std::string_view{}, 0, std::string_view{}, 0, 0, std::nullopt,
                              std::vector<std::string>{});
}

Verdict pick_under_a_pixel(const op::pick &params, OperatorData data, const EditData &edit, const session::View &view,
                           const session::EditStack &) {
    const OperatorId op = params.operator_id;
    Verdict answer;
    std::string no_canvas;
    const ViewportSite canvas = canvas_a_call_names(params, &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const int width = canvas.width;
    const int height = canvas.height;
    const double x = *params.x;
    const double y = *params.y;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, static_cast<bool>(params.model), params.model.value_or(std::string_view{}),
                            &model, &refusal)) {
        answer.refuse(
            TextBuilder().literal(name_of(op)).literal(": refusing: ").literal(refusal).literal("; nothing was read"));
        return answer;
    }
    const std::string model_name = model_identity_cell(edit, model);
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const MotionValue *motion = edit.motion_of(model);
    if (asset == nullptr || motion == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the model this call names (")
                          .literal(model_name)
                          .literal(") names no file this session parsed, so there is no skeleton a pixel could be put"
                                   " under; nothing was read"));
        return answer;
    }
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const std::vector<ModelEvaluation> &poses = pose_picture_stands_on(edit, view, frame);
    if (model >= poses.size() || poses[model].bones.size() != asset->skeleton.bones.size()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the pose this frame answers does not line up with the skeleton of ")
                          .literal(model_cell(edit, asset, model))
                          .literal(" (")
                          .integer(static_cast<long long>(model < poses.size() ? poses[model].bones.size() : 0))
                          .literal(" bone(s) against ")
                          .integer(static_cast<long long>(asset->skeleton.bones.size()))
                          .literal("): a misaligned pose is worse than no pick at all; nothing was read"));
        return answer;
    }
    const values::SceneCamera camera = camera_viewport_looks_through(edit, view, frame);
    //   A candidate pose names its model by the number the edit data gives it, so the pick is asked by that number.
    const Model *held = edit.model_at(model);
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    const HangingWorld hanging = machine == nullptr ? HangingWorld{} : HangingWorld::of(poses, *machine, model);
    const session::PickResult pick = session::pick_bone(
        held == nullptr ? 0 : held->model_identity(), *asset, *motion, planned_controllers_of(*asset), poses[model],
        camera.camera, width, height, static_cast<float>(x), static_cast<float>(y), frame, view.candidate(),
        machine == nullptr ? nullptr : &hanging);
    if (!pick.ok) {
        answer.refuse(TextBuilder().literal(name_of(op)).literal(": refusing: ").literal(pick.error));
        return answer;
    }
    //   The camera gizmo's gaze dot is judged first, as the gizmo's own press judges it: it is drawn over the frame and
    //   a pixel it holds is the camera's and not a bone's.
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    const session::CameraGazePick gaze = session::pick_camera_gaze(camera.camera, scene.camera.look_at, width, height,
                                                                   static_cast<float>(x), static_cast<float>(y));
    const bool gizmo_is_drawn = values::camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    bool hit = false;
    std::string shape;
    std::optional<int> bone;
    std::optional<std::string> bone_name;
    std::optional<std::string> controller;
    if (gaze.inside && gizmo_is_drawn) {
        hit = true;
        shape = "gaze-dot";
    } else if (const session::PickCandidate *won = candidate_that_won(pick); won != nullptr) {
        hit = true;
        shape = values::marker_shape_name(won->shape);
        if (won->controller.empty()) {
            if (won->bone >= 0)
                bone = won->bone;
            if (!won->name.empty())
                bone_name = won->name;
        } else {
            controller = won->controller;
        }
    }
    write_pick_data(data, hit, model_name, shape, bone, bone_name, controller);
    return answer;
}

Verdict frame_drawn_to_a_file(const op::render_frame &params, OperatorData data, const EditData &edit,
                              const session::View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    Verdict answer;
    install_cpu_renderer_once();
    const std::string path{*params.output};
    const std::string device = device_this_call_names(params, view);
    //   表里没有那一格就是具名拒绝：这一版没有它，就说没有它，不悄悄退回 cpu。
    const cpu_render::RendererRegistry &table = cpu_render::RendererRegistry::instance();
    if (const std::string why = table.why_not_available(device); !why.empty()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(" cannot draw with '")
                          .literal(device)
                          .literal("': ")
                          .literal(why)
                          .literal("; nothing was done"));
        return answer;
    }
    const cpu_render::Renderer *renderer = table.find(device);
    //   染色是这一次调用的选择，而画不画得出它由渲染器自己说：问名字就会在加第三个渲染器时悄悄撒谎。
    const bool coloured = params.part_colours.value_or(false);
    if (coloured && !renderer->draws_part_colours) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: this renderer ('")
                          .literal(device)
                          .literal("') draws no part colours: part_colours is one cell only the gpu renderer reads,"
                                   " while the cpu raster paints every material in one neutral grey, so a picture drawn"
                                   " here would show no group at all; nothing was drawn"));
        return answer;
    }
    std::string no_canvas;
    const ViewportSite canvas = canvas_a_call_names(params, &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const int width = canvas.width;
    const int height = canvas.height;
    if (width > values::kMaxScreenshotSide || height > values::kMaxScreenshotSide) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: no side of a picture is longer than ")
                          .integer(values::kMaxScreenshotSide)
                          .literal(" pixels, and this call stands on ")
                          .integer(width)
                          .literal("x")
                          .integer(height)
                          .literal("; nothing was drawn"));
        return answer;
    }
    session::ViewportScene scene;
    if (const std::string why = batch_of_this_picture(op, edit, view, width, height, &scene); !why.empty()) {
        answer.refuse(why);
        return answer;
    }
    std::vector<std::vector<const char *>> texture_tables;
    cpu_render::RenderRequest request = request_of(scene, width, height, view.display(), &texture_tables);
    request.part_colours = coloured;
    std::optional<std::vector<RenderedPartColour>> part_colours;
    if (coloured)
        part_colours = part_colours_of(scene);
    const cpu_render::RenderImage image = renderer->render(request);
    if (!image.ok) {
        TextBuilder why;
        why.literal(name_of(op)).literal(": refusing: the picture was not drawn:");
        if (image.problem.empty())
            why.literal(" the renderer drew nothing");
        else
            why.literal(image.problem);
        answer.refuse(why);
        return answer;
    }
    std::string problem;
    if (!cpu_render::write_png_rgb8(path, image.width, image.height, image.rgba8, &problem)) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the picture was drawn and not written:")
                          .literal(problem)
                          .literal("; nothing was written to disk"));
        return answer;
    }
    std::error_code error;
    const std::uintmax_t bytes = std::filesystem::file_size(from_utf8(path), error);
    const std::string sha256 = sha256_file(path, &problem);
    if (error || sha256.empty()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the picture on disk cannot be read back ('")
                          .literal(path)
                          .literal("': ")
                          .literal(error ? error.message() : problem)
                          .literal(")"));
        return answer;
    }
    write_rendered_frame_data(data, path, static_cast<long long>(bytes), sha256, image.width, image.height,
                              part_colours, image.log);
    return answer;
}

//   Where one bone of the model this session stands on lands in the canvas this call names, at the frame the session
//   stands on. The canvas belongs to the caller - the window's own viewport widget, a script's own declaration - so a
//   call that names none is refused instead of being handed one nobody asked for.
Verdict pixel_one_bone_stands_on(const op::_pixel_of &params, OperatorData data, const EditData &edit,
                                 const session::View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    Verdict answer;
    const int bone = static_cast<int>(*params.bone);
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const BonePixel where = pixel_of_a_bone(edit, view, site, bone);
    if (!where.ok) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: ")
                          .literal(where.refusal)
                          .literal("; nothing was read"));
        return answer;
    }
    write_pixel_of_data(data, where);
    return answer;
}

}

const char *width_parameter_summary() {
    return "the width of the canvas this call stands on, in the viewport's own logical pixels (the pair the pointer's"
           " coordinates are written in)";
}

const char *height_parameter_summary() {
    return "the height of the canvas this call stands on, in the viewport's own logical pixels (the pair the pointer's"
           " coordinates are written in)";
}

//   cpu 那一格是渲染器库自带的：有 render_frame 的版本就有它。界面层那一版在调这里之前把自己那几格装进表里，
//   于是"这一版画得出什么"在参数那一格与绘制那一步是同一个答案。
void install_cpu_renderer_once() {
    for (const cpu_render::Renderer &renderer : cpu_render::cpu_renderers())
        (void)cpu_render::RendererRegistry::instance().add(renderer);
}

std::vector<std::string> render_frame_device_choices() {
    install_cpu_renderer_once();
    return cpu_render::RendererRegistry::instance().names();
}

MMDM_BIND(pick, pick_under_a_pixel, nullptr, declare_pick_data,
          "what one viewport pixel has under it: the model, the marker shape and the bone or controller it belongs "
          "to, or None when no marker holds that pixel. It picks only the markers the overlay draws; the scene "
          "camera's gaze dot is answered as shape gaze-dot")

MMDM_BIND(render_frame, frame_drawn_to_a_file, frame_call_names, declare_rendered_frame_data,
          "draw the frame this session stands on into a PNG: the camera is the one the view looks through, the "
          "display switches are the ones the view holds, and nothing moves; the answer names the file it wrote, its "
          "size and digest and dimensions, any renderer warnings, and the part colour table when part_colours is "
          "asked for. The same value at the same frame draws the same bytes")

void declare_pixel_of_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_pixel_of_data(data, BonePixel{});
}

MMDM_BIND(_pixel_of, pixel_one_bone_stands_on, nullptr, declare_pixel_of_data,
          "the pixel one bone stands on in this view at the frame the session stands on")

BonePixel pixel_of_a_bone(const EditData &edit, const session::View &view, ViewportSite site, int bone) {
    BonePixel out;
    out.width = site.width;
    out.height = site.height;
    out.bone = bone;
    if (site.width <= 0 || site.height <= 0) {
        out.refusal = TextBuilder()
                          .literal("the pixels this call stands on are ")
                          .integer(site.width)
                          .literal("x")
                          .integer(site.height)
                          .literal(" (a viewport of no pixels puts no bone on a pixel)")
                          .take();
        return out;
    }
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present) {
        out.refusal = TextBuilder()
                          .literal("nobody named a model and this scene has no current model (it holds ")
                          .integer(static_cast<long long>(edit.models()))
                          .literal(" model instance(s)), so no bone of this scene stands on a pixel")
                          .take();
        return out;
    }
    bind_assets(edit);
    out.model = static_cast<int>(standing.index);
    out.model_cell = model_cell(edit, asset_of(edit, standing.index), standing.index);
    const ModelAsset *asset = asset_of(edit, standing.index);
    const MotionValue *motion = edit.motion_of(standing.index);
    if (asset == nullptr || motion == nullptr) {
        out.refusal = TextBuilder()
                          .literal("the model this session stands on (")
                          .literal(out.model_cell)
                          .literal(") names no file this run parsed, so it holds no skeleton and no bone of it stands"
                                   " on a pixel")
                          .take();
        return out;
    }
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset->skeleton.bones.size()) {
        out.refusal = TextBuilder()
                          .literal("no bone of ")
                          .literal(out.model_cell)
                          .literal(" carries the index ")
                          .integer(bone)
                          .literal(" (its skeleton holds ")
                          .integer(static_cast<long long>(asset->skeleton.bones.size()))
                          .literal(" bone(s))")
                          .take();
        return out;
    }
    out.bone_name = asset->skeleton.bones[static_cast<std::size_t>(bone)].name;
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    out.frame = static_cast<int>(frame);
    const std::vector<ModelEvaluation> &poses = pose_picture_stands_on(edit, view, frame);
    if (standing.index >= poses.size() || poses[standing.index].bones.size() != asset->skeleton.bones.size()) {
        out.refusal =
            TextBuilder()
                .literal("the pose this frame answers does not line up with the skeleton of ")
                .literal(out.model_cell)
                .literal(" (")
                .integer(static_cast<long long>(standing.index < poses.size() ? poses[standing.index].bones.size() : 0))
                .literal(" bone(s) against ")
                .integer(static_cast<long long>(asset->skeleton.bones.size()))
                .literal(")")
                .take();
        return out;
    }
    const values::SceneCamera camera = camera_viewport_looks_through(edit, view, frame);
    const Model *held = edit.model_at(standing.index);
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    const HangingWorld hanging =
        machine == nullptr ? HangingWorld{} : HangingWorld::of(poses, *machine, standing.index);
    const session::PickResult pick = session::pick_bone(
        held == nullptr ? 0 : held->model_identity(), *asset, *motion, planned_controllers_of(*asset),
        poses[standing.index], camera.camera, site.width, site.height, static_cast<float>(site.width) / 2.0f,
        static_cast<float>(site.height) / 2.0f, frame, view.candidate(), machine == nullptr ? nullptr : &hanging);
    if (!pick.ok) {
        out.refusal = pick.error;
        return out;
    }
    if (static_cast<std::size_t>(bone) >= pick.candidates.size()) {
        out.refusal =
            TextBuilder().literal("the pick of this frame answered no candidate for bone ").integer(bone).take();
        return out;
    }
    const session::PickCandidate &candidate = pick.candidates[static_cast<std::size_t>(bone)];
    out.world = candidate.joint;
    out.pixel_x = candidate.marker_center.x;
    out.pixel_y = candidate.marker_center.y;
    out.ok = true;
    return out;
}
}
}
