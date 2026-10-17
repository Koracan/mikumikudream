#pragma once

#include "gui/entries.h"
#include "gui/viewport_rhi.h"
#include "session/viewport_scene.h"

#include <QImage>
#include <QString>

#include <string>

namespace mmdm {
namespace gui {

//   视口这一族在窗口这个程序里是两个**入口**：真窗口渲染（viewport_render）、后端探针（rhi_probe）。
//   入口名、可见性与参数表在 gui/entries.cpp 那张声明表里；argv 的收参也从那里走（没声明的名字在
//   解析期就 rc=2 了）。这一层只剩「把一份已收下的参数变成干活要的东西」：取值、范围、互相之间
//   够不够用。那一批字节的**数据路径**是命令行那个程序的算子 viewport_dump，不在这个程序里。
struct ViewportArgs {
    std::string entry;                // 入口名（跑哪一条路）
    bool refused = false;             // 取值判定没过（message + exit_code）
    int exit_code = 0;
    std::string message;              // 英文接口文本：点名哪一个、为什么、什么都没做
    QString dump_path;                // --output <file.json>（渲染那条路给的话：把同一份数据也写出来）
    QString shot_path;                // --shot <file.png>
    ViewportSceneRequest scene;       // 数据参数
    RhiRequest request;               // 后端请求（--backend / $MMDM_RHI_BACKEND / 默认 d3d11）
};

ViewportArgs viewport_args_from_entry(const Entry& entry, const EntryArgs& parsed);

int run_viewport_mode(const ViewportArgs& args, int argc, char** argv);

struct FramebufferShot {
    bool ok = false;
    QString line;        // 成功的一条 [OK]（path/size/bytes/sha256/colors/nonblank/platform）
    QString failure;     // 失败的点名
};
FramebufferShot save_framebuffer_png(const QImage& image, const QString& path, const QString& flag);

}  // namespace gui
}  // namespace mmdm
