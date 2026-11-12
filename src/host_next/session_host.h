#pragma once

#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/the_answer.h"
#include "operators_next/the_host_cells.h"
#include "session_next/session.h"

#include <string>

namespace mmdm {
namespace host {

//   The renderer this run draws with: the device itself, which no reading asks for by name.
struct TheRenderDevice {};

//   The host: everything one run owns that is not one of the three values, plus the values themselves. It holds the
//   cells an implementation reaches through the environment and installs them for as long as it lives; the session it
//   hands over is the one the door lands, and the verdict is written here from the answer the door hands back.
class SessionHost {
  public:
    SessionHost(session::Session the_session, const operators::TheRunMode &the_run_mode);
    ~SessionHost();

    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer);

    const session::Session &the_session() const { return the_session_; }
    const operators::DerivedStore &derived() const { return derived_; }
    const operators::TheVerdict &the_last_verdict() const { return the_cells_.the_verdict; }
    const operators::TheRunMode &the_run_mode() const { return the_cells_.run_mode; }
    const operators::ThePicture &the_picture() const { return the_cells_.picture; }
    const TheRenderDevice &the_device() const { return the_device_; }
    const operators::TheExportTable &the_export_table() const { return the_cells_.exports; }
    const operators::TheSavePoint &the_save_point() const { return the_cells_.save_point; }
    const std::string &the_render_device() const { return the_cells_.render_device; }
    const std::string &project_path() const { return the_cells_.project_path; }
    long long session_generation() const { return the_cells_.session_generation; }

  private:
    void write_the_verdict(operators::CallStatus status, const operators::OperatorResult &answer);

    operators::TheHostCells the_cells_;
    //   The cells this host found installed when it opened: it puts that one back when it goes.
    const operators::TheHostCells *the_cells_it_replaced_ = nullptr;
    operators::DerivedStore derived_;
    TheRenderDevice the_device_;
    session::Session the_session_;
};

}
}
