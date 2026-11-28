#pragma once

#include <rhi/qrhi.h>

#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {
struct TexturePixels;
}
namespace gui {

//   挂着但解不开的那一格画成这个颜色：1x1 贴图上的字节与着色取的那三格是这一份常量的两个读者。
//   它绕开材质的漫反射色——深色材质乘上来会把标记乘成一团近黑，"哪一块坏了"就不再是一眼可见的。
constexpr std::uint8_t kMarkerRgba[4] = {255, 0, 255, 255};

//   toon ramp 的替代：PMX 的共享 toon 那一格是 0..9 的内建编号（盘上没有文件），没挂 toon 的材质也没有 ramp。
//   两者都用这张程序生成的渐变，它沿 v 从亮到暗，列只有一格。低端不是纯黑：标准资产带的三张 ramp 的暗端
//   分别是 194、202、225（都是黑之上留了一档），替身取这条带子的下沿 200，背光的那一面因此仍然看得见
//   它自己的材质色；取 51 那种暗端会把没有 toon 的那几个材质（脸、眼、腮、发影、镜片、翅膀）压成半黑。
constexpr int kGeneratedRampRows = 64;
constexpr std::uint8_t kGeneratedRampFloor = 200;

//   一台设备一张贴图表：解析后的绝对路径 -> 一张 RGBA8 纹理，采样器只有一份（线性过滤、wrap 寻址、
//   不生成 mipmap）。整张表按"这一轮材质段问过谁"活着：一轮问完，没被问到的那些格子连同它们的设备贴图一起
//   走（模型关掉了，它那几张就不该还在显存里），设备释放时整张一起删。
class TextureTable {
  public:
    struct Lookup {
        QRhiTexture *texture = nullptr;
        // 非空 = 这张贴图解不开（画的是 1x1 品红），这一句点名为什么。
        std::string problem;
        // true = 这一格贴图是"解不开"的替代品：着色时基色取标记色本身，不乘材质色。
        bool marker = false;
    };

    TextureTable() = default;
    ~TextureTable();
    TextureTable(const TextureTable &) = delete;
    TextureTable &operator=(const TextureTable &) = delete;

    bool prepare(QRhi *graphics, std::string *failure);
    //   解不开的一格画成 1x1 品红，并带着那一句为什么；它不进这张表，下一次问的是同一份文件。
    Lookup acquire(QRhiResourceUpdateBatch *batch, const std::string &model_path, const std::string &texture_path,
                   std::string *failure);
    //   一轮材质段的边界：逐段建着色资源之前开一轮，建完关一轮。这一轮一次也没被问到的格子在这一轮走掉。
    void begin_round();
    void end_round();
    //   这一帧没有一段材质要画（模型都关掉了）：表里一格也留不住。
    void release_entries();
    //   上一拍铺进更新批的那几份像素可以让它们走了：那一批已经交给了设备，暂存里的是它自己的一份。
    void drop_uploaded_pixels();
    void release();

    QRhiTexture *white() const { return white_; }
    QRhiSampler *sampler() const { return sampler_; }
    //   程序生成的那条渐变与它自己的采样器：寻址夹取，于是 v = 1 落在最亮那一行上，不会绕回最暗那一行。
    QRhiTexture *generated_ramp() const { return ramp_; }
    QRhiSampler *ramp_sampler() const { return ramp_sampler_; }
    //   两张浮点表（骨矩阵流与形态偏移表，都是一张 RGBA32F，只经 texelFetch 读）那一份采样器：Nearest + 夹取。
    //   它不采这两张表，但布局里那两格各要一个采样器，而 32 位浮点的线性过滤在 Vulkan 上是可选的，借贴图那张
    //   Linear+Repeat 会变成随卡而定。
    QRhiSampler *float_table_sampler() const { return float_table_sampler_; }

  private:
    bool upload_built_in_textures(QRhiResourceUpdateBatch *batch, std::string *failure);
    void release_textures();

    QRhi *graphics_ = nullptr;
    QRhiSampler *sampler_ = nullptr;
    QRhiSampler *ramp_sampler_ = nullptr;
    QRhiSampler *float_table_sampler_ = nullptr;
    QRhiTexture *white_ = nullptr;
    QRhiTexture *magenta_ = nullptr;
    QRhiTexture *ramp_ = nullptr;
    bool built_ins_uploaded_ = false;
    //   一格记着它最后一次是在第几轮被问到的：轮次变了就是这一轮没人读它。
    struct Entry {
        QRhiTexture *texture = nullptr;
        unsigned long long round = 0;
    };
    std::map<std::string, Entry> entries_;
    unsigned long long round_ = 0;
    //   这一拍交给设备的像素：更新批交出去之前它们还在批里（批拿的是这几份字节的指针，不是副本）。
    std::vector<std::shared_ptr<const cpu_render::TexturePixels>> uploaded_pixels_;
};

} // namespace gui
} // namespace mmdm
