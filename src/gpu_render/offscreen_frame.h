#pragma once

#include "cpu_render/renderer.h"
#include "gpu_render/render_core.h"
#include "gpu_render/viewport_rhi.h"
#include "session_next/bone_overlay.h"
#include "session/offscreen_session.h"

#include <QtCore/QSize>
#include <rhi/qrhi.h>

#include <cstdint>
#include <memory>
#include <string>

namespace mmdm {
namespace gui {

//   The offscreen pictures' device, the target it draws into and the core that draws them, kept between the
//   requests of one host. The same device at the same size rebuilds nothing; another size rebuilds the target
//   and the pipelines and keeps the asset's geometry and the texture table.
class OffscreenFrame final : public mmdm::session::OffscreenSession {
  public:
    ~OffscreenFrame() override;
    std::string release() override;

    //   The gate's own question, answered by the device that will draw the pictures: builds it once and keeps it.
    //   空串 = 这台宿主能画；非空 = 具名理由。
    std::string make_sure_the_device_stands(const RhiRequest &backend, std::string *failure);
    //   One offscreen picture.
    cpu_render::RenderImage draw(const RhiRequest &backend, const cpu_render::RenderRequest &request,
                                 const mmdm::values::BoneOverlayFacts &bones);
    //   One batch of bytes drawn into the same target: the widget that shows a batch and the frame written to a file
    //   are drawn by one core on one device, so the picture does not depend on there being a live window.
    cpu_render::RenderImage draw_the_batch(const RenderCoreFrame &frame);

  private:
    struct Target;
    cpu_render::RenderImage draw_the_batch_with(const RhiRequest &backend, const RenderCoreFrame &frame);
    //   Which device and which target size the pictures are rendered with: the one place that keeps or rebuilds.
    bool the_device_and_the_target_for(const RhiRequest &backend, const QSize &pixels, std::string *failure);
    bool open_the_target(const QSize &pixels, std::string *failure);
    void give_everything_back();

    std::unique_ptr<QRhi> graphics_;
    RhiRequest backend_;
    std::unique_ptr<Target> target_;
    RenderCore core_;
    QSize pixels_;
    cpu_render::RenderFacts facts_;
    //   这一对"设备 + 那一个目标"的号：目标放下再建可能拿到同一个地址，指针不是身份。
    std::uint64_t pair_ = 0;
    //   核心最后一次为哪一号建过管线（0 = 还没建过）。
    std::uint64_t prepared_pair_ = 0;
};

//   The one offscreen device a front end keeps while it draws batches: made here, where the target it owns is a
//   complete type, so a front end that holds one does not need this class's inside.
std::unique_ptr<OffscreenFrame> make_the_offscreen_frame();

//   The graphics layer's handle on the one the session host holds (nullptr = this host holds none).
OffscreenFrame *offscreen_frame_of(mmdm::session::OffscreenSession *held);

}
}
