#include "runtime/version_text.h"
#include "core/log_line.h"
#include "core/text_builder.h"
#include "mmdm_version.h"

#include <string>
#include <vector>

#include <btBulletDynamicsCommon.h>

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream only supports the vendored Bullet 2.76");

namespace mmdm {
namespace {

std::string bullet_version_text() {
    return TextBuilder().literal("2.76 (BT_BULLET_VERSION=").integer(BT_BULLET_VERSION).literal(")").take();
}

static_assert(__cplusplus >= 202002L, "MikuMikuDream is built as C++20; the version line reports that");

std::string compiler_text() {
#if defined(__clang__)
    return TextBuilder()
        .literal("clang-cl ")
        .integer(__clang_major__)
        .literal(".")
        .integer(__clang_minor__)
        .literal(".")
        .integer(__clang_patchlevel__)
        .literal(" (C++20)")
        .take();
#elif defined(_MSC_VER)
    return TextBuilder().literal("MSVC _MSC_VER=").integer(_MSC_VER).literal(" (C++20)").take();
#else
    return "non-MSVC (C++20)";
#endif
}

}

std::vector<std::string> version_lines() {
    btBoxShape probe(btVector3(0.5f, 0.5f, 0.5f));
    btVector3 inertia(0.0f, 0.0f, 0.0f);
    probe.calculateLocalInertia(1.0f, inertia);
    return {
        log_line(LogLevel::Info,
                 TextBuilder().literal("MikuMikuDream ").literal(MMDM_VERSION).literal(" (tool version)").take()),
        log_line(LogLevel::Info, TextBuilder().literal("Bullet ").literal(bullet_version_text()).take()),
        log_line(LogLevel::Info, compiler_text()),
        log_line(LogLevel::Ok, "version"),
    };
}

}
