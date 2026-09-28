// version 算子（票 01）：打印工具版本 + 链接进来的 Bullet 版本。
#include "operators/registry.h"

#include <cstdio>
#include <string>

#include <btBulletDynamicsCommon.h>  // 提供 BT_BULLET_VERSION，并给 btBoxShape 等声明

// 编进来的必须是 vendored 的 Bullet 2.76：物理真值全靠它的行为（plan §4）。
static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream 只支持 vendored 的 Bullet 2.76");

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
#ifdef _MSC_VER
    char buf[128];
    std::snprintf(buf, sizeof(buf), "MSVC _MSC_VER=%d (C++17)", _MSC_VER);
    return buf;
#else
    return "non-MSVC (C++17)";
#endif
}

}  // namespace

Operator make_version_operator() {
    Operator op;
    op.name = "version";
    op.summary = "print tool version and the linked Bullet version";
    op.params = {};
    op.execute = [](const Params&) -> OperatorResult {
        OperatorResult r;
        // 真的从 bullet276 里取一个符号：证明是链接进来的 2.76，而不是只有头文件。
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
    // invoke 留空：version 不需要交互上下文。
    return op;
}

}  // namespace mmdm

namespace {
const bool k_version_registered = mmdm::add_operator(mmdm::make_version_operator());
}  // namespace
