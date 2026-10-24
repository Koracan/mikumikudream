#include "operators/registry.h"

#include <cstdio>
#include <string>

#include <btBulletDynamicsCommon.h>

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream only supports the vendored Bullet 2.76");

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace mmdm {
namespace {

std::string bullet_version_text() {
    char buf[128];
    std::snprintf(buf, sizeof(buf), "2.76 (BT_BULLET_VERSION=%d)", BT_BULLET_VERSION);
    return buf;
}

std::string compiler_text() {
#if defined(__clang__)
    char buf[128];
    std::snprintf(buf, sizeof(buf), "clang-cl %d.%d.%d (C++17)", __clang_major__, __clang_minor__,
                  __clang_patchlevel__);
    return buf;
#elif defined(_MSC_VER)
    char buf[128];
    std::snprintf(buf, sizeof(buf), "MSVC _MSC_VER=%d (C++17)", _MSC_VER);
    return buf;
#else
    return "non-MSVC (C++17)";
#endif
}

}

Operator make_version_operator() {
    Operator op{"version", {kWayExecute, false, false, OperatorVisibility::Visible, true}};
    op.summary = "print the tool version, the compiler it was built with, and the physics engine version";
    op.params = {};
    op.execute = [](const Params &) -> OperatorResult {
        OperatorResult r;
        btBoxShape probe(btVector3(0.5f, 0.5f, 0.5f));
        btVector3 inertia(0.0f, 0.0f, 0.0f);
        probe.calculateLocalInertia(1.0f, inertia);
        r.log.push_back(log_line(LogLevel::Info, std::string("MikuMikuDream ") + MMDM_VERSION + " (tool version)"));
        r.log.push_back(log_line(LogLevel::Info, "Bullet " + bullet_version_text()));
        r.log.push_back(log_line(LogLevel::Info, compiler_text()));
        r.log.push_back(log_line(LogLevel::Ok, "version"));
        r.ok = true;
        return r;
    };
    return op;
}

}
