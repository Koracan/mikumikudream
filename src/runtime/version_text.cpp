module;

#include "mmdm_version.h"

#include <string>
#include <vector>

#include <btBulletDynamicsCommon.h>

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream only supports the vendored Bullet 2.76");

module mmdm.runtime;

import mmdm.text;

namespace mmdm {
namespace {

std::string bullet_version_text() {
    return TextBuilder().literal("2.76 (BT_BULLET_VERSION=").integer(BT_BULLET_VERSION).literal(")").take();
}

constexpr long cxx_standard_level() {
#if defined(_MSVC_LANG) && _MSVC_LANG > __cplusplus
    return _MSVC_LANG;
#else
    return __cplusplus;
#endif
}

static_assert(cxx_standard_level() >= 202302L, "MikuMikuDream is built as C++23; the version line reports that");

std::string standard_text() { return TextBuilder().literal("C++").integer((cxx_standard_level() / 100) % 100).take(); }

std::string compiler_text() {
#if defined(__clang__)
    return TextBuilder()
        .literal("clang++ ")
        .integer(__clang_major__)
        .literal(".")
        .integer(__clang_minor__)
        .literal(".")
        .integer(__clang_patchlevel__)
        .literal(" (")
        .literal(standard_text())
        .literal(")")
        .take();
#elif defined(_MSC_VER)
    return TextBuilder()
        .literal("MSVC _MSC_VER=")
        .integer(_MSC_VER)
        .literal(" (")
        .literal(standard_text())
        .literal(")")
        .take();
#else
    return TextBuilder().literal("non-MSVC (").literal(standard_text()).literal(")").take();
#endif
}

}

std::vector<std::string> version_lines() {
    btBoxShape probe(btVector3(0.5f, 0.5f, 0.5f));
    btVector3 inertia(0.0f, 0.0f, 0.0f);
    probe.calculateLocalInertia(1.0f, inertia);
    return {
        TextBuilder().literal("[INFO] MikuMikuDream ").literal(MMDM_VERSION).literal(" (tool version)").take(),
        TextBuilder().literal("[INFO] Bullet ").literal(bullet_version_text()).take(),
        TextBuilder().literal("[INFO] ").literal(compiler_text()).take(),
        "[OK] version",
    };
}

}
