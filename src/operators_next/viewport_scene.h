#pragma once

#include "core/camera.h"
#include "core/edit_data.h"
#include "core/instance_transform.h"
#include "core/math.h"
#include "core/model_asset.h"
#include "cpu_render/material_segment.h"
#include "cpu_render/renderer.h"
#include "cpu_render/vertex_format.h"
#include "eval/skinning.h"
#include "session/bone_overlay.h"
#include "session/scene_camera.h"
#include "session/world_start.h"
#include "session_next/view.h"

#include <cstddef>
#include <cstdint>
#include <deque>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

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

//   资产几何：一个资产版本的静置网格（位置 / 法线 / uv）、它的蒙皮属性、形态的顶点偏移表、索引流与材质段。
//   不可变，按共享所有权持有，每个资产版本一份：同一份资产放两份实例时，那一半一个字节也只有一份。
struct AssetGeometry {
    SkinMesh still;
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
    //   盘上那一版是几时写的：同一个路径、同样的字节数、内容换了，是另一份资产。
    long long source_written = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::size_t materials = 0;
    bool same_as(const AssetIdentity &other) const;
    std::string text() const;
};

//   资产几何的常驻缓存：按资产身份各留一份。同一个资产身份（哪怕重新读进来一遍）仍是同一份，
//   另一份资产是另一份 —— 而两份模型同处一个场景时谁也不会把谁挤掉。
class AssetGeometryCache {
  public:
    //   这一份模型的资产几何；reused = 这个身份已经在缓存里（上一批拿的就是它）。
    AssetGeometryRef geometry_for(const ModelAsset &model, bool *reused);
    std::size_t slot_count() const { return geometry_slots_.size(); }
    //   每一份资产几何的静置网格、索引与材质段占的字节。
    std::size_t resident_bytes() const;

  private:
    struct GeometrySlot {
        AssetIdentity identity;
        AssetGeometryRef geometry;
    };
    std::vector<GeometrySlot> geometry_slots_;
    //   这一份缓存发出的号：从 1 起，只增不减。它跟着缓存走，不跟着进程走（缓存只活一次会话）。
    std::size_t id_cursor_ = 0;
};

//   这一批里的不变的那一半：静置网格（顶点流）、它的蒙皮属性与形态偏移表（在资产几何里）、索引流与材质段。
//   它只在资产换的那一刻写一次，之后每拍一个字节都不动。
struct ViewportStillHalf {
    VertexStream vertices;
    AssetGeometryRef geometry;
    IndexStream indices;
    MaterialSegments materials;
};

//   这一批里每拍变的那一半：这一拍的骨矩阵流（每骨一行，最后一行是单位矩阵）与形态权重，以及它的版本号。
//   版本号没变 = 这一份已经在设备上；变了就是另一份骨矩阵流。
struct ViewportBeatHalf {
    std::vector<Mat4> bone_matrices;
    std::vector<float> morph_weights;
    std::string version;
};

//   一份实例的姿态身份：模型自己的号（0 = 这一份还没有号）与这一份模型此刻是第几份姿态。
//   号来自求值器给那一份模型的姿态号，不是从整批那个合并号硬凑的：拿合并号当逐实例身份，
//   改一份模型会让所有实例一起变，装配就退回整批一个号的样子而看不出来。
struct InstancePoseIdentity {
    int model = 0;
    long long pose = 0;
    bool same_as(const InstancePoseIdentity &other) const { return model == other.model && pose == other.pose; }
    //   批身份文本里那一格："模型号=姿态号"（"#2" 那个 # 不进来，几份实例用逗号连起来）。
    std::string text() const;
};

//   这一拍一条实例的顶点流落在哪儿：写了一遍，还是上一批那一份还在设备上。why 说的是凭什么这么判
//   （哪一个条件还成立、哪一个已经动了），于是"哪一份命中、为什么重传"在一行里答完。
struct InstanceStreamStanding {
    int model = 0;
    bool written = false;
    std::string why;
};

struct ViewportInstanceData {
    std::size_t index = 0;
    std::string name;
    //   这一份交出去的字节是哪一份姿态的：命中时它仍是那一批字节自己的号（字节没动，号就不动）。
    InstancePoseIdentity pose;
    InstanceTransform transform;
    Mat4 model_matrix;
    ViewportStillHalf still;
    ViewportBeatHalf beat;
    std::size_t vertex_count = 0;
    std::size_t triangle_count = 0;
    //   这一份实例的资产几何是不是缓存里已经有的那一份（同一批里第二份资产不算命中）。
    bool asset_geometry_reused = false;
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
    //   \u8fd9\u4e00\u6279\u5b57\u8282\u662f\u54ea\u4e00\u4efd\u7f16\u8f91\u6570\u636e\u7684\uff1a\u90a3\u4efd\u503c\u7684\u8eab\u4efd\u3002
    std::string edit_version;
    std::size_t instances = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    //   逐实例那份身份，按场景次序（"1=1,2=2" = 模型号=姿态号）。它排在尾部：挂在 instances: 后面会造出
    //   instances_poses: 这样的名字，写在前面的那一格就成了它的前缀。
    std::string instance_poses;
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
    std::string identity;
    //   不变的那一半的字节（整条静置顶点流与索引流）：每拍上传的账读的是它们与下面那两格的和。
    std::size_t vertex_bytes = 0;
    std::size_t index_bytes = 0;
    //   每拍变的那一半的字节：骨矩阵流与形态权重。这一批的实际负载就是它们，量级是骨数而不是顶点数。
    std::size_t bone_matrix_bytes = 0;
    std::size_t bone_matrix_rows = 0;
    std::size_t morph_weight_bytes = 0;
    //   这一拍算版本读了多少行骨矩阵：逐实例的版本只读姿态动过的那几份，其余沿用上一批那一个串。
    std::size_t version_bone_matrix_rows = 0;
    std::string bone_matrix_sha256;
    std::vector<std::string> log;
    //   这一批蒙了几次（装配那一半数出来的那一格）：姿态没变时它是 0。合计是逐模型那几格的和。
    std::size_t skin_count = 0;
    std::vector<std::size_t> skin_by_model;
    //   这一拍写了哪几份实例的顶点流（模型号，一次写入一个）：装配那一处记录交到这一格，
    //   "这拍写了几个实例"就是它的长度。
    std::vector<int> written_instances;
    //   同一件事的逐实例说明，按场景次序：写了的与命中的各一行，连同它凭什么（written_instances 是它的读者）。
    std::vector<InstanceStreamStanding> stream_standings;
    //   这一批有几条实例的资产几何命中了（装配侧 asset_geometry_reused 那几格数出来的）。
    std::size_t asset_geometry_hits = 0;
    //   叠加层的事实：骨标记那几格、场景相机的注视点圆点与视锥（世界里的线段）。开关关着时它们都是空的
    //   （这一层一个像素也不画），画的与点得中的读的都是它。
    BoneOverlayFacts bone_overlay;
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
    //   这条数据路径没有选中项：要画骨骼叠加层时，整组选中是空的、主选中也没有；画哪一份实例的骨由
    //   bones_model 说（缺省 0，越界按名拒绝）。
    bool overlay = false;
    std::size_t bones_model = 0;
};

ViewportScene build_viewport_scene(const ViewportSceneRequest &request);

//   一份实例 / 一整批自己占的字节：共享的顶点缓冲与资产几何不在里面（它们算在持有它们的那一处）。
std::size_t viewport_instance_bytes(const ViewportInstanceData &instance);
std::size_t viewport_scene_bytes(const ViewportScene &scene);

struct SessionSceneRequest {
    int width = 1280;
    int height = 800;
    //   这一份装配要世界按哪一套走到 frame：寻常那一条是会话此刻预览的那一套；渲染帧那一条永远点名 StartFrame
    //   （它给的是可复现的那张图，世界被它拉走是接受的代价）。
    WorldStartPoint world_start = WorldStartPoint::CurrentState;
    //   叠加层：开关、画哪一个模型、整组选中与主选中（后两者是骨架里的号）。
    bool overlay = false;
    std::size_t selected_model = 0;
    std::vector<int> selected_bones;
    //   选择站在场景相机上：相机图形换那一档颜色（画多大不随它变）。
    bool camera_selected = false;
    //   选中的那一个非骨控制器（名字即身份；骨型控制器在 selected_bones 里）。
    std::string selected_controller;
    int main_bone = -1;
};

//   顶点流缓冲的池子：一小池。每一块在被交出去之前只有池子自己拿着，于是覆写它不会改到
//   任何人手里的字节 —— 视口放下上一批之后，那一块回到池子里，可以原地覆写。
class VertexStreamPool {
  public:
    //   这一拍要写的那一块：挑一块没有别人拿着的；都有人拿着就新分配一块。
    std::shared_ptr<std::vector<float>> &take();
    //   池子自己那几块缓冲占的字节（账的尺子见 session/derived_bytes.h）。
    std::size_t resident_bytes() const;
    std::size_t writes = 0;
    std::size_t allocations = 0;
    //   写进了别人还拿着的那一块的次数：不变量说它永远是 0（这一格就是量它的那把尺）。
    std::size_t writes_on_a_held_buffer = 0;

  private:
    std::deque<std::shared_ptr<std::vector<float>>> buffers_;
};

//   会话侧常驻的装配输出：顶点流的缓冲与资产几何都在这里，批次只是指向它们。
struct ViewportAssembly {
    //   一份实例一池，按模型的号索引：位置会被 move_model 换掉，号不会。
    std::map<int, VertexStreamPool> vertex_pools;
    AssetGeometryCache assets;
    //   上一批装配交出去的那些实例。一份实例的身份是它的姿态身份（模型号 + 姿态号）与它指向的那份资产几何的号，
    //   不是它手里那块缓冲的地址 —— 池子下一拍可能把另一块空闲缓冲交给同一份实例（字节同、指针变）。
    std::vector<ViewportInstanceData> resident_instances;
    //   这一拍写了哪几份实例的顶点流（模型号，一次写入一个）。合计、逐模型那几行与"这拍写了几个实例"这一格
    //   都是它的读者：同一次写入只记在这一处。
    std::vector<int> stream_writes;
    //   上面那条记录的读数（只在装配那一处填）。
    std::size_t skin_count = 0;
    std::vector<std::size_t> skin_by_model;
    //   上一拍算版本读了多少行骨矩阵（一拍一个数，装配那一处写）：上传账读它。
    std::size_t version_bone_matrix_rows = 0;

    //   换一份会话：上一批那一份姿态不再属于谁，交出去的那几份实例、姿态身份与顶点流池一起作废 ——
    //   模型的号是一份工程自己的，另一份工程里的 #1 不是这里的 #1。资产几何留着：它按资产说话，不按会话。
    void forget_the_batch();
    //   场景里少了这一份模型：它那一格与那一池不再属于谁。
    void forget_the_model(int model);

    //   装配这一半常驻的字节：资产几何、逐池的顶点流、上一批那几份实例自己的那半。
    std::size_t resident_bytes() const;
    //   What this cell of the store costs: the same resident bytes, counted as the account's own number.
    long long bytes() const;
    //   Letting the batch go, and only the batch: the instances it handed out and the pools they came from. The asset
    //   geometry stays, because the batch in the widget's hand points at those same objects - the store's reference is
    //   not the memory, so taking it away would free nothing. True when there was a batch to let go of.
    bool let_it_go();

    std::size_t vertex_buffer_writes() const;
    std::size_t vertex_buffer_allocations() const;
    std::size_t vertex_buffer_writes_on_a_held_buffer() const;
};

//   这一批蒙了几次，逐模型各一格再加合计（合计就是那几格的和），外加"这拍写了几个实例的顶点流"那一格：
//   账与外观读数都读这一处，三个数同一个来源。
std::string viewport_skin_cells(std::size_t skin_count, const std::vector<std::size_t> &skin_by_model,
                                std::size_t vertex_stream_writes);

//   逐实例那两格（写了没有、凭什么）与逐模型那一句在同一个地方印：账与外观读数读这一处。
std::string viewport_stream_cells(const std::vector<InstanceStreamStanding> &rows);

//   这一拍算版本读了多少行骨矩阵（一格）：外观读数与上传账都印这一处。
std::string viewport_version_cells(std::size_t version_bone_matrix_rows);

//   The batch one value at one view assembles, into the one assembly this layer keeps: the vertex streams are
//   written where they already stand and the asset geometry is carried by shared ownership, so two frames of one
//   asset wear one mesh. It computes nothing of its own - the frame, the world, the pose and the camera are asked of
//   the cells that answer them, and this function only spells the batch out of the answers.
ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, const EditData &edit, const View &view);

//   两批骨骼叠加层的事实是不是同一份：选中、主选中与那几根骨的世界位置任何一个变了，画出来的像素就变。
bool the_same_bone_overlay(const BoneOverlayFacts &a, const BoneOverlayFacts &b);

std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request);

//   视口作用域那一份字节的版本：作用域从"装配蒙完的顶点流"变成"静置网格 + 当拍骨矩阵流"，
//   于是它的值换了前缀（换名、换号，或者一个能说出"这是哪一版"的字段，至少要有一样）。
extern const char *const kViewportSceneDigestVersion;
std::string viewport_scene_digest(const ViewportScene &scene);

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data);
std::string viewport_instance_index_sha256(const ViewportInstanceData &data);

}
}
