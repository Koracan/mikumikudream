module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"

#include <exception>
#include <utility>
#include <algorithm>
#include <optional>
#include <string>
#include <vector>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

Scope::Scope(session::Session &session) : session_(session), uncaught_at_birth_(std::uncaught_exceptions()) {
    OperatorDoor::instance().enter(*this);
}

Scope::~Scope() {
    //   An exception on its way out of this layer is this layer's failure: nothing it landed may stay. A layer that
    //   already failed has nothing to add, and a second reason would only make the first one harder to read.
    if (!failed_ && std::uncaught_exceptions() > uncaught_at_birth_)
        it_failed("an exception is leaving this layer; it is rolled back");
    //   A close never throws out of a destructor: the scope is put away even when a listener does throw.
    try {
        OperatorDoor::instance().leave(*this);
    } catch (...) {
    }
}

OperatorScopeReport Scope::report() const {
    OperatorScopeReport report = report_;
    report.it_failed = failed_;
    report.it_was_rolled_back = rolled_back_;
    report.failure = failure_;
    return report;
}

void Scope::it_failed(std::string why) {
    if (!failed_) {
        failed_ = true;
        failure_ = std::move(why);
        return;
    }
    if (!why.empty() && why != failure_)
        failure_ = TextBuilder().literal(failure_).literal("; ").literal(why).take();
}

void Scope::it_is_about_to_land() {
    if (started_from_)
        return;
    started_from_.emplace(session_.edit(), session_.view(), session_.history());
}

}
}
