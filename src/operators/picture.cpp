#include "operators/picture.h"

#include "core/camera.h"
#include "core/path_text.h"
#include "cpu_render/part_colours.h"
#include "cpu_render/png_writer.h"
#include "cpu_render/renderer_registry.h"
#include "cpu_render/vertex_format.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "eval/skeleton_evaluator.h"
#include "report/manifest.h"
#include "session/bone_overlay.h"
#include "operators/screenshot_limits.h"
#include "operators/text_lists.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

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

//   What one pick answers: the pixel it was asked about, the model it is about, and the handle that pixel is under - or
//   that nothing is. The depth is the camera-space depth of the marker that won, read off the winning candidate, so the
//   number this answer prints is the number the choice was made on.
struct PickReading {
    int frame = -1;
    int width = 0;
    int height = 0;
    double x = 0.0;
    double y = 0.0;
    int model = -1;
    std::string model_identity;
    std::string model_name;
    std::string camera_source;
    bool hit = false;
    std::string handle;
    std::string shape;
    int bone = -1;
    std::string bone_name;
    std::string controller;
    double t = -1.0;
    double depth = 0.0;
    double pixel_distance = 0.0;
    double marker_reach = 0.0;
    std::size_t candidates = 0;
    std::size_t hits = 0;
    std::string problem;
};

//   What one pick read: the pixel it was asked about, the model it is about, the handle that pixel is under (or that
//   nothing is) and the candidate that decided it. The depth of a pick that hit is the camera-space depth of the marker
//   that won, read off the winning candidate, and the parameter along the handle is the one the choice was made on.
void write_pick_data(OperatorData data, const PickReading &reading) {
    data.key("frame").integer(reading.frame);
    data.key("pixel").begin_object().key("x").number(reading.x).key("y").number(reading.y).end_object();
    data.key("viewport")
        .begin_object()
        .key("width")
        .integer(reading.width)
        .key("height")
        .integer(reading.height)
        .end_object();
    data.key("model_index").integer(reading.model);
    data.key("model_identity").text(reading.model_identity);
    data.key("model_name").text(reading.model_name);
    data.key("hit").truth(reading.hit);
    data.key("handle").text(reading.handle);
    data.key("shape").text(reading.shape);
    data.key("bone").integer(reading.bone);
    data.key("bone_name").text(reading.bone_name);
    data.key("controller").text(reading.controller);
    data.key("t");
    if (reading.t >= 0.0)
        data.number(reading.t);
    else
        data.null();
    data.key("depth").number(reading.depth);
    data.key("pixel_distance").number(reading.pixel_distance);
    data.key("marker_reach").number(reading.marker_reach);
    data.key("candidates").integer(static_cast<long long>(reading.candidates));
    data.key("hits").integer(static_cast<long long>(reading.hits));
    data.key("camera_source").text(reading.camera_source);
    data.key("problem").text(reading.problem);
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
std::string frame_call_names(const Params &params) {
    if (param_text(params, "output").empty())
        return "render_frame: refusing: it has to name --output: a picture that is written nowhere is not a picture;"
               " nothing was drawn";
    return {};
}

//   The device this call names: without one this run draws with the renderer the view holds. A name is not checked
//   here - the table below is the one place that answers whether this build carries it.
std::string device_this_call_names(const Params &params, const session::View &view) {
    const std::string named{param_text(params, "device")};
    return named.empty() ? view.render_device() : named;
}

//   The names that may be written in a call's device cell: the renderer table this build carries, in the order a caller
//   may name them. A build that links no graphics layer has no gpu cell, so its device cell declares one value less.
std::string renderers_this_build_carries() {
    TextBuilder names;
    write_joined(names, cpu_render::RendererRegistry::instance().names(), ",");
    return names.take();
}

//   The batch this picture is drawn from: the same assembly the viewport draws, so both renderers get one geometry, one
//   material section and one overlay fact set, and neither of them is built a second time here.
std::string batch_of_this_picture(const EditData &edit, const session::View &view, int width, int height,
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
            .literal("render_frame: refusing: the batch this picture is drawn from was not assembled: ")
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

//   One row of the colours a part-coloured picture is drawn in: the vertex-side group a material segment stands for, the
//   name the asset gives that material, and the colour the picture paints it with.
struct PartColourRow {
    long long group = 0;
    std::string material;
    cpu_render::PartColour colour;
};

//   The table a part-coloured picture is drawn by, one row per material segment of the batch in the order the renderer
//   draws them. The colour comes out of the one palette the shader reads too, so a patch and the row naming it cannot be
//   coloured from two places, and a segment index is all it takes to move a colour to another group.
std::vector<PartColourRow> part_colours_of(const session::ViewportScene &scene) {
    std::vector<PartColourRow> rows;
    for (const session::ViewportInstanceData &instance : scene.instances) {
        const std::size_t segments = instance.still.materials.size();
        for (std::size_t slot = 0; slot < segments; slot++) {
            PartColourRow row;
            row.group = static_cast<long long>(slot);
            row.material = instance.still.materials[slot].name;
            row.colour = cpu_render::part_colour_of(slot);
            rows.push_back(row);
        }
    }
    return rows;
}

//   What one drawn frame left: the file on disk, the pixels it holds, the frame and the batch it was drawn from, which
//   renderer drew it and what that run built, and the colour table when this call asked for one (nothing at all when it
//   did not, because a picture drawn without it has no group to name). The lines the renderer itself says go to notes,
//   because they are its words and not this value's numbers.
void write_rendered_frame_data(OperatorData data, const session::ViewportScene &scene,
                               const cpu_render::RenderRequest &request, const cpu_render::RenderImage &image,
                               const cpu_render::Renderer &renderer, const std::string &path, std::uintmax_t bytes,
                               const std::string &sha256, const std::vector<PartColourRow> *part_colours) {
    const cpu_render::RenderFacts &facts = image.facts;
    data.key("outputs").begin_array().begin_object();
    data.key("role").text("png");
    data.key("path").text(path);
    data.key("bytes").integer(static_cast<long long>(bytes));
    data.key("sha256").text(sha256);
    data.end_object().end_array();
    data.key("width").integer(image.width);
    data.key("height").integer(image.height);
    data.key("frame").integer(scene.frame);
    data.key("models").integer(static_cast<long long>(request.instances.size()));
    data.key("camera").text(scene.camera_source);
    data.key("renderer").text(renderer.name);
    data.key("backend").text(image.backend.empty() ? renderer.backend : image.backend);
    data.key("adapter").text(image.adapter.empty() ? renderer.adapter : image.adapter);
    data.key("devices").integer(static_cast<long long>(facts.devices));
    data.key("targets").integer(static_cast<long long>(facts.targets));
    data.key("pipelines").integer(static_cast<long long>(facts.pipelines));
    data.key("static_geometry_uploads").integer(static_cast<long long>(facts.static_geometry_uploads));
    data.key("created_beat_buffers").integer(static_cast<long long>(image.created_beat_buffers));
    data.key("uploaded_bone_matrix_bytes").integer(static_cast<long long>(image.uploaded_bone_matrix_bytes));
    data.key("bone_overlay_beats").integer(static_cast<long long>(facts.bone_overlay_beats));
    data.key("bone_overlay_rebuilds").integer(static_cast<long long>(facts.bone_overlay_rebuilds));
    data.key("bone_overlay_capacity_bytes").integer(static_cast<long long>(facts.bone_overlay_capacity_bytes));
    if (part_colours != nullptr) {
        data.key("part_colours").begin_array();
        for (const PartColourRow &row : *part_colours) {
            data.begin_object();
            data.key("group").integer(row.group);
            data.key("material").text(row.material);
            data.key("colour").begin_object();
            data.key("red").integer(row.colour.red);
            data.key("green").integer(row.colour.green);
            data.key("blue").integer(row.colour.blue);
            data.end_object();
            data.end_object();
        }
        data.end_array();
    }
    data.key("notes").begin_array();
    for (const std::string &note : image.log)
        data.text(note);
    data.end_array();
}

Answer pick_under_a_pixel(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                          const session::EditStack &) {
    Answer answer;
    PickReading reading;
    std::string no_canvas;
    const ViewportSite canvas = canvas_a_call_names(params, "pick", &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    reading.width = canvas.width;
    reading.height = canvas.height;
    reading.x = param_number(params, "x");
    reading.y = param_number(params, "y");
    const std::string model_named{param_text(params, "model")};
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), model_named, &model, &refusal)) {
        answer.refuse(TextBuilder().literal("pick: refusing: ").literal(refusal).literal("; nothing was read"));
        return answer;
    }
    reading.model = static_cast<int>(model);
    reading.model_identity = model_identity_cell(edit, model);
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const MotionValue *motion = edit.motion_of(model);
    if (asset == nullptr || motion == nullptr) {
        answer.refuse(TextBuilder()
                          .literal("pick: refusing: the model this call names (")
                          .literal(reading.model_identity)
                          .literal(") names no file this session parsed, so there is no skeleton a pixel could be put"
                                   " under; nothing was read"));
        return answer;
    }
    reading.model_name = asset->name;
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    reading.frame = static_cast<int>(frame);
    const std::vector<ModelEvaluation> &poses = pose_picture_stands_on(edit, view, frame);
    if (model >= poses.size() || poses[model].bones.size() != asset->skeleton.bones.size()) {
        answer.refuse(TextBuilder()
                          .literal("pick: refusing: the pose this frame answers does not line up with the skeleton of ")
                          .literal(model_cell(edit, asset, model))
                          .literal(" (")
                          .integer(static_cast<long long>(model < poses.size() ? poses[model].bones.size() : 0))
                          .literal(" bone(s) against ")
                          .integer(static_cast<long long>(asset->skeleton.bones.size()))
                          .literal("): a misaligned pose is worse than no pick at all; nothing was read"));
        return answer;
    }
    const values::SceneCamera camera = camera_viewport_looks_through(edit, view, frame);
    reading.camera_source = values::scene_camera_source_name(camera.source);
    //   A candidate pose names its model by the number the document gives it, so the pick is asked by that number.
    const ModelValue *held = edit.model_at(model);
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    const HangingWorld hanging = machine == nullptr ? HangingWorld{} : HangingWorld::of(poses, *machine, model);
    const session::PickResult pick = session::pick_bone(
        held == nullptr ? 0 : held->model_identity(), *asset, *motion, planned_controllers_of(*asset), poses[model],
        camera.camera, reading.width, reading.height, static_cast<float>(reading.x), static_cast<float>(reading.y),
        frame, view.candidate(), machine == nullptr ? nullptr : &hanging);
    if (!pick.ok) {
        reading.problem = pick.error;
        answer.refuse(TextBuilder().literal("pick: refusing: ").literal(pick.error));
        return answer;
    }
    reading.candidates = pick.pickable_count;
    reading.hits = pick.hit_count;
    //   The camera gizmo's gaze dot is judged first, as the gizmo's own press judges it: it is drawn over the frame and
    //   a pixel it holds is the camera's and not a bone's.
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    const session::CameraGazePick gaze =
        session::pick_camera_gaze(camera.camera, scene.camera.look_at, reading.width, reading.height,
                                  static_cast<float>(reading.x), static_cast<float>(reading.y));
    const bool gizmo_is_drawn = values::camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    if (gaze.inside && gizmo_is_drawn) {
        const CameraViewProjection matrices = camera_view_projection(
            camera.camera, static_cast<float>(reading.width) / static_cast<float>(reading.height));
        reading.hit = true;
        reading.handle = "camera-gaze";
        reading.shape = "gaze-dot";
        reading.pixel_distance = gaze.pixel_distance;
        reading.marker_reach = gaze.radius;
        reading.depth = mat4_transform_point(matrices.view, scene.camera.look_at).z;
    } else if (const session::PickCandidate *won = candidate_that_won(pick); won != nullptr) {
        reading.hit = true;
        reading.handle = "marker";
        reading.shape = values::marker_shape_name(won->shape);
        reading.bone = won->bone;
        reading.bone_name = won->controller.empty() ? won->name : std::string();
        reading.controller = won->controller;
        reading.t = won->t;
        reading.depth = won->depth;
        reading.pixel_distance = won->pixel_distance;
        reading.marker_reach = won->marker_reach;
    }
    write_pick_data(data, reading);
    return answer;
}

Answer frame_drawn_to_a_file(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                             const session::EditStack &) {
    Answer answer;
    const std::string path{param_text(params, "output")};
    const std::string device = device_this_call_names(params, view);
    //   表里没有那一格就是具名拒绝：这一版没有它，就说没有它，不悄悄退回 cpu。
    const cpu_render::RendererRegistry &table = cpu_render::RendererRegistry::instance();
    if (const std::string why = table.why_not_available(device); !why.empty()) {
        answer.refuse(TextBuilder()
                          .literal("render_frame cannot draw with '")
                          .literal(device)
                          .literal("': ")
                          .literal(why)
                          .literal("; nothing was done"));
        return answer;
    }
    const cpu_render::Renderer *renderer = table.find(device);
    //   染色是这一次调用的选择，而画不画得出它由渲染器自己说：问名字就会在加第三个渲染器时悄悄撒谎。
    const bool coloured = param_switch(params, "part_colours");
    if (coloured && !renderer->draws_part_colours) {
        answer.refuse(TextBuilder()
                          .literal("render_frame: refusing: this renderer ('")
                          .literal(device)
                          .literal("') draws no part colours: --part_colours is one cell only the gpu renderer reads,"
                                   " while the cpu raster paints every material in one neutral grey, so a picture drawn"
                                   " here would show no group at all; nothing was drawn"));
        return answer;
    }
    std::string no_canvas;
    const ViewportSite canvas = canvas_a_call_names(params, "render_frame", &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const int width = canvas.width;
    const int height = canvas.height;
    if (width > values::kMaxScreenshotSide || height > values::kMaxScreenshotSide) {
        answer.refuse(TextBuilder()
                          .literal("render_frame: refusing: no side of a picture is longer than ")
                          .integer(values::kMaxScreenshotSide)
                          .literal(" pixels, and this call stands on ")
                          .integer(width)
                          .literal("x")
                          .integer(height)
                          .literal("; nothing was drawn"));
        return answer;
    }
    session::ViewportScene scene;
    if (const std::string why = batch_of_this_picture(edit, view, width, height, &scene); !why.empty()) {
        answer.refuse(why);
        return answer;
    }
    std::vector<std::vector<const char *>> texture_tables;
    cpu_render::RenderRequest request = request_of(scene, width, height, view.display(), &texture_tables);
    request.part_colours = coloured;
    const std::vector<PartColourRow> part_colours = coloured ? part_colours_of(scene) : std::vector<PartColourRow>();
    const cpu_render::RenderImage image = renderer->render(request);
    if (!image.ok) {
        TextBuilder why;
        why.literal("render_frame: refusing: the picture was not drawn:");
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
                          .literal("render_frame: refusing: the picture was drawn and not written:")
                          .literal(problem)
                          .literal("; nothing was written to disk"));
        return answer;
    }
    std::error_code error;
    const std::uintmax_t bytes = std::filesystem::file_size(from_utf8(path), error);
    const std::string sha256 = sha256_file(path, &problem);
    if (error || sha256.empty()) {
        answer.refuse(TextBuilder()
                          .literal("render_frame: refusing: the picture on disk cannot be read back ('")
                          .literal(path)
                          .literal("': ")
                          .literal(error ? error.message() : problem)
                          .literal(")"));
        return answer;
    }
    write_rendered_frame_data(data, scene, request, image, *renderer, path, bytes, sha256,
                              coloured ? &part_colours : nullptr);
    return answer;
}

//   Where one bone of the model this session stands on lands in the canvas this call names, at the frame the session
//   stands on. The canvas belongs to the caller - the window's own viewport widget, a script's own declaration - so a
//   call that names none is refused instead of being handed one nobody asked for.
Answer pixel_one_bone_stands_on(const Params &params, OperatorData data, const EditData &edit,
                                const session::View &view, const session::EditStack &) {
    Answer answer;
    const int bone = static_cast<int>(param_integer(params, "bone"));
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "pixel_of", &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const BonePixel where = pixel_of_a_bone(edit, view, site, bone);
    if (!where.ok) {
        answer.refuse(
            TextBuilder().literal("pixel_of: refusing: ").literal(where.refusal).literal("; nothing was read"));
        return answer;
    }
    write_pixel_of_data(data, where);
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. All three of them read the three values and write none of them, and none is handed the state.
static_assert(writes_of_implementation<decltype(&pick_under_a_pixel)>.empty());
static_assert(writes_of_implementation<decltype(&frame_drawn_to_a_file)>.empty());
static_assert(writes_of_implementation<decltype(&pixel_one_bone_stands_on)>.empty());
static_assert(!touches_state_of_implementation<decltype(&pick_under_a_pixel)>);
static_assert(!touches_state_of_implementation<decltype(&frame_drawn_to_a_file)>);
static_assert(!touches_state_of_implementation<decltype(&pixel_one_bone_stands_on)>);

template <class Implementation>
Operator a_picture_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

//   cpu 那一格是渲染器库自带的：有 render_frame 的版本就有它。界面层那一版在调这里之前把自己那几格装进表里，
//   于是"这一版画得出什么"在参数那一格与绘制那一步是同一个答案。
void install_cpu_renderer_once() {
    for (const cpu_render::Renderer &renderer : cpu_render::cpu_renderers())
        (void)cpu_render::RendererRegistry::instance().add(renderer);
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

ViewportSite canvas_a_call_names(const Params &params, const std::string &op, std::string *refusal) {
    ViewportSite site;
    const bool named_width = param_named(params, "width");
    const bool named_height = param_named(params, "height");
    if (named_width)
        site.width = static_cast<int>(param_integer(params, "width"));
    if (named_height)
        site.height = static_cast<int>(param_integer(params, "height"));
    if (!named_width || !named_height) {
        TextBuilder why;
        why.literal(op).literal(": refusing: this call names no canvas (");
        if (!named_width)
            why.literal("width");
        if (!named_width && !named_height)
            why.literal(" and ");
        if (!named_height)
            why.literal("height");
        why.literal(
            " of the viewport that asked): a canvas belongs to the caller, so there is none to stand on; nothing"
            " was done");
        refuse(refusal, why);
        return ViewportSite();
    }
    if (!site.known()) {
        refuse(refusal, TextBuilder()
                            .literal(op)
                            .literal(": refusing: the canvas this call names is ")
                            .integer(site.width)
                            .literal("x")
                            .integer(site.height)
                            .literal(" (both sides must be > 0), so it stands on no pixels; nothing was done"));
        return ViewportSite();
    }
    return site;
}

void register_picture_family() {
    install_cpu_renderer_once();
    Operator pick = a_picture_operator("pick", OperatorVisibility::Visible, pick_under_a_pixel);
    pick.summary =
        "what one viewport pixel has under it, read now: the handle that holds the pixel (a bone marker - a circle for a"
        " bone that cannot translate and a square for one that can - a controller's marker, or the scene camera's gaze"
        " dot), the bone or controller it belongs to, the camera-space depth the choice was made on, how far the pixel"
        " is from that marker's centre, and how many markers this model puts under it at all. It picks the markers the"
        " overlay draws and nothing else: a pixel that holds no marker is answered as empty, which is not a failure."
        " The canvas it reads on is the pixel pair the call itself names: the window"
        " reads it off its own viewport widget and a script declares its own";
    pick.params = {
        OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"x", true,
                      "the x coordinate of the viewport pixel to ask about, in the viewport widget's own pixels (origin"
                      " at the top left, the same pair the click itself reports)",
                      "", ParamType::Number},
        OperatorParam{"y", true,
                      "the y coordinate of the viewport pixel to ask about, in the viewport widget's own pixels"
                      " (origin at the top left, y downwards)",
                      "", ParamType::Number},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model the selection stands on. A position is not an identity, and a name no model of"
                      " this scene carries is refused by name",
                      "", ParamType::Text}};
    pick.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_pick_data(data, PickReading{});
    };
    add_operator(pick);

    Operator frame = a_picture_operator("render_frame", OperatorVisibility::Visible, frame_drawn_to_a_file);
    frame.summary =
        "draw the frame this session stands on into a PNG: the camera is the one this viewport looks through, the"
        " display switches are the ones this view already holds, nothing moves, and the answer names the file it wrote"
        " and the renderer that drew it. With part_colours"
        " on, every material segment is painted in the colour of the group its surface belongs to and the answer"
        " carries the table that colour came from; the cpu raster is refused by name for that cell. Both renderers"
        " draw the batch"
        " this session's assembly hands over - one geometry, one material section, one overlay fact set - and the cpu"
        " raster reads no material field while the gpu one draws the whole material and the bone overlay. The picture"
        " is drawn at the size of the canvas this call stands on, and its bones are the store's own evaluation of that"
        " frame at the export rule's world, so the same value at the same frame draws the same bytes however the world"
        " got there. The picture is a product on disk: this call writes no cell of the three values";
    frame.params = {
        OperatorParam{"output", true, "where the PNG is written (an empty path writes nothing)", "", ParamType::Text},
        OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"device", false,
                      "the renderer this run draws with, one of the values cell (the renderer table this build"
                      " carries); without it this call draws with the renderer the view holds, which is the one the"
                      " run was born with, and an override changes nothing outside this one run",
                      renderers_this_build_carries(), ParamType::Text},
        OperatorParam{"part_colours", false,
                      "true = paint every material segment in the colour of its vertex-side group, and answer the"
                      " table of group, material name and colour the picture was drawn in; only the gpu renderer draws"
                      " it, the cpu raster draws one neutral grey and refuses this cell by name",
                      kSwitchValues, ParamType::Switch}};
    frame.rules_of_call = frame_call_names;
    //   声明要说出那一栏的键，所以它带着一行：一次没有表的调用写不出这一栏，而没有表正是"关着"。
    frame.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const std::vector<PartColourRow> colours(1);
        write_rendered_frame_data(data, session::ViewportScene{}, cpu_render::RenderRequest{},
                                  cpu_render::RenderImage{}, cpu_render::Renderer{}, std::string(), 0, std::string(),
                                  &colours);
    };
    add_operator(frame);

    Operator pixel = a_picture_operator("pixel_of", OperatorVisibility::Internal, pixel_one_bone_stands_on);
    pixel.summary = "the pixel one bone stands on in this viewport at the frame the session stands on";
    pixel.params = {OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
                    OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
                    OperatorParam{"bone", true, "which bone, by the index the session's own bone list gives it", "",
                                  ParamType::Integer}};
    pixel.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_pixel_of_data(data, BonePixel{});
    };
    add_operator(pixel);
}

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
    const ModelValue *held = edit.model_at(standing.index);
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
