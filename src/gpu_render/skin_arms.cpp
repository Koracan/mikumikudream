#include "gpu_render/skin_arms.h"

#include "core/env.h"
#include "cpu_render/display_options.h"
#include "cpu_render/png_writer.h"
#include "cpu_render/renderer.h"
#include "cpu_render/skinning.h"
#include "cpu_render/vertex_format.h"
#include "gpu_render/gpu_frame.h"
#include "gui/entries.h"
#include "session/viewport_scene.h"

#include <QtWidgets/QApplication>

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

void say_failure(const std::string &line) {
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}

//   反证：这条入口自己的注入把对照臂的一个顶点挪一格（$MMDM_SKIN_ARMS_CORRUPT=<vertex>:<dx>,<dy>,<dz>）。
//   两臂的像素因此必须不同 —— 否则"差异像素 0"这句话判不出任何东西。
const char *const kCorruptEnv = "MMDM_SKIN_ARMS_CORRUPT";

bool read_corrupt(const std::string &text, std::size_t *vertex, Vec3 *delta) {
    float x = 0.0f, y = 0.0f, z = 0.0f;
    unsigned long long at = 0;
    if (std::sscanf(text.c_str(), "%llu:%f,%f,%f", &at, &x, &y, &z) != 4)
        return false;
    *vertex = static_cast<std::size_t>(at);
    *delta = Vec3{x, y, z};
    return true;
}

bool write_picture(const std::string &path, const cpu_render::RenderImage &image) {
    if (path.empty())
        return true;
    std::string problem;
    if (!cpu_render::write_png_rgb8(path, image.width, image.height, image.rgba8, &problem)) {
        say_failure("[FAIL] skin arms: the picture was drawn but not written to '" + path + "': " + problem);
        return false;
    }
    return true;
}

struct Difference {
    std::size_t pixels = 0;
    std::size_t differing = 0;
    int worst = 0;
};

Difference compare(const std::vector<std::uint8_t> &one, const std::vector<std::uint8_t> &other) {
    Difference found;
    found.pixels = one.size() / 4;
    for (std::size_t at = 0; at < found.pixels; at++) {
        bool differs = false;
        for (std::size_t channel = 0; channel < 3; channel++) {
            const int left = one[at * 4 + channel];
            const int right = other[at * 4 + channel];
            const int apart = left > right ? left - right : right - left;
            if (apart != 0)
                differs = true;
            if (apart > found.worst)
                found.worst = apart;
        }
        if (differs)
            found.differing += 1;
    }
    return found;
}

int walk_the_two_arms(const SkinArmsRequest &request) {
    session::ViewportSceneRequest scene_request;
    scene_request.model_path = request.model_path;
    scene_request.motion_path = request.motion_path;
    scene_request.frame = request.frame;
    scene_request.width = request.width;
    scene_request.height = request.height;
    scene_request.print_vertices = 0;
    const session::ViewportScene scene = build_viewport_scene(scene_request);
    for (const std::string &line : scene.log)
        std::printf("%s\n", line.c_str());
    if (!scene.ok) {
        say_failure("[FAIL] skin arms: the batch cannot be assembled: " + scene.error);
        return 2;
    }

    //   两张图共用同一台相机、同一份材质与同一份显示声明；贴图表是指针表，所以它要比请求活得久。
    std::vector<std::vector<const char *>> texture_tables(scene.instances.size());
    for (std::size_t at = 0; at < scene.instances.size(); at++)
        for (const std::string &texture : scene.instances[at].textures)
            texture_tables[at].push_back(texture.c_str());

    cpu_render::RenderRequest shader_arm;
    cpu_render::RenderRequest cpu_arm;
    for (cpu_render::RenderRequest *arm : {&shader_arm, &cpu_arm}) {
        arm->width = request.width;
        arm->height = request.height;
        arm->display = cpu_render::DisplayOptions{};
        arm->view = scene.matrices.view;
        arm->projection = scene.matrices.projection;
        arm->eye = scene.camera.eye;
        arm->instances.resize(scene.instances.size());
    }

    //   arm B 的那几份字节：CPU 蒙出来的顶点流、全零的蒙皮属性（权重零 = 顶点着色器原样放过）、
    //   一行单位矩阵的骨矩阵流。它们要活到画完，所以留在这一层。
    std::vector<std::vector<float>> cpu_skinned(scene.instances.size());
    std::vector<std::vector<float>> no_skin(scene.instances.size());
    const std::vector<Mat4> the_identity_row(1);
    for (std::size_t at = 0; at < scene.instances.size(); at++) {
        const session::ViewportInstanceData &data = scene.instances[at];
        const SkinMesh *still = data.still.geometry != nullptr ? &data.still.geometry->still : nullptr;
        const float *rest = data.still.vertices.data();
        cpu_render::RenderInstanceView &shader_view = shader_arm.instances[at];
        shader_view.vertex_count = data.still.vertices.size() / cpu_render::kViewportVertexFloats;
        shader_view.vertices = rest;
        shader_view.skin_attributes =
            still != nullptr && !still->attributes.empty() ? still->attributes.data() : nullptr;
        shader_view.morph_hits = still != nullptr && !still->morph_hits.empty() ? still->morph_hits.data() : nullptr;
        shader_view.morph_hit_count = still != nullptr ? still->morph_hit_count() : 0;
        shader_view.bone_matrices = data.beat.bone_matrices.empty() ? nullptr : data.beat.bone_matrices.data();
        shader_view.bone_count = data.beat.bone_matrices.empty() ? 0 : data.beat.bone_matrices.size() - 1;
        shader_view.morph_weights = data.beat.morph_weights.empty() ? nullptr : data.beat.morph_weights.data();
        shader_view.morph_weight_count = data.beat.morph_weights.size();
        shader_view.bone_stream_version = data.beat.version.c_str();
        shader_view.indices = data.still.indices.data();
        shader_view.index_count = data.still.indices.size();
        shader_view.materials = data.still.materials.data();
        shader_view.material_count = data.still.materials.size();
        shader_view.asset_geometry_id = data.still.geometry != nullptr ? data.still.geometry->id : 0;
        shader_view.textures = texture_tables[at].data();
        shader_view.texture_count = texture_tables[at].size();
        shader_view.model_path = data.model_path.c_str();

        //   这一份实例在 CPU 那一侧蒙出来的顶点流：与 cpu 渲染器画灰模读的是同一条算式、同一份来源。
        std::vector<Vec3> positions;
        std::vector<Vec3> normals;
        cpu_render::skin_the_vertices(cpu_render::skin_source_of(shader_view), &positions, &normals);
        std::vector<float> &stream = cpu_skinned[at];
        stream.assign(shader_view.vertex_count * cpu_render::kViewportVertexFloats, 0.0f);
        for (std::size_t v = 0; v < shader_view.vertex_count && v < positions.size(); v++) {
            float *cells = &stream[v * cpu_render::kViewportVertexFloats];
            cells[0] = positions[v].x;
            cells[1] = positions[v].y;
            cells[2] = positions[v].z;
            cells[3] = normals[v].x;
            cells[4] = normals[v].y;
            cells[5] = normals[v].z;
            cells[6] = rest[v * cpu_render::kViewportVertexFloats + 6];
            cells[7] = rest[v * cpu_render::kViewportVertexFloats + 7];
        }
        no_skin[at].assign(shader_view.vertex_count * cpu_render::kSkinAttributeFloats, 0.0f);

        cpu_render::RenderInstanceView &cpu_view = cpu_arm.instances[at];
        cpu_view.vertex_count = shader_view.vertex_count;
        cpu_view.vertices = stream.data();
        cpu_view.skin_attributes = no_skin[at].data();
        cpu_view.bone_matrices = the_identity_row.data();
        cpu_view.bone_count = 0;
        cpu_view.bone_stream_version = "the cpu arm";
        cpu_view.indices = shader_view.indices;
        cpu_view.index_count = shader_view.index_count;
        cpu_view.materials = shader_view.materials;
        cpu_view.material_count = shader_view.material_count;
        //   身份清零：这两半没有可命中的身份，于是它整条重传（那一份缓冲里不能还是上一臂的字节）。
        cpu_view.asset_geometry_id = 0;
        cpu_view.textures = shader_view.textures;
        cpu_view.texture_count = shader_view.texture_count;
        cpu_view.model_path = shader_view.model_path;
    }

    //   注入：把对照臂（cpu 蒙好的那一份）的第 N 个顶点挪一格，两臂必须因此不同。
    bool corrupt = false;
    std::size_t corrupt_vertex = 0;
    Vec3 corrupt_delta;
    if (const char *text = mmdm::environment(kCorruptEnv); text != nullptr && *text != '\0') {
        if (!read_corrupt(text, &corrupt_vertex, &corrupt_delta)) {
            say_failure(std::string("[FAIL] skin arms: $") + kCorruptEnv + "='" + text +
                        "' is not <vertex>:<dx>,<dy>,<dz>");
            return 2;
        }
        if (cpu_skinned.empty() || corrupt_vertex >= cpu_skinned.front().size() / cpu_render::kViewportVertexFloats) {
            say_failure(std::string("[FAIL] skin arms: $") + kCorruptEnv + "='" + text +
                        "' names a vertex the batch does not have");
            return 2;
        }
        corrupt = true;
        std::fprintf(stderr,
                     "[WARN] $%s=%s is set: one vertex of the cpu arm is moved by hand, so that this comparison"
                     " of the two arms has to go red (the harness checking itself, not a normal path)\n",
                     kCorruptEnv, text);
        std::fflush(stderr);
        float *cells = &cpu_skinned.front()[corrupt_vertex * cpu_render::kViewportVertexFloats];
        cells[0] += corrupt_delta.x;
        cells[1] += corrupt_delta.y;
        cells[2] += corrupt_delta.z;
    }

    const cpu_render::RenderImage first = draw_the_frame_with_the_gpu(shader_arm, session::BoneOverlayFacts{});
    if (!first.ok) {
        say_failure("[FAIL] skin arms: the vertex-shader arm drew nothing: " + first.problem);
        return 2;
    }
    const cpu_render::RenderImage second = draw_the_frame_with_the_gpu(cpu_arm, session::BoneOverlayFacts{});
    if (!second.ok) {
        say_failure("[FAIL] skin arms: the cpu arm drew nothing: " + second.problem);
        return 2;
    }
    if (first.width != second.width || first.height != second.height || first.rgba8.size() != second.rgba8.size()) {
        say_failure("[FAIL] skin arms: the two arms came back at different sizes");
        return 2;
    }
    if (!write_picture(request.first_output, first) || !write_picture(request.second_output, second))
        return 2;

    const Difference found = compare(first.rgba8, second.rgba8);
    std::printf("[OK] skin arms: model=%s frame=%d size=%dx%d pixels=%zu differing=%zu identical=%zu"
                " max_channel=%d vertices=%zu bone_matrix_bytes=%zu morph_weight_bytes=%zu\n",
                request.model_path.c_str(), request.frame, first.width, first.height, found.pixels, found.differing,
                found.pixels - found.differing, found.worst,
                scene.vertex_bytes / static_cast<std::size_t>(cpu_render::kViewportVertexStride),
                scene.bone_matrix_bytes, scene.morph_weight_bytes);
    std::printf("[INFO] skin arms: injected=%s\n", corrupt ? "yes" : "no");
    std::printf("[INFO] skin arms: the first picture is the one the vertex shader skinned from the still mesh and"
                " this beat's bone matrix stream; the second is the same frame whose vertices the cpu skinned, drawn"
                " with the same camera, materials and fragment shader. The second one goes through the shader's"
                " passthrough branch (zero bone weights), so a differing pixel is a difference in the skinning"
                " alone.\n");
    std::fflush(stdout);
    return found.differing == 0 ? 0 : 1;
}

}

bool skin_arms_request_from(const EntryArgs &args, SkinArmsRequest *request, std::string *message) {
    request->model_path = args.value("model");
    if (request->model_path.empty()) {
        *message = "[FAIL] skin_arms: --model is required (the geometry to draw comes from that file)";
        return false;
    }
    request->motion_path = args.value("motion");
    request->frame = std::atoi(args.value("frame").c_str());
    request->first_output = args.value("shader-output");
    request->second_output = args.value("cpu-output");
    const std::string size = args.value("size");
    if (!size.empty()) {
        int width = 0;
        int height = 0;
        if (std::sscanf(size.c_str(), "%dx%d", &width, &height) != 2 || width <= 0 || height <= 0) {
            *message = "[FAIL] skin_arms: --size '" + size + "' is not WxH with both sides above zero";
            return false;
        }
        request->width = width;
        request->height = height;
    }
    return true;
}

int run_the_skin_arms_entry(const SkinArmsRequest &request, int argc, char **argv) {
    QApplication app(argc, argv);
    return walk_the_two_arms(request);
}

}
}
