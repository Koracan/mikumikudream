#pragma once

#include "operators/interaction_context.h"

#include <string>

namespace mmdm {
namespace gui {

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

  private:
    AppSession *session_ = nullptr;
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

  private:
    TimelineSession *session_ = nullptr;
    std::string last_value_;
};

bool named_edit_data_digest(TimelineSession &session, std::string *hex, std::string *problem);

}
}
