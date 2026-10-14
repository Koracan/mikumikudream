#pragma once

//   控制端口**界面层那一半**：这一层自己声明它往端口上加哪几条请求、每条请求的答案多带哪一块
//   读数，以及那一块由谁来读。算子层那一半（线 / 队列 / 信封 / 会话读数 / 控制块，以及端口状态 /
//   跑算子 / 跑脚本 / 让宿主退出那四条）住在 control_port_declaration.h —— 两半都在那里被读到，
//   而**组合**发生在每一个前端那一侧。
//
//   组合是**编译期**的：哪一个前端链进了哪一份 control_port_interface_half() 的定义，就决定了
//   它的端口服务哪些请求 —— 没有界面层的那个前端链进来的是**空的那一半**，于是那一层的几条请求
//   在它的表里**根本不在**（不是「在但拒绝」，也不是会话里多一格「没有」）。于是「这台宿主能收
//   什么」是这一版二进制的事实：不随谁启动了它而变，也不随启动方式而变形。
//
//   为什么不取运行期注入：那会让「能收什么」变成「看谁启动了它」，并且让下层的表随启动方式长出
//   一个形状（同一个 op 名在一台宿主上答得出来、在另一台上答不出来，而两处读的是同一份代码）。

#include "control/control_port_declaration.h"

#include <string>
#include <vector>

namespace mmdm {

class HostView;   // 界面层那一半交上来的活读数住在它身上（control/host.h 的那条缝）

//   宿主那条线程现读一块读数时，端口这一侧交出去的几格：这一封答案自己的计数与「此刻有没有
//   模态」。window 那一块报的就是它们，所以它们由端口这一侧交进来（只有端口自己有这几个数）。
struct ControlPortHostReadings {
    long long polls = 0;
    long long served = 0;
    long long dropped = 0;
    bool modal = false;
};

//   读一块读数：**宿主那条线程**上现读一份 JSON 对象（与别的块同一个形状）。空串 = 这一台此刻
//   读不出来（端口已经听着了，而窗口还没把视图接上来）—— 端口据此给一句**具名拒绝**，不是
//   悄悄给一格空对象。
typedef std::string (*ControlPortBlockReader)(HostView* view,
                                              const ControlPortHostReadings& readings);

//   界面层那一半里的一块读数：
//     * declared —— 这一块在**信封的块词汇**里那一条（名字与形状都住在算子层那一半：见
//       control_port_declaration.h 的 control_port_blocks）。这一层不抄第二份名字与形状 ——
//       "一条请求答哪一块"引用的是词汇里那一条本身；
//     * read     —— 谁去读它（这一层自己的事：只有它拿得到活窗口 / 活控件 / 分相累计）。
struct ControlPortInterfaceBlock {
    const ControlPortBlockDecl* declared;
    ControlPortBlockReader read;
};

//   这一层加的一条请求，四个格子：名字 / 一句英文接口文本 / 它收哪几个请求字段（逗号分隔，空 =
//   一个都不收）/ 它的答案多出来的那一块。
//
//   这一层没有**控制类**的那条分界线：它答的每一条都要在宿主那条线程上现读一份活读数，所以它
//   排队等宿主那条线程（与端口状态 / 跑算子 / 跑脚本 / 让宿主退出那四条不同类）。
struct ControlPortInterfaceOpDecl {
    const char* op;
    const char* summary;
    const char* takes;
    const ControlPortInterfaceBlock* block;
};

struct ControlPortInterfaceHalf {
    const std::vector<ControlPortInterfaceOpDecl>* ops;
};

//   本前端组合进来的那一半：**每一个前端各定义一次** —— 界面层那一半（src/gui）给出它那几条，
//   没有界面层的那个前端（src/cli）给 nullptr。没有它 = 这一台宿主的表里没有这一层的那几条请求，
//   机读出口也不报那一张表（缺席就是「没有这一层」，不是一张空表）。
const ControlPortInterfaceHalf* control_port_interface_half();

}  // namespace mmdm
