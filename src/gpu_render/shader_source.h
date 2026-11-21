#pragma once

#include <QtCore/QByteArray>
#include <rhi/qshader.h>

#include <string>

namespace mmdm {
namespace gui {

//   把一份烘好的资源装成 QShader；拒绝要说清是哪一段、包里缺哪一份，不许把责任推给编译器。
QShader load_shader(const char *resource_path, QShader::Stage stage, std::string &failure);

//   还没搬走的那两对（模型、骨骼叠加层）仍从 C++ 里的 HLSL 建着色器，它们不读资源。
inline QShader make_hlsl_shader(QShader::Stage stage, const char *source) {
    QShader shader;
    shader.setStage(stage);
    shader.setShader(QShaderKey(QShader::HlslShader, QShaderVersion(50)),
                     QShaderCode(QByteArray(source), QByteArrayLiteral("main")));
    return shader;
}

} // namespace gui
} // namespace mmdm
