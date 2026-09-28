// 票 14：视口的命令行外壳（--viewport-dump / --viewport-render / --rhi-probe）。
//
// 为什么要这三种模式（而不是"一个开关"）：视口有两半，两半的**验证方式**不同（详见 viewport.h 与
// viewport_scene.h）：
//   * --viewport-dump <file.json> —— **数据路径**的无头出口。不建任何 Qt 对象、不需要窗口，
//     把"它实际会拿去上传的那份数据"（相机语义参数 + view/projection、每实例的实例变换与矩阵、
//     顶点数/三角形数、顶点值、**上传字节的 sha256 指纹**）写成 JSON；
//   * --viewport-render [--viewport-shot <png>] —— **渲染路径**：真窗口 + QRhiWidget，
//     initialize() 里断言 D3D11 + 真 GPU 设备，rc 由断言决定；给 --viewport-shot 就再存一张
//     grabFramebuffer() 的 PNG（D3D11 画出来的那张图，这是唯一能"看见"RHI 结果的路）；
//   * --rhi-probe —— 无头探针：offscreen 下 QRhiWidget 拿不到 RHI，
//     所以"请求的后端不可用 ⇒ 必须失败"这条反证的**无头**版本走它（判定与视口共用同一份实现）。
//
// 三种模式都接受同一批数据参数（--model/--motion/--camera/--frame/--start/--viewport-size/
// --instances/--viewport-print-vertices）与同一个后端参数 --rhi <name>（或用 $MMDM_RHI_BACKEND，
// 那是测试/反证的显式入口）。
#pragma once

#include "gui/viewport_rhi.h"
#include "gui/viewport_scene.h"

#include <QImage>
#include <QString>

#include <string>

namespace mmdm {
namespace gui {

// 两个实例的默认摆放：实例 1 沿 x 平移 +12（MMD 单位；默认相机（distance -45 / fov 30 / 1280x800）
// 的水平半宽约 15 个单位，所以 +12 能让她**出现在同一张画面里**，而不是出画）。
// 它**不是**藏在实现里的默认值 ——
// --help、日志与 dump 的 JSON 里都写着它（票面：两个实例各自摆位）。
constexpr const char *kDefaultInstancesSpec = "1:t=12,0,0";

enum class ViewportMode { None, Dump, Render, RhiProbe };

struct ViewportArgs {
    bool requested = false;         // 命令行里真的有本票的三个模式开关之一
    bool help = false;              // --help 优先
    bool error = false;             // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    ViewportMode mode = ViewportMode::None;
    QString dump_path;              // --viewport-dump <file.json>（渲染模式也可给：把同一份数据写出来）
    QString shot_path;              // --viewport-render --viewport-shot <png>
    ViewportSceneRequest scene;     // 数据参数
    RhiRequest request;             // 后端请求（--rhi / $MMDM_RHI_BACKEND / 默认 d3d11）
};

// 认「视口模式」这一组参数。三条纪律与票 28 的截图解析**同一条**：
//   * 三个模式开关**一个都不在**命令行里时它**完全不管**命令行（既有形状一个字都不变）；
//   * 接管之后与别的模式（--version/--self-test/--smoke-test/--python/--screenshot）互斥 ⇒ rc=1 并点名；
//   * 未知参数 ⇒ rc=2（与主循环同码）。
ViewportArgs parse_viewport_args(int argc, char **argv);

// --help 里那一段（与 main.cpp 的用法文本拼在一起）。
std::string viewport_usage_text();

// 执行（按 mode 分派；需要 Qt 的模式自己建 QApplication）。返回值就是进程退出码。
int run_viewport_mode(const ViewportArgs &args, int argc, char **argv);

// ★ 票 18：把 QRhiWidget::grabFramebuffer() 的那张图存成 PNG ★
// 它原来是本文件 .cpp 里匿名 namespace 的私有实现（票 14 的 --viewport-shot）；票 18 的
// --gizmo-shot 要的正是同一件事，所以提成**导出**的一份 —— 两条真窗口路的 PNG 口径（编码、原子落盘、
// 回读 sha256/颜色数、失败不留半个文件）必须一字不差，不许各写一份。
struct FramebufferShot {
    bool ok = false;
    QString line;        // 成功的一条 [OK]（path/size/bytes/sha256/colors/nonblank/platform）
    QString failure;     // 失败的点名
};
// flag = 失败文本里点名的那个开关（"--viewport-shot" / "--gizmo-shot"）—— 两条路的产物口径一样，
// 只有"谁在说话"不同。
FramebufferShot save_framebuffer_png(const QImage &image, const QString &path, const QString &flag);

}  // namespace gui
}  // namespace mmdm
