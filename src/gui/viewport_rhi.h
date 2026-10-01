// 票 14：视口的 **RHI 后端策略** —— 「请哪个后端」与「实际拿到的是不是它」的**唯一**判定处。
//
// 为什么单独一份文件：同一条判定有三个消费方（QRhiWidget 的 initialize() 断言、真窗口模式的退出码、
// 无头 --rhi-probe 探针），写三份必然漂。判定的**证据来源是上游 Qt 源码**，不是猜的：
//
//   * QRhiWidget 在 Windows 上的默认后端就是 D3D11，而且它会把**顶层窗口**的 RHI 打开
//     （qtbase:src/widgets/kernel/qrhiwidget.cpp  QRhiWidgetPrivate::init()：
//      config.setEnabled(true) + #elif defined(Q_OS_WIN) config.setApi(D3D11)）；
//   * 顶层窗口的 RHI 由 QBackingStoreRhiSupport 建：**环境变量优先于控件声明的 api**
//     （qtbase:src/widgets/kernel/qwidget.cpp  q_evaluateRhiConfig() → checkForceRhi()），
//     于是 QT_WIDGETS_RHI_BACKEND 能把我们 setApi(Direct3D11) 的请求整个换掉；
//     QSG_RHI_PREFER_SOFTWARE_RENDERER 会加上 QRhi::PreferSoftwareRenderer
//     （qbackingstorerhisupport.cpp:60）—— 那是软件光栅（WARP）；
//   * 更该防的一条：D3D11 建不出来时 Qt **自己**会改用软件光栅
//     （qbackingstorerhisupport.cpp:88-93 "attempting to get a software rasterizer backed device instead"）
//     —— 正是票面要防的「静默退回软件光栅」。所以「后端名对」还不够，**设备**也必须不是软件设备；
//   * 软件设备在 QRhiDriverInfo 里的表现是 deviceType == CpuDevice
//     （qrhid3dhelpers.cpp  fillDriverInfo(): DXGI_ADAPTER_FLAG_SOFTWARE ⇒ CpuDevice），
//     设备名是适配器描述（WARP = "Microsoft Basic Render Driver"），vendor/device 是 PCI id。
//
// 三条纪律：
//   ① 请求与判定都只看**这一份**（--help、错误文本、探针、控件全都取它）；
//   ② 偏离**永远被说出来**：报告那一行固定带上环境变量的如实回显（env.* 字段），
//      「我没被带偏」这句话必须有字据；
//   ③ 失败一律**点名**：请求的是什么、实际拿到的是什么、期望的是什么、后果是什么。
#pragma once

#include <QRhiWidget>       // QRhiWidget::Api（QtWidgets）
#include <rhi/qrhi.h>       // QRhi / QRhiDriverInfo（QtGui 的公开 RHI API）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 默认后端 = D3D11（本仓的适用平台 = Windows + MSVC，见 docs/build/qt-gui.md 的版本 pin；后端在运行时选，见 ADR-0003）。
constexpr const char *kDefaultRhiName = "d3d11";

// 一次「我们要哪个后端」的请求。
struct RhiRequest {
    bool explicit_request = false;                       // true = 来自 --rhi / $MMDM_RHI_BACKEND
    std::string name = kDefaultRhiName;                  // 规范名（小写，见 rhi_names()）
    std::string source = "默认（票面要求：D3D11）";       // "--rhi <name>" / "$MMDM_RHI_BACKEND" / 默认
    QRhiWidget::Api api = QRhiWidget::Api::Direct3D11;
};

// --rhi 接受的名字表：**唯一一份**（报错文本与 --help 都取它）。顺序 = 报错里列出的顺序。
const std::vector<std::string> &rhi_names();

// 名字 -> QRhiWidget::Api。认不出来时返回 false 并往 *error 写一行点名（拿到什么 + 接受哪些）。
bool rhi_request_from_name(const std::string &name, const std::string &source, RhiRequest *out,
                           std::string *error);

// --rhi 与 $MMDM_RHI_BACKEND 合并：--rhi 优先；两边都给且**不一致** ⇒ 报错（点名两个来源，
// 因为「我指了 X、跑的却是 Y」是最难查的一类假绿，见 docs/agents/test-disciplines.md §3）。
struct RhiArgs {
    bool ok = true;
    RhiRequest request;
    std::string error;
};
RhiArgs resolve_rhi_request(const std::string &cli_name, bool cli_given, const std::string &env_name,
                            bool env_given);

// 规范名（rhi_names() 里的那一个）/ QRhi::Implementation。未在表里的 api 名字写 "unknown"。
const char *rhi_api_name(QRhiWidget::Api api);
QRhi::Implementation rhi_implementation(QRhiWidget::Api api);

// ---- 判定①：环境变量层面的强制（在建任何东西之前就能点名）----
// 返回空串 = 干净；否则一行 [FAIL] 文本（点名变量、它的值、请求的后端、后果）。
// 只看**上游源码证明会影响这条路径**的变量：
//   * QT_WIDGETS_RHI_BACKEND           —— 顶层窗口合成后端（checkForceRhi），会盖掉 setApi()
//   * QSG_RHI_PREFER_SOFTWARE_RENDERER —— 请求软件光栅（QRhi::PreferSoftwareRenderer）
std::string rhi_environment_error(QRhiWidget::Api requested);

// 环境变量的**如实回显**（报告那一行用；固定字段、固定顺序，谁删谁让测试红）。
// 字段：env.QT_WIDGETS_RHI_BACKEND= env.QT_WIDGETS_RHI= env.QSG_RHI_PREFER_SOFTWARE_RENDERER=
//       env.QT_D3D_ADAPTER_INDEX= env.QSG_RHI_BACKEND= env.QT_RHI_BACKEND=
// 后三个（加 QT_WIDGETS_HIGHDPI_DOWNSCALE）本仓**不**当作致命项：它们不直接换后端，但会被回显出来
// （QT_D3D_ADAPTER_INDEX 能挑到软件适配器 —— 那由判定②的设备检查抓）。
std::string rhi_environment_report();

// ---- 判定②：运行期的实际后端与设备 ----
// 返回空串 = 通过；否则一行点名。判据两条，缺一不可：
//   * rhi->backend() 必须**逐字**等于请求的那个（否则就是被换掉了 / 请求没被尊重）；
//   * 设备不许是软件光栅（deviceType == CpuDevice，或适配器描述里出现 WARP / Basic Render / Software），
//     因为 Qt 在 D3D11 建不出来时**自己**会退回 WARP。rhi == nullptr 也是失败（一个后端都没建起来）。
std::string validate_rhi(QRhi *rhi, QRhiWidget::Api requested);

// 一行可核对的设备描述：backend=d3d11 adapter="…" vendor=0x… device=0x… type=…（rhi 为 null 时写 null）。
std::string rhi_description(QRhi *rhi);

// ---- 无头探针（--rhi-probe）----
//
// 为什么需要它：offscreen 平台插件没有 QPlatformIntegration::RhiBasedRendering 能力
// ⇒ QRhiWidget 拿不到顶层窗口的 RHI（qrhiwidget.cpp 的 ensureRhi() 走 QWidgetPrivate::rhi()），
// 于是「请求的后端不可用 ⇒ 必须失败」这条反证在**无头**环境里必须由这条探针走。
//
// 探针做的事与 QBackingStoreRhiSupport::create() 同一套手续：按请求建一个**不绑窗口**的 QRhi
// （D3D11/D3D12/Vulkan/Null；Metal/OpenGL 在本构建/本平台下不可建，会点名），
// 把 QSG_RHI_PREFER_SOFTWARE_RENDERER 翻译成 QRhi::PreferSoftwareRenderer，
// 然后跑**与视口同一个** validate_rhi() + rhi_environment_error()。
struct RhiProbeResult {
    bool ok = false;
    std::string line;      // 通过时的一行 [OK]（含 backend/adapter/env.*）
    std::string failure;   // 失败时的逐条点名（可能多行：环境判定 + 运行期判定各自一行）
};
RhiProbeResult probe_rhi(const RhiRequest &request);

}  // namespace gui
}  // namespace mmdm
