#pragma once

#include "gui/rhi_names.h"  // rhi_names()：接受集合的那一份声明（Qt 无关，入口声明表也读它）

#include <QRhiWidget>       // QRhiWidget::Api（QtWidgets）
#include <rhi/qrhi.h>       // QRhi / QRhiDriverInfo（QtGui 的公开 RHI API）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kDefaultRhiName = "d3d11";

struct RhiRequest {
    bool explicit_request = false;                       // true = 来自 --rhi / $MMDM_RHI_BACKEND
    std::string name = kDefaultRhiName;                  // 规范名（小写，见 rhi_names()）
    std::string source = "default (D3D11)";       // "--rhi <name>" / "$MMDM_RHI_BACKEND" / 默认
    QRhiWidget::Api api = QRhiWidget::Api::Direct3D11;
};

bool rhi_request_from_name(const std::string &name, const std::string &source, RhiRequest *out,
                           std::string *error);

struct RhiArgs {
    bool ok = true;
    RhiRequest request;
    std::string error;
};
RhiArgs resolve_rhi_request(const std::string &cli_name, bool cli_given, const std::string &env_name,
                            bool env_given);

const char *rhi_api_name(QRhiWidget::Api api);
QRhi::Implementation rhi_implementation(QRhiWidget::Api api);

std::string rhi_environment_error(QRhiWidget::Api requested);

std::string rhi_environment_report();

//   「RHI 会不会来」——读 Qt 的**平台集成自报的能力**（QPlatformIntegration::RhiBasedRendering），
//   不是读平台名。为假时 QRhiWidget 在它的 ensureRhi() 那一关就退回来（rhi() 是空的），于是
//   Viewport::initialize() 一次都不会被调用：不是"慢"，是**永远不会**，等满预算也等不到。
//   **读不到集成时当作"可能会来"**（保守）：宁可照等满预算，也不凭一个读不到的读数提前判否。
bool rhi_can_arrive();

std::string validate_rhi(QRhi *rhi, QRhiWidget::Api requested);

std::string rhi_description(QRhi *rhi);

struct RhiProbeResult {
    bool ok = false;
    std::string line;      // 通过时的一行 [OK]（含 backend/adapter/env.*）
    std::string failure;   // 失败时的逐条点名（可能多行：环境判定 + 运行期判定各自一行）
};
RhiProbeResult probe_rhi(const RhiRequest &request);

}  // namespace gui
}  // namespace mmdm
