#pragma once

#include "core/digest_sources.h"
#include "core/viewport_site.h"
#include "session/frame_cells.h"

#include <string>

namespace mmdm {
namespace session {

class AppSession;
class TimelineSession;

class AppSessionDigests : public DigestSources {
  public:
    AppSessionDigests() = default;
    explicit AppSessionDigests(AppSession *session) : session_(session) {}

    int current_frame() const override;
    int start_frame() const override;
    std::string preview() const override;
    bool edit_data(std::string *hex, std::string *problem) override;
    bool viewport_batch(std::string *hex, std::string *problem) override;
    bool one_frame(int frame, std::string *hex, std::string *problem) override;

    const std::string &last_value() const { return last_value_; }

    //  这一次调用装配 look 的那一对像素：与这张借条上那一格同源，借出会话的那一方在构造借条时落下来。
    void the_site_is(ViewportSite site) { site_ = site; }

  private:
    AppSession *session_ = nullptr;
    ViewportSite site_;
    std::string last_value_;
};

class TimelineSessionDigests : public DigestSources {
  public:
    TimelineSessionDigests() = default;
    explicit TimelineSessionDigests(TimelineSession *session) : session_(session) {}

    int current_frame() const override;
    int start_frame() const override;
    std::string preview() const override;
    bool edit_data(std::string *hex, std::string *problem) override;
    bool viewport_batch(std::string *hex, std::string *problem) override;
    bool one_frame(int frame, std::string *hex, std::string *problem) override;

    const std::string &last_value() const { return last_value_; }
    //   这一趟点名求出来的六格（骨、世界、局部、顶点、法线、姿态水印）：与那一枚合并摘要同一次算出来的。
    const TimelineFrameDigests &last_frame_digests() const { return last_frame_digests_; }

  private:
    TimelineSession *session_ = nullptr;
    std::string last_value_;
    TimelineFrameDigests last_frame_digests_;
};

}
}
