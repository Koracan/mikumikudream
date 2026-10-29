#pragma once

#include <string>

namespace mmdm {
namespace gui {

struct EntryArgs;

//   两臂对照：同一帧、同一块设备、同一台相机、同一份材质与同一个片元着色器画两遍——
//   一遍按装配交出来的那两半在顶点着色器里蒙皮（静置网格 + 这一拍的骨矩阵流），
//   一遍把 CPU 蒙好的顶点当作静置网格交上去（权重全零，顶点着色器原样放过）。
//   两张图逐像素相减，差异像素数与最大通道差就是"两条路蒙出同一样东西"的读数。
struct SkinArmsRequest {
    std::string model_path;
    std::string motion_path;
    int frame = 0;
    int width = 1280;
    int height = 800;
    //   两张图落在哪里（空 = 不写）：判据自己拿它们比字节，这里只负责画出来。
    std::string first_output;
    std::string second_output;
};

//   一条入口的参数读成请求：拒绝时 message 是一句点名理由（缺的是哪个参数、收到的值是什么）。
bool skin_arms_request_from(const EntryArgs &args, SkinArmsRequest *request, std::string *message);

//   跑一遍并报一行机读读数（自己建 QApplication：这一条入口不开窗口）。0 = 两臂逐像素相同；
//   1 = 有差异（读数在 stdout 上）；2 = 哪一臂没画出来。
int run_the_skin_arms_entry(const SkinArmsRequest &request, int argc, char **argv);

}
}
