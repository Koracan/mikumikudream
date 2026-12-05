#pragma once

#include "cpu_render/material_segment.h"
#include "cpu_render/vertex_format.h"
#include "core/math.h"
#include "gpu_render/bone_overlay_layer.h"
#include "gpu_render/texture_table.h"
#include "gpu_render/wire_lines.h"
#include "operators/upload_facts.h"
#include "session/bone_overlay.h"

#include <QtCore/QSize>
#include <QtGui/QColor>
#include <rhi/qrhi.h>

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   比的是贴图自己的 alpha：只有 alpha 恰好是 0 的那一片画不上。作者写 0 就是"这一块没有面"，写大于 0 的
//   数就是"这一块有面"，边的软硬都在贴图的 alpha 里描着。材质不透明度不参与这一比：它只进最终 alpha =
//   贴图 alpha × 材质不透明度，那一格是混合的权重。这个数落在 0 与 alpha 的一格（1/255）之间，于是它只切
//   0：硬边那一片的 alpha 是 0，而软边那一片（作者写在 0 与 1 之间）不会被一个 0.5 的阈值整块丢掉。
constexpr float kAlphaTestThreshold = 0.5f / 255.0f;

//   toon ramp 的取样轴：一个坐标钉在纹理的正中一列，另一个坐标是 0.5 - 0.5·N·L，于是正对灯的表面取到 v = 0。
//   内建那十张 ramp 与标准资产自带的那三张，亮端都在 v = 0 这一侧（自上而下：顶亮底暗），正对灯的表面因此取
//   到亮的那一端；把表面送到 v = 1 会让整份明暗翻过来。
constexpr float kToonRampPinnedCoordinate = 0.5f;

//   球面 uv 的 y 符号没有出处：视空间法线的 x、y 各半格映到 uv，而 y 朝上还是朝下，反向工程出来的实现一半
//   一半（0.5 + 0.5y 与 0.5 - 0.5y）。这一支是本仓的选择，不是查到的数：翻过来，整张球面图在竖直方向上镜像
//   一次。x 没有这一处含糊（左右与 u 的方向两边一致）。
constexpr float kSphereUvYSign = -1.0f;

//   环境色抬亮基色时用几成：PMX 里几乎每个材质的环境色都是 0.5，把它整份加到每个通道上会把整张画面冲成
//   一片白（标准资产的蓝色头发会变成白色）。所以它乘的是一个份额，而不是加一份白；份额由标准资产与
//   MMD 自己的成图对照定出来（见这条常量旁边那一份读数）。
constexpr float kAmbientShare = 0.0f;

//   骨矩阵流铺成一张 RGBA32F 贴图：一具骨架的每一根骨占四格（4x4 的一条矩阵，按行的次序），最后再来四格
//   单位矩阵（它替"没有骨"那一档，与 CPU 那一侧同一行）。一行有多少格就是这一格。
//   为什么不是恒定缓冲：一条 uniform 缓冲最多 64 KiB，也就是 1024 条 mat4，而一具骨架的骨数没有这个上限
//   （标准资产里 1110 根的就有），撞上去只能拒绝画它。顶点阶段读缓冲的 SRV 在 D3D11 那一侧读出来全是 0，
//   于是这一族与形态偏移表一样走贴图：格数只受贴图边长限制（16384 列），一行 512 格时上限是两百万根骨。
constexpr std::size_t kBoneStreamColumns = 512;
//   每根骨在贴图上占几格：一条 mat4 的 16 个 float，每格 4 个。
constexpr std::size_t kBoneStreamTexelsPerBone = 4;
//   形态权重每四个一行；模型管线按这个行数声明那条 cbuffer。
constexpr std::size_t kSkinMorphRows = 256;
constexpr std::size_t kSkinMorphLimit = kSkinMorphRows * 4;
//   形态偏移表走一张 RGBA32F 纹理：一行 2048 段，第 n 段在第 n / 2048 行第 n % 2048 列。顶点着色器里那个常数
//   与它同一个数，改一处要改两处。
constexpr int kMorphHitColumns = 2048;

// 渲染到纹理核心：设备、渲染目标、一对像素、一批帧视图、一份显示选项进来，这一帧就画出去。
// 视口控件是它的第一个调用方。它不拥有调用方的渲染目标，只拥有自己建的管线、uniform 与几何 buffer。
struct RenderCoreInstance {
    //   不变的那一半：静置顶点流（每顶点 cpu_render::kViewportVertexFloats 格）与每顶点的那条蒙皮属性
    //   （cpu_render::kSkinAttributeFloats 格），以及形态的顶点偏移表。它们只在资产换的那一刻重传。
    const float *vertices = nullptr;
    std::size_t vertex_floats = 0;
    const float *skin_attributes = nullptr;
    std::size_t attribute_floats = 0;
    const float *morph_hits = nullptr;
    std::size_t morph_hit_count = 0;
    //   每拍变的那一半：骨矩阵流（每骨一行 + 最后一行单位矩阵）与形态权重，以及这一半的版本号
    //   （版本没变 = 那些字节已经在设备上）。
    const Mat4 *bone_matrices = nullptr;
    std::size_t bone_count = 0;
    const float *morph_weights = nullptr;
    std::size_t morph_weight_count = 0;
    //   这一拍每个材质的颜色那几格（材质形态算出来的那一份），一个材质一格，与材质段同数：每段材质的 uniform
    //   里那几格就是从它来的，于是换了姿态的材质颜色跟着这一拍的骨流一起换。
    const cpu_render::MaterialValues *material_values = nullptr;
    std::size_t material_value_count = 0;
    const char *bone_stream_version = nullptr;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    // 一次绘制一段；颜色来自这一段自己的 diffuse。
    const cpu_render::MaterialSegment *materials = nullptr;
    std::size_t material_count = 0;
    //   这一份实例的资产几何身份：索引流与材质段住在它里面。身份没变就命中（不重建、不重传）。
    std::size_t asset_geometry_id = 0;
    // 这个实例的贴图表与贴图的解析根（借来的，画这一帧期间有效）。
    const char *const *textures = nullptr;
    std::size_t texture_count = 0;
    const char *model_path = nullptr;
    // 装配交过来的顶点已经是世界坐标，这一格随批次一起交过来，绘制时不再次施加。
    const Mat4 *model_matrix = nullptr;
    // 装配那一批里这一实例的号，只用于拒绝里的点名。
    std::size_t index = 0;
};

// 一帧里的一条线段。世界坐标的那一份过深度（会被模型挡住），像素坐标的那一份画在最上层。
struct RenderCoreWire {
    Vec3 from;
    Vec3 to;
    float colour[3] = {1.0f, 1.0f, 1.0f};
};

struct RenderCoreFrame {
    // 渲染目标那一对像素，即视口矩形。
    QSize pixels;
    // projection 乘 view，行主序，与着色器里 row_major mul(viewproj, p) 同一约定；view 自己与相机 eye 位置
    // 走同一份对齐（高光要的那一支"表面指向相机"由 eye 与那一格的世界坐标算）。
    Mat4 view_projection;
    Mat4 view;
    Vec3 eye;
    std::vector<RenderCoreInstance> instances;
    // 实例那一格借出去的贴图表指向这里：帧活多久，这些指针表就活多久。
    std::vector<std::vector<const char *>> texture_tables;
    // 世界坐标的线：网格与坐标轴。
    std::vector<RenderCoreWire> in_world;
    //   世界线那一族的身份（显示声明）：变了才重建那一条线，没变就留着上一拍那一份。
    std::size_t world_line_identity = 0;
    //   这一批的身份：账与读数按它说"这是哪一批"（顶点流本身按资产几何的身份决定传不传）。
    std::string batch_identity;
    // 像素坐标的线（左上角原点、y 向下）：手柄，不写也不看深度。
    std::vector<RenderCoreWire> on_screen;
    //   骨骼叠加层的事实：为空 = 这一帧不画这一层。逻辑像素到设备像素的那一个比例也在这一格里
    //   （离屏那一帧是 1，窗口那一侧是渲染目标 / 控件那一对）。
    mmdm::values::BoneOverlayFacts bone_overlay;
    float bone_overlay_scale = 1.0f;
    //   这一批按部位染色：每一段材质画成它自己那个组号的颜色。它是这一批的输入，不是显示声明的一格，所以
    //   两个调用方都明写它（窗口那一路写 false，见 gui/viewport.cpp），每段材质的 uniform 才有东西可比。
    bool part_colours = false;
};

struct RenderCoreDisplay {
    // 清屏色由调用方给，核心不留第二份颜色字面量。
    QColor clear_colour;
};

// 一帧走到设备上的那三段各自的价钱，微秒，由核心自己计：调用方据此说这一拍花在哪一段。三段不重叠——
// 上传只把这一拍变脏的字节与贴图铺进更新批，交接并提交只把这一批交给绘制处、把排队的更新送进设备，绘制
// 只把这一帧记进调用方的目标。调用方不要这一份读数时核心不读钟。
struct RenderCoreCost {
    double hand_over_us = 0.0;
    double upload_us = 0.0;
    double draw_us = 0.0;
};

class RenderCore {
  public:
    // 这一次上传的账；身份不在这里，那是调用方自己那一批的事。
    struct Upload {
        std::size_t instances = 0;
        //   不变的那一半（整条静置顶点流与索引流）：只在资产换的那一刻传。
        std::size_t vertex_bytes = 0;
        std::size_t index_bytes = 0;
        //   每拍变的那一半：骨矩阵流与形态权重。这一批每拍真的动的是这两格。
        std::size_t bone_matrix_bytes = 0;
        std::size_t morph_weight_bytes = 0;
        //   这一拍有几段材质画的是 1x1 品红（贴图解不开）：它只在这一拍是一个事实，不是表里的一行。
        std::size_t marker_segments = 0;
        //   这一拍新建了几个缓冲、传了多少字节、凭什么跳过。
        values::UploadFacts facts;
    };

    RenderCore() = default;
    ~RenderCore();
    RenderCore(const RenderCore &) = delete;
    RenderCore &operator=(const RenderCore &) = delete;

    //   cost 收这一段自己的价钱；nullptr = 调用方不要这个读数。
    bool prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display, std::string *failure,
                 RenderCoreCost *cost = nullptr);
    //   log 收这一帧里画不出来的那几张贴图（每材质一行，同一帧里只报一次）；nullptr = 调用方不要这些行。
    bool upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded, std::string *failure,
                std::vector<std::string> *log = nullptr, RenderCoreCost *cost = nullptr);
    //   failure 收这一帧没能画出去的那一句（设备的更新批全在用的时候就是它）；能画、或者没有可画的，都是 true。
    bool draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, std::string *failure,
              RenderCoreCost *cost = nullptr);
    void release();

    bool ready() const { return ready_; }
    //   骨骼叠加层每拍自己数的账（它画了几次、重建了几次、展开了几个顶点、两块动态缓冲有多大）。
    const BoneOverlayReading &bone_overlay_reading() const { return bone_overlay_.reading(); }
    //   The device-level resources (pipelines, samplers, the texture table) belong to one device and one
    //   render target: they stay valid until either of those changes, and a new batch of geometry does not
    //   touch them.
    bool prepared_for(QRhi *graphics, QRhiRenderTarget *target) const {
        return ready_ && graphics_ == graphics && target_ == target;
    }
    QRhiGraphicsPipeline *pipeline() const { return model_pipelines_.cells[0][0]; }
    const RenderCoreDisplay &display() const { return display_; }

  private:
    void drop_geometry();
    //   设备那一层（相机与像素的两条 uniform、两种着色资源、四格管线、世界线与手柄的缓冲、骨骼叠加层、
    //   贴图表）跟着一台设备走：换设备时整份放下，再按新设备重建。
    void drop_device_layer();

    QRhi *graphics_ = nullptr;
    QRhiRenderTarget *target_ = nullptr; // 借来的，不释放
    RenderCoreDisplay display_;
    QRhiBuffer *uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *shader_resources_ = nullptr;
    // 模型管线的着色资源布局要一份"有一段材质"的样子，建管线时还不知道这一帧有几段：这一份占位。
    QRhiBuffer *placeholder_material_buffer_ = nullptr;
    QRhiShaderResourceBindings *placeholder_material_resources_ = nullptr;
    //   模型管线的布局里还有"一条骨矩阵流、一条形态权重、一条形态偏移表"这几格：同样只给布局看。
    QRhiTexture *placeholder_bone_texture_ = nullptr;
    QRhiBuffer *placeholder_morph_weight_buffer_ = nullptr;
    QRhiTexture *placeholder_morph_hit_texture_ = nullptr;
    //   一台设备一张贴图表：白 = 没挂贴图、品红 = 挂了解不开，两张标记与采样器都随它一起建、一起删。
    TextureTable textures_;
    // 一帧的每段材质 uniform 与逐段的着色资源（绘制时只切换这一族）。
    QRhiBuffer *material_buffer_ = nullptr;
    std::vector<QRhiShaderResourceBindings *> material_resources_;
    //   每段材质 uniform 里形态改不了的那几格（阈值、标记、toon 轴、球面、染色），结构重建时算一次留在这里：
    //   每拍只把颜色那几格换掉再整段传上去，不必再问一遍贴图。
    std::vector<float> material_static_cells_;
    //   模型管线的四格：[剔除 / 不剔除][不透明 / 半透明]。同一份 srb 布局、同一份着色器，只差剔除与
    //   "深度写开不开、混合开不开"；绘制时按段自己的字段挑一格。
    struct ModelPipelines {
        QRhiGraphicsPipeline *cells[2][2] = {{nullptr, nullptr}, {nullptr, nullptr}};
    };
    ModelPipelines model_pipelines_;
    QRhiGraphicsPipeline *model_pipeline(bool culling_disabled, bool translucent) const;
    // 世界的那些线（网格与坐标轴）读上面那一份相机；手柄那一份读像素矩阵，于是两处各有一份 uniform。
    QRhiBuffer *pixel_uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *pixel_shader_resources_ = nullptr;
    QRhiGraphicsPipeline *world_wire_pipeline_ = nullptr;
    QRhiGraphicsPipeline *screen_wire_pipeline_ = nullptr;
    QRhiBuffer *world_wire_buffer_ = nullptr;
    std::uint32_t world_wire_vertices_ = 0;
    QRhiBuffer *screen_wire_buffer_ = nullptr;
    //   骨骼叠加层：模板 + 每骨一份实例，它自己的管线、uniform 与两块动态顶点缓冲。
    BoneOverlayLayer bone_overlay_;
    //   一份实例在设备上的那几族缓冲：不变的那一半按资产几何的身份命中，每拍变的那一半按版本号命中。
    struct InstanceBuffers {
        QRhiBuffer *vertices = nullptr;
        QRhiBuffer *attributes = nullptr;
        QRhiTexture *morph_hits_texture = nullptr;
        QRhiTexture *bone_stream_texture = nullptr;
        QRhiBuffer *morph_weights = nullptr;
        std::size_t asset_geometry_id = 0;
        std::size_t vertex_bytes = 0;
        std::size_t attribute_bytes = 0;
        std::string bone_stream_version;
    };
    std::vector<InstanceBuffers> skinned_;
    //   骨矩阵流铺成贴图时那一段满行的字节：一拍的暂存，容量留着，一拍只改它的内容。
    std::vector<float> bone_stream_scratch_;
    std::vector<QRhiBuffer *> index_buffers_;
    std::vector<std::uint32_t> index_counts_;
    //   上一拍每一份实例用的资产几何身份：身份没变就命中（材质段那一族按它决定重建与否）。
    std::vector<std::size_t> asset_geometry_ids_;
    //   这台设备的 NDC 把 y 朝哪儿：交给着色器的相机矩阵与像素矩阵按它镜像（着色器两个后端同一份）。
    bool y_up_in_ndc_ = true;
    //   上一拍世界线那一族的身份。
    std::size_t world_line_identity_ = 0;
    //   上一拍画过的品红有几段：不为零，这一拍就再去问一遍那几个文件，逐段的着色资源不命中。
    std::size_t markers_in_last_batch_ = 0;
    //   上一拍按部位染色了没有：这一段材质的 uniform 里装着颜色，换一种说法就是另一批 uniform。调色板是这一份
    //   可执行文件里钉死的一张表、组号来自资产几何（已经在上一行那个身份里），所以这一格加上资产几何的身份就是
    //   整份 uniform 的全部输入——少这一格，同一次运行里第二次调用会拿到第一次的颜色。
    bool part_colours_in_last_batch_ = false;
    bool ready_ = false;
};

} // namespace gui
} // namespace mmdm
