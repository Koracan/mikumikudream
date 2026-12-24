
module;

#include <cstdint>
#include <string>
#include <cstddef>
#include <vector>
#include "core/display_options.h"
#include <functional>
#include <map>
#include <memory>
#include <mutex>

export module mmdm.cpu_render;

import mmdm.types;
import mmdm.math;

export namespace mmdm {
namespace cpu_render {

// PMX 的球面模式原值：0 关、1 乘算、2 加算、3 subtexture（各家实现对它的算式互相矛盾）。
constexpr int kSphereModeOff = 0;
constexpr int kSphereModeMultiply = 1;
constexpr int kSphereModeAdd = 2;
constexpr int kSphereModeSubTexture = 3;

// 一个材质里形态能改写的那几格：材质色与不透明度、环境色、高光色与它的幂。它与资产里那几格同一个来源，
// 由求值算了形态之后交给渲染器；形态改不了的（贴图槽、剔除、球面模式、边）留在 MaterialSegment 里。
// 三格都是四个 float：着色器的 MaterialValues 块就是三个 vec4，高光色与它的幂挤在第三格里。
struct MaterialValues {
    float diffuse[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float ambient[4] = {0.0f, 0.0f, 0.0f, 0.0f};
    float specular[4] = {0.0f, 0.0f, 0.0f, 0.0f};
};
static_assert(sizeof(MaterialValues) == 3 * 4 * sizeof(float),
              "the shader reads the material values as three float4s, so the three cells have to be tight");

// 一条材质段：PMX 的材质就是索引流里一段连续区间。
struct MaterialSegment {
    std::uint32_t index_offset = 0; // 以索引（不是三角形）为单位，与资产的索引数同单位
    std::uint32_t index_count = 0;
    float edge_colour[3] = {0.0f, 0.0f, 0.0f};
    float edge_size = 0.0f;
    // 贴图槽：-1 = 没挂，否则是指向这一实例贴图表的下标。
    int diffuse_texture = -1;
    int sphere_texture = -1;
    int toon_texture = -1;
    // PMX 的球面模式原值，取值见上面那四个常量。
    int sphere_mode = kSphereModeOff;
    bool toon_is_shared = true;
    bool culling_disabled = false;
    bool edge_enabled = false;
    // 名字只给读数用，两个渲染器都不读它。
    std::string name;
};

}
}

export namespace mmdm {
namespace cpu_render {

constexpr int kViewportVertexFloats = 8;
constexpr int kViewportVertexStride = kViewportVertexFloats * 4;

//   一个顶点蒙皮之前的那条属性：四格骨下标、四格权重、一格蒙皮种类（与资产的骨类型同一个号）、
//   一格它有几条骨权重、两格形态偏移表里的那一段（起点与条数），以及 SDEF 的三格（中心与两个偏移）。
constexpr int kSkinAttributeFloats = 21;
//   一个顶点最多挂几条骨（与资产那一边的 kMaxVertexBoneWeights 是同一个数）。
constexpr int kMaxSkinBones = 4;
constexpr int kSkinAttributeStride = kSkinAttributeFloats * 4;
constexpr int kSkinAttributeBonesCell = 0;
constexpr int kSkinAttributeWeightsCell = 4;
constexpr int kSkinAttributeKindCell = 8;
constexpr int kSkinAttributeWeightCountCell = 9;
constexpr int kSkinAttributeMorphStartCell = 10;
constexpr int kSkinAttributeMorphCountCell = 11;
constexpr int kSkinAttributeSdefCenterCell = 12;
constexpr int kSkinAttributeSdefOffset0Cell = 15;
constexpr int kSkinAttributeSdefOffset1Cell = 18;

//   形态的顶点偏移表按顶点聚成一条：第 v 个顶点的那几段是那两格点名的一段，每一段四格
//   （形态号、偏移 xyz），先后就是资产声明它们的先后。
constexpr int kMorphHitFloats = 4;

extern const char *const kViewportVertexFormat;

}
}

export namespace mmdm {
namespace cpu_render {

//   蒙皮要读的全部东西，一半每拍不变、一半每拍都变：
//   - 不变的那一半是静置顶点流（位置 / 法线 / uv）与每顶点的那条蒙皮属性（骨下标、权重、种类、SDEF 三格、
//     形态偏移表里的那一段），以及形态的顶点偏移表本身。它们按资产说，一帧里不许再变。
//   - 每拍变的那一半是骨矩阵流（每骨一行，最后一行是单位矩阵，替"没有骨"那一档）与每个形态一格的权重。
//   两个渲染器各持一份同样的来源：CPU 这一侧逐顶点算，GPU 那一侧把同样两半交给顶点着色器。
struct SkinSource {
    const float *rest = nullptr;
    const float *attributes = nullptr;
    std::size_t vertex_count = 0;
    //   形态的顶点偏移表：每一段 kMorphHitFloats 格（形态号、偏移 xyz）。
    const float *morph_hits = nullptr;
    const Mat4 *bone_matrices = nullptr;
    std::size_t bone_count = 0;
    const float *morph_weights = nullptr;
    std::size_t morph_weight_count = 0;
};

//   把一个实例的静置网格蒙成世界坐标的位置与法线（uv 不参与蒙皮）。算式与加法顺序是唯一的：
//   CPU 这一条路逐顶点跑，GPU 那条路在顶点着色器里跑同一份算式。
//
//   which / count 非空时只蒙列出来的那几个顶点，而且两个容器原样留着（调用方自己定好长）：一个顶点挨不着别人，
//   所以"蒙一部分"与"蒙全部再挑出来"逐位相同，省下的只是没动的那几万个顶点。
void skin_vertices(const SkinSource &source, std::vector<Vec3> *positions, std::vector<Vec3> *normals,
                   const std::uint32_t *which = nullptr, std::size_t count = 0);

}
}

export namespace mmdm {
namespace cpu_render {

//   两个渲染器的名字（闭集）：会话那一格、render_frame 的参数表与渲染器表都读这里。
constexpr const char *kCpuRendererName = "cpu";
constexpr const char *kGpuRendererName = "gpu";

struct LineSegment {
    Vec3 from;
    Vec3 to;
    float colour[3];
};

//   借来的指针，调用期间有效。装配交出的这一份实例有两半：不变的那一半（静置网格、蒙皮属性、形态偏移表、
//   索引流、材质段）与每拍变的那一半（骨矩阵流、形态权重、材质颜色）。蒙皮由渲染器自己做：顶点流是渲染器
//   算出来的，不是装配交下来的。
struct RenderInstanceView {
    //   静置顶点流（每顶点 kViewportVertexFloats 格：位置 / 法线 / uv）与每顶点的那条蒙皮属性。
    const float *vertices = nullptr;
    std::size_t vertex_count = 0;
    const float *skin_attributes = nullptr;
    //   形态的顶点偏移表（每一段 kMorphHitFloats 格：形态号、偏移 xyz）。
    const float *morph_hits = nullptr;
    std::size_t morph_hit_count = 0;
    //   这一拍变的那一半：每骨一行的骨矩阵流（最后一行是单位矩阵）与每个形态一格的权重。
    const Mat4 *bone_matrices = nullptr;
    std::size_t bone_count = 0;
    const float *morph_weights = nullptr;
    std::size_t morph_weight_count = 0;
    //   这一拍每个材质的颜色那几格（材质形态算出来的那一份），一个材质一格，与材质段一一对应。
    const MaterialValues *material_values = nullptr;
    std::size_t material_value_count = 0;
    //   这一拍那一半的版本号：它没变 = 这一份的骨矩阵流已经在设备上（核心按它决定传不传）。
    const char *bone_stream_version = nullptr;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    //   这一份实例的资产几何身份：索引流与材质段住在它里面。身份没变就命中（不重建、不重传）；
    //   0 = 这一批没有资产几何身份，于是哪些字节都没得命中。
    std::size_t asset_geometry_id = 0;
    // 这个实例的材质段：gpu 按段逐段画，cpu 一个字段都不读（它按中性灰画）。
    const MaterialSegment *materials = nullptr;
    std::size_t material_count = 0;
    // 这个实例的贴图表与贴图的解析根，原样带过去。
    const char *const *textures = nullptr;
    std::size_t texture_count = 0;
    const char *model_path = nullptr;
};

//   一份实例那两半就是蒙皮的来源：两个渲染器从这里取同一份，于是"蒙成什么样"只有一处说得清。
inline SkinSource skin_source_of(const RenderInstanceView &instance) {
    SkinSource source;
    source.rest = instance.vertices;
    source.attributes = instance.skin_attributes;
    source.vertex_count = instance.vertex_count;
    source.morph_hits = instance.morph_hits;
    source.bone_matrices = instance.bone_matrices;
    source.bone_count = instance.bone_count;
    source.morph_weights = instance.morph_weights;
    source.morph_weight_count = instance.morph_weight_count;
    return source;
}

}
}

export namespace mmdm {
namespace values {

//   一个非骨控制器在这一层上的那一份：名字是它的身份（0029），位置是它这一帧的世界位置。
struct BoneOverlayControllerFacts {
    std::string name;
    Vec3 position;
};

//   一根骨交给绘制处的那几格：头位置、朝子骨的那一点（没有子骨时只有轴）、能不能平移、IK 两档。
struct BoneOverlayBoneFacts {
    //   骨架里的号：拾取、选中组与"主选中是哪一根"读的都是这同一个号。
    int bone = -1;
    Vec3 head;
    Vec3 child_head;
    bool has_child = false;
    Vec3 axis;
    //   资产写下的那一根轴（PMX 的固定轴位）：它只换中间那块记号，形状仍只读能不能平移。
    bool fixed_axis = false;
    bool movable = false;
    bool ik_bone = false;
    bool ik_link = false;
};

//   相机图形里那个圆点：屏幕常数大小（与标记同一处声明），画在场景相机的注视点上。它住在这一层，
//   因为这一层就是"屏幕常数、画在最上面"的那一层；视锥不是它的一部分（见下面那一格 frustum）。
struct BoneOverlayCameraGaze {
    bool drawn = false;
    bool selected = false;
    Vec3 look_at;
};

//   一层的事实：每根骨的那几格，加上整组的一份（哪几根标成选中、主选中是哪一根）与本拍自己数出来的那几格。
struct BoneOverlayFacts {
    std::vector<BoneOverlayBoneFacts> bones;
    //   这一层上的非骨控制器：每一条控制器轨道一个标记，形状与能平移的骨相同。
    std::vector<BoneOverlayControllerFacts> controllers;
    //   整组选中里被画出来的那几个号：被滤掉的骨不在这一层，也不算标成选中。
    std::vector<int> selected;
    //   选中的那一个控制器（名字；空 = 没有控制器被选中）。
    std::string selected_controller;
    //   场景相机的注视点圆点（drawn=false = 这一帧不画它）。
    BoneOverlayCameraGaze gaze;
    //   场景相机的视锥：世界里的线段，带深度、会被模型挡住——这一层里唯一过深度的那一半。空 = 这一帧不画它。
    std::vector<cpu_render::LineSegment> frustum;
    int main = -1;
    int drawn = 0;
    int filtered = 0;
    int circles = 0;
    int squares = 0;
    //   画了叉的那几根（固定轴的骨）：它们没有中间那块实心，于是 crosses 与 solids 加起来才是画出来的标记数。
    int crosses = 0;
    int solids = 0;
    int cone_lines = 0;
    int ik_fills = 0;
    int ik_bones = 0;
    int ik_links = 0;
    //   非空 = 这一层被拒了（只有那条荒唐值上界会写这一格）。
    std::string refusal;
};

}
}

export namespace mmdm {
namespace cpu_render {

struct RenderRequest {
    int width = 0;
    int height = 0;
    Mat4 view;
    Mat4 projection;
    //   相机在世界空间里的位置（高光那一项要的那一支"表面指向相机"由它算）；两个渲染器里只有 gpu 读它。
    Vec3 eye;
    std::vector<RenderInstanceView> instances;
    DisplayOptions display;
    //   这一帧的骨骼叠加层事实（骨标记、控制器、相机图形）：装配交出来的那一份，gpu 按它画，cpu 一个字段都不读。
    //   空 = 这一帧没有那一层。它是借来的，调用期间有效。
    const mmdm::values::BoneOverlayFacts *bone_overlay = nullptr;
    //   这一次按部位染色：每一段材质画成它的组自己的颜色（cpu_render/part_colours.h 那唯一一份调色板），
    //   不采贴图、不打光。它是调用方的选择，不是显示声明的一格，所以窗口那一路每一位都明写 false。
    bool part_colours = false;
};

//   这一版为这些图建过几次东西：整台宿主的一生，不是这一张的。建不起设备的渲染器把它们留在 0 上
//   （它确实一个也没建），所以这一格不随渲染器换形状。
struct RenderFacts {
    std::size_t devices = 0;
    std::size_t targets = 0;
    std::size_t pipelines = 0;
    //   资产几何（索引流）真的传上设备的那几张：同一台设备同一份资产只该有这么一张。
    std::size_t static_geometry_uploads = 0;
    //   骨骼叠加层那一拍自己的三格：画了几次、重建了几次、两块动态缓冲多大。
    std::size_t bone_overlay_beats = 0;
    std::size_t bone_overlay_rebuilds = 0;
    std::size_t bone_overlay_capacity_bytes = 0;
};

struct RenderImage {
    bool ok = false;
    std::string problem;
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
    RenderFacts facts;
    //   这一张图的那一拍新建了几条每拍缓冲（骨矩阵流与形态权重）、传了多少骨矩阵字节：每拍重建还是复用由
    //   这两格读，不是后端名。
    std::size_t created_beat_buffers = 0;
    std::size_t uploaded_bone_matrix_bytes = 0;
    //   画这一帧时说不出口的那些事（一行一条，已成形如 [WARN] ... 的那一句）：调用方把它搬进答案里。
    std::vector<std::string> log;
    //   这一次是哪一块设备画的（空 = 这个渲染器建了设备才说得出来，由它自己的两格说）。
    std::string backend;
    std::string adapter;
};

// 按值放进一张向量，所以只装可拷贝的东西。
struct Renderer {
    std::string name;
    std::string backend;
    std::string adapter;
    std::function<RenderImage(const RenderRequest &)> render;
    //   这一个渲染器画不画得出按部位染色的那一份：cpu 只画中性灰，gpu 读那一份调色板。问这一格而不是问名字，
    //   "这一版有没有这个渲染器"与"它认不认这一格"于是各说各的。
    bool draws_part_colours = false;
    //   空 = 此刻兑现得了；非空 = 一句具名理由。空函数 = 只由"这一版有没有它"回答（cpu 就是这样）。
    std::function<std::string()> why_it_cannot_draw_now;
};

} // namespace cpu_render
} // namespace mmdm

export namespace mmdm {
namespace cpu_render {

std::vector<Renderer> cpu_renderers();

class RendererRegistry {
  public:
    static RendererRegistry &instance();

    bool add(const Renderer &renderer);
    const Renderer *find(const std::string &name) const;
    std::vector<std::string> names() const;
    //   空串 = 能画；非空 = 一句具名理由（表里没有这个名字，或它自己说这一刻起不来）。
    //   会话那一格与 render_frame 都问这里，两处各判一次就会漂成两个结论。
    std::string why_not_available(const std::string &name) const;

  private:
    std::map<std::string, Renderer> renderers_;
};

} // namespace cpu_render
} // namespace mmdm

export namespace mmdm {
namespace cpu_render {

// 世界坐标的一条线段。网格与坐标轴的线段只在这一处生成。
std::vector<LineSegment> overlay_segments(const DisplayOptions &display);

// 这一族线段（网格与坐标轴）的身份：只有这两个开关在里面。没变就留着上一拍那一份线，变了才重建。
std::size_t world_line_identity_of(const DisplayOptions &display);

// 三角形加深度缓冲，无背面剔除，两面 lambert，无多重采样；网格与坐标轴开深度测试。
RenderImage raster_frame(const RenderRequest &request);

} // namespace cpu_render
} // namespace mmdm

export namespace mmdm {
namespace cpu_render {

// RGBA8 进，RGB8 的 PNG 出。同一份像素给出同一串字节。
bool write_png_rgb8(const std::string &path, int width, int height, const std::vector<std::uint8_t> &rgba8,
                    std::string *problem);

} // namespace cpu_render
} // namespace mmdm

export namespace mmdm {
namespace cpu_render {

// 解开的像素一律自上而下（第 0 行是图的最上面那一行）：TGA 的原点与 BMP 的高度的两种取值都在解码时归一化。
struct DecodedImage {
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
};

//   一张图最多带多少字节：超过它的文件连解都不解。这是"这份文件要吃掉多少内存"的唯一一个数——贴图缓存与
//   设备贴图都按它对齐，宿主的图形栈也把它的分配上限调到这里——所以一道解压炸弹要过的是这一道闸，不是别人
//   自己那一份（实测最大的一份是 15770x6308 的丝袜贴图，380 MB）。
constexpr std::int64_t kPictureBytesCeiling = 512LL * 1024 * 1024;

// 宿主自带的那一份（界面层的图形栈认得 png 与 jpeg）。没有界面层的那一版注册空函数，于是那两种格式对它
// 是一句具名拒绝，而不是一段猜出来的像素。
using HostImageDecoder = bool (*)(const std::string &path, DecodedImage *out, std::string *why);

void set_host_image_decoder(HostImageDecoder decoder);

// 空 = 解开了；非空 = 一句具名理由（点名格式、位深与为什么拒绝，并点名文件）。
bool decode_image_file(const std::string &path, DecodedImage *out, std::string *why);

} // namespace cpu_render
} // namespace mmdm

export namespace mmdm {
namespace cpu_render {

// 一张解开的贴图，或者它解不开的那一句理由。像素按身份缓存，跨帧、跨设备共享。
struct TexturePixels {
    bool ok = false;
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
    // 非空 = 一句为什么解不开（点名文件）。
    std::string problem;
};

// 贴图路径的解析根是这个实例的模型文件所在的目录：PMX 里写的是相对路径，反斜杠与斜杠都要认。
std::string resolve_texture_path(const std::string &model_path, const std::string &texture_path);

//   解开的像素留多久：留到这一份预算用完为止，再往后从最久没有被问到的那一张开始放手。设备上那一份才是画
//   面读的东西，这一份只省下一次重解，所以它不需要装下整份资产（实测最大的两份是 380 MB 与 256 MB，一次
//   预算给不了它们全都留在手里，也不该给）。
constexpr std::size_t kPixelBudgetBytes = 256 * 1024 * 1024;

// 身份 = 绝对路径 + 文件大小 + 修改时间（不算内容摘要）：文件被换掉、改时间或换大小就重解一次。
class TextureCache {
  public:
    static TextureCache &instance();

    //   交回来的是这一份自己的一份：缓存放手以后，还握着它的人读的仍然是它（一份像素的寿命是等到最后一个
    //   读者放手，不是等到表里那一格走了）。
    std::shared_ptr<const TexturePixels> load(const std::string &absolute_path);

  private:
    struct Entry {
        long long size = -1;
        long long modified = -1;
        std::shared_ptr<const TexturePixels> pixels;
        std::size_t bytes = 0;
        unsigned long long asked = 0;
    };
    void forget_beyond_budget();

    mutable std::mutex mutex_;
    std::map<std::string, Entry> entries_;
    std::size_t bytes_ = 0;
    unsigned long long clock_ = 0;
};

} // namespace cpu_render
} // namespace mmdm

export namespace mmdm {
namespace cpu_render {

//   一种颜色就是三个字节：图是 RGB8，答案里那三个整数是它的原样，着色器按它除以 255 取那一格。
struct PartColour {
    std::uint8_t red = 0;
    std::uint8_t green = 0;
    std::uint8_t blue = 0;
};

//   The palette a vertex-side part is painted in: one fixed table of triples that stay apart from each other on screen
//   and from the background grey, so that two patches of the same picture can be told apart by the eye and by a pixel
//   reading. A group past the last entry wraps around, because what a group needs is a function of its index and not a
//   hash - a hash would let two groups come out the same colour, and then the table could not say which is which.
constexpr PartColour kPartColours[] = {
    {230, 25, 75},  {60, 180, 75}, {0, 130, 200},  {245, 130, 48}, {145, 30, 180}, {0, 200, 200},
    {210, 245, 60}, {128, 0, 0},   {170, 110, 40}, {0, 0, 128},    {128, 128, 0},  {250, 190, 190},
};

constexpr std::size_t kPartColourCount = sizeof(kPartColours) / sizeof(kPartColours[0]);

//   The colour of one group: the one function both the picture and the table in the answer read, so a patch and the row
//   naming it cannot be coloured from two places.
inline PartColour part_colour_of(std::size_t group) { return kPartColours[group % kPartColourCount]; }

}
}
