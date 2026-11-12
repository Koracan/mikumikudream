#pragma once

#include "core/merkle.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/the_answer.h"
#include "session_next/session.h"

#include <string>

namespace mmdm {
namespace host {

struct ThePicture {};

struct TheRenderDevice {};

struct TheExportThreads {};

//   How this run runs: whether it has a window, and whether that window can draw.
struct TheRunMode {
    bool has_a_window = false;
    bool real_window = false;
};

//   The last verdict: the status of the last call and its one sentence.
struct TheVerdict {
    std::string status;
    std::string message;
};

//   Where the document was last saved: the identity of the edit data at that moment.
struct TheSavePoint {
    Identity identity;
};

//   The host: everything one run owns that is not one of the three values, plus the values themselves. It hands
//   its session to the door for every call and keeps the session the door lands, and it writes the verdict from the
//   answer the door hands back.
class SessionHost {
  public:
    SessionHost(session::Session the_session, const TheRunMode &the_run_mode);

    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer);

    const session::Session &the_session() const { return the_session_; }
    const operators::DerivedStore &derived() const { return derived_; }
    const TheVerdict &the_last_verdict() const { return the_verdict_; }
    const TheRunMode &the_run_mode() const { return the_run_mode_; }
    const ThePicture &the_picture() const { return the_picture_; }
    const TheRenderDevice &the_device() const { return the_device_; }
    const TheExportThreads &the_export_threads() const { return the_export_threads_; }
    const TheSavePoint &the_save_point() const { return the_save_point_; }
    long long session_generation() const { return session_generation_; }

  private:
    void write_the_verdict(operators::CallStatus status, const operators::OperatorResult &answer);

    operators::DerivedStore derived_;
    ThePicture the_picture_;
    TheVerdict the_verdict_;
    TheRunMode the_run_mode_;
    TheRenderDevice the_device_;
    TheExportThreads the_export_threads_;
    TheSavePoint the_save_point_;
    long long session_generation_ = 0;
    session::Session the_session_;
};

}
}
