#pragma once

#include "host_next/python_script.h"

#include <string>

namespace mmdm {

//   What one request means is the layer above's business: the port owns the wire, the queue and its clock, and asks for
//   the code one request carries and for the cancel a kill owes. It holds no session and knows no door, so the layer
//   above is the only place that says which session a request runs on.
class PortErrands {
  public:
    virtual ~PortErrands() = default;

    //   One request's code runs as one outermost scope on the host's own turn: the calls it makes are that scope's
    //   steps, and the checkpoint is pushed once, when the scope closes.
    virtual ScriptReport run_the_code(ScriptInterpreter &the_interpreter, const std::string &code) = 0;

    //   The cancel a kill owes: one named call, on the host's own turn.
    virtual void cancel_the_export() = 0;
};

}
