#pragma once

#include "gui/rhi_names.h"

#include <QRhiWidget>
#include <rhi/qrhi.h>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kDefaultRhiName = "d3d11";

struct RhiRequest {
    bool explicit_request = false;
    std::string name = kDefaultRhiName;
    std::string source = "default (D3D11)";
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

bool rhi_can_arrive();

std::string validate_rhi(QRhi *rhi, QRhiWidget::Api requested);

std::string rhi_description(QRhi *rhi);

struct RhiProbeResult {
    bool ok = false;
    std::string line;
    std::string failure;
};
RhiProbeResult probe_rhi(const RhiRequest &request);

}
}
