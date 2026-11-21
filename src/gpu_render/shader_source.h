#pragma once

#include <QtCore/QByteArray>
#include <rhi/qshader.h>

#include <string>

namespace mmdm {
namespace gui {

//   把一份烘好的资源装成 QShader；拒绝要说清是哪一段、包里缺哪一份，不许把责任推给编译器。
QShader load_shader(const char *resource_path, QShader::Stage stage, std::string &failure);

} // namespace gui
} // namespace mmdm
