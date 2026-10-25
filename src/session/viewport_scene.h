#pragma once

#include "core/instance_transform.h"
#include "core/scene.h"
#include "cpu_render/material_segment.h"
#include "cpu_render/renderer.h"
#include "cpu_render/vertex_format.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "session/session_camera.h"

#include <cstddef>
#include <cstdint>
#include <deque>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kDefaultInstancesSpec = "1:t=12,0,0";

//   顶点流：这一批自有的那一半。它住在共享的那块缓冲上——会话侧常驻一份，尺寸不变就原地覆写。
class VertexStream {
  public:
    VertexStream() = default;
    explicit VertexStream(std::shared_ptr<std::vector<float>> bytes) : bytes_(std::move(bytes)) {}
    const float *data() const { return bytes_ ? bytes_->data() : nullptr; }
    float *writable_data() { return bytes_ ? bytes_->data() : nullptr; }
    std::size_t size() const { return bytes_ ? bytes_->size() : 0; }
    bool empty() const { return size() == 0; }

  private:
    std::shared_ptr<std::vector<float>> bytes_;
};

//   索引流：住在资产几何里，这一格是它的视图（不拥有那些字节）。
class IndexStream {
  public:
    IndexStream() = default;
    IndexStream(const std::uint32_t *bytes, std::size_t count) : bytes_(bytes), count_(count) {}
    const std::uint32_t *data() const { return bytes_; }
    std::size_t size() const { return count_; }
    bool empty() const { return count_ == 0; }
    const std::uint32_t &operator[](std::size_t at) const { return bytes_[at]; }

  private:
    const std::uint32_t *bytes_ = nullptr;
    std::size_t count_ = 0;
};

//   材质段：住在资产几何里，这一格是它的视图（不拥有那些字节）。
class MaterialSegments {
  public:
    MaterialSegments() = default;
    MaterialSegments(const cpu_render::MaterialSegment *bytes, std::size_t count) : bytes_(bytes), count_(count) {}
    const cpu_render::MaterialSegment *data() const { return bytes_; }
    std::size_t size() const { return count_; }
    bool empty() const { return count_ == 0; }
    const cpu_render::MaterialSegment &operator[](std::size_t at) const { return bytes_[at]; }

  private:
    const cpu_render::MaterialSegment *bytes_ = nullptr;
    std::size_t count_ = 0;
};

//   资产几何：一个资产版本的索引流与材质段。不可变，按共享所有权持有，每个资产版本一份。
struct AssetGeometry {
    std::vector<std::uint32_t> indices;
    std::vector<cpu_render::MaterialSegment> materials;
    std::size_t id = 0;
};

using AssetGeometryRef = std::shared_ptr<const AssetGeometry>;

//   资产身份：这一份资产几何是为哪一份资产建的（它不进批次身份文本）。
//   同一份资产重新读进来（换动作会把模型重读一遍）仍然是同一个身份。
struct AssetIdentity {
    std::string source_path;
    std::size_t source_bytes = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::size_t materials = 0;
    bool same_as(const AssetIdentity &other) const;
    std::string text() const;
};

//   资产几何的常驻缓存：同一个资产身份之下共用同一份资产几何，换资产之后是另一份。
class AssetGeometryCache {
  public:
    AssetGeometryRef geometry_for(const ModelInstance &model);
    const AssetIdentity &identity() const { return identity_; }
    std::size_t id() const { return geometry_ ? geometry_->id : 0; }
    bool reused() const { return reused_; }

  private:
    AssetIdentity identity_;
    AssetGeometryRef geometry_;
    bool reused_ = false;
};

struct ViewportInstanceData {
    std::size_t index = 0;
    std::string name;
    InstanceTransform transform;
    Mat4 model_matrix;
    VertexStream vertices;
    AssetGeometryRef geometry;
    IndexStream indices;
    MaterialSegments materials;
    std::size_t vertex_count = 0;
    std::size_t triangle_count = 0;
    std::string vertex_bytes_sha256;
    std::string index_bytes_sha256;
    std::string model_path;
    std::vector<std::string> textures;
};

struct ViewportBatchIdentity {
    int frame = 0;
    int start_frame = 0;
    std::string preview;
    long long sequence = 0;
    long long edit_version = 0;
    std::size_t instances = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::string text() const;
};

struct ViewportScene {
    bool ok = false;
    std::string error;
    int start_frame = 0;
    int frame = 0;
    float aspect = 1.6f;
    CameraParameters camera;
    std::string camera_source;
    bool camera_from_track = false;
    CameraViewProjection matrices;
    std::string camera_matrix_sha256;
    std::vector<ViewportInstanceData> instances;
    //   骨骼叠加层那一条线：世界坐标、只画选中的那一个模型、随姿态每一批重算。开关关掉时它是空的。
    std::vector<cpu_render::OverlaySegment> bones;
    //   这一层自己报的两个数：它有多少顶点、上限是多少（超了整层没画，理由进 log）。
    std::size_t bone_overlay_vertices = 0;
    std::size_t bone_overlay_budget = 0;
    //   这一层自己的两格账：画了几根、按三条（不可见 / 不可操作 / 物理骨骼）滤掉了几根。两者之和是骨架骨数。
    std::size_t bone_overlay_drawn_bones = 0;
    std::size_t bone_overlay_filtered_bones = 0;
    //   整组选中里标成"选中"那一档的骨头数，与其中哪一根是主选中（-1 = 没有）：后者是骨架里的号。
    std::size_t bone_overlay_selected_bones = 0;
    int bone_overlay_selected_bone = -1;
    std::string identity;
    std::size_t vertex_bytes = 0;
    std::size_t index_bytes = 0;
    std::vector<std::string> log;
    //   这一批指向的那一份资产几何（共享、不可变），以及它是不是上一批的那一份。
    std::size_t asset_geometry_id = 0;
    bool asset_geometry_reused = false;
    AssetIdentity asset;
    //   这一批蒙了几次（装配那一半数出来的那一格）：姿态没变时它是 0。
    std::size_t skin_count = 0;
};

struct ViewportSceneRequest {
    std::string model_path;
    std::string motion_path;
    std::string camera_path;
    int start_frame = 0;
    int frame = 0;
    int width = 1280;
    int height = 800;
    std::string instances_spec;
    int print_vertices = 8;
    std::string corrupt_vertex;
    //   骨骼叠加层那个开关：装配按它决定这一批带不带那条线（关掉时它是空的，一条都不生成）。
    bool bones = false;
};

ViewportScene build_viewport_scene(const ViewportSceneRequest &request);

struct SessionSceneRequest {
    int frame = 0;
    int width = 1280;
    int height = 800;
    //  窗口自己的缩放：视口像素是逻辑像素，标记的尺寸也按逻辑像素给，设备像素那一份只在读数里出现。
    float device_pixel_ratio = 1.0f;
    //   骨骼叠加层的四格：开关、画哪一个模型（只画选中的那一个）、整组选中的骨（骨架里的号），
    //   以及其中的主选中（-1 = 没有选中的骨）。
    bool bones = false;
    std::size_t selected_model = 0;
    std::vector<int> selected_bones;
    int selected_bone = -1;
};

//   顶点流缓冲的池子：一小池。每一块在被交出去之前只有池子自己拿着，于是覆写它不会改到
//   任何人手里的字节 —— 视口放下上一批之后，那一块回到池子里，可以原地覆写。
class VertexStreamPool {
  public:
    //   这一拍要写的那一块：挑一块没有别人拿着的；都有人拿着就新分配一块。
    std::shared_ptr<std::vector<float>> &take();
    std::size_t writes = 0;
    std::size_t allocations = 0;
    //   写进了别人还拿着的那一块的次数：不变量说它永远是 0（这一格就是量它的那把尺）。
    std::size_t writes_on_a_held_buffer = 0;

  private:
    std::deque<std::shared_ptr<std::vector<float>>> buffers_;
};

//   会话侧常驻的装配输出：顶点流的缓冲与资产几何都在这里，批次只是指向它们。
struct ViewportAssembly {
    std::vector<VertexStreamPool> vertex_pools;
    AssetGeometryCache assets;
    //   上一批装配交出去的那些实例：姿态没变时交出去的仍是它们（顶点流不重蒙、不重写）。
    std::vector<ViewportInstanceData> resident_instances;
    //   上一批的姿态身份：这一批的姿态没变，这一格就与它一样。
    std::string pose_identity;
    //   最近这一批蒙了几次（装配这一半自己数的那一格）。
    std::size_t skin_count = 0;

    std::size_t vertex_buffer_writes() const;
    std::size_t vertex_buffer_allocations() const;
    std::size_t vertex_buffer_writes_on_a_held_buffer() const;
};

class TimelineSession;

//   姿态身份：这一批的顶点是按哪一份姿态蒙出来的（帧、编辑版本、世界推进到哪）。
//   相机不在里面：转视角不改姿态，那一格不动，装配就知道不必再蒙一次。
std::string viewport_pose_identity(const TimelineSession &session);
ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session);

//   装配到一份常驻的输出里：顶点流原地覆写，资产几何按共享所有权带过去。
ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, TimelineSession &session,
                                      ViewportAssembly *assembly);

std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request);

std::string viewport_scene_digest(const ViewportScene &scene);

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data);
std::string viewport_instance_index_sha256(const ViewportInstanceData &data);

}
}
