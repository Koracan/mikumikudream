#include "gpu_render/shader_source.h"

#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QString>

namespace mmdm {
namespace gui {
namespace {

std::string segment_name(const char *resource_path) {
    QString name = QFileInfo(QString::fromUtf8(resource_path)).fileName();
    if (name.endsWith(QStringLiteral(".qsb")))
        name.chop(4);
    return name.toStdString();
}

std::string resource_name(const char *resource_path) { return QString::fromUtf8(resource_path).toStdString(); }

} // namespace

QShader load_shader(const char *resource_path, QShader::Stage stage, std::string &failure) {
    const std::string segment = segment_name(resource_path);
    const std::string resource = resource_name(resource_path);

    QFile file(QString::fromUtf8(resource_path));
    if (!file.open(QIODevice::ReadOnly)) {
        failure = "[FAIL] viewport: cannot load the shader segment " + segment + ": the resource " + resource +
                  " is not in the executable";
        return {};
    }
    const QShader shader = QShader::fromSerialized(file.readAll());
    if (!shader.isValid()) {
        failure = "[FAIL] viewport: the shader segment " + segment + " is broken: the resource " + resource +
                  " is not a shader pack";
        return {};
    }
    if (shader.stage() != stage) {
        failure = "[FAIL] viewport: the shader segment " + segment +
                  " is broken: the pack holds another stage than the one that was asked for";
        return {};
    }

    bool has_vulkan = false;
    bool has_d3d11 = false;
    for (const QShaderKey &key : shader.availableShaders()) {
        if (key.source() == QShader::SpirvShader)
            has_vulkan = true;
        else if (key.source() == QShader::HlslShader && key.sourceVersion().version() == 50)
            has_d3d11 = true;
    }
    if (!has_vulkan || !has_d3d11) {
        std::string missing;
        if (!has_vulkan)
            missing = "Vulkan";
        if (!has_d3d11)
            missing = missing.empty() ? "Direct3D 11" : missing + " or Direct3D 11";
        failure =
            "[FAIL] viewport: the shader segment " + segment + " is broken: its pack has no " + missing + " variant";
        return {};
    }
    return shader;
}

} // namespace gui
} // namespace mmdm
