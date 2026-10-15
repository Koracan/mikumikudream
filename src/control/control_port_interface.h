#pragma once

//   控制端口**界面层那一半**：这一层自己声明它往端口上加哪几条请求、每条请求的答案多带哪一块
//   读数，以及那一块由谁来读。算子层那一半（线 / 队列 / 信封 / 会话读数 / 控制块，以及端口状态 /
//   跑算子 / 跑脚本 / 分相累计 / 让宿主退出那几条）住在 control_port_declaration.h —— 两半都在
//   那里被读到，而**组合**发生在每一个前端那一侧。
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

//   这一层加的一条请求，四个格子：名字 / 一句英文接口文本 / 它收哪几个请求字段（逗号分隔，空 =
//   一个都不收）/ 它的答案多出来的那一块（名字 / 形状 / 谁去读它三格都在共享那一半的
//   ControlPortOpBlock 里，见 control_port_declaration.h —— 这一层不抄那一块的名字与形状）。
//
//   这一层没有**控制类**的那条分界线：它答的每一条都要在宿主那条线程上现读一份活读数，所以它
//   排队等宿主那条线程（与端口状态 / 跑算子 / 跑脚本 / 分相累计 / 让宿主退出那几条不同类）。
//
//   读一块读数的那条缝（ControlPortBlockReader 与那几格读数）由共享那一半声明 —— 分相累计那一条
//   用的是同一个类型，而它一个视图都不碰。
struct ControlPortInterfaceOpDecl {
    const char* op;
    const char* summary;
    const char* takes;
    const ControlPortOpBlock* block;
};

//   这一层对「**宿主的生死归谁**」的声明。窗口那一跑里，能把它收掉的只有**眼前那个窗口**（关窗口
//   那道流程与未保存改动那道保护都在界面层）；端口这一侧停不掉它，所以"让它退"那一条请求在这里
//   的结局是**具名拒绝**，而不是一句它做不到的话。没有界面层的宿主（命令行点明"起会话"起的那台）
//   自己就是全部 —— 它没有窗口，也就没有第二个人能停它，所以那一份组合交的是 nullptr。
//
//   为什么这也由这一层声明：它说的是"**谁能让这一台停下来**"这个事实，而这个事实只有知道那个窗口
//   存在的那一层说得出来。核心自己不认得窗口 —— 它读的只是这一份组合（与"这一层加哪几条请求"
//   同一条路）。
struct ControlPortLifeOwner {
    //   这一台自己管自己的生死吗（false = 生死在那个窗口手里，那一条请求**具名拒绝**）。
    bool the_host_owns_it;
    //   不归它的时候那一句话（为什么、以及什么都没做）。
    const char* refusal;
};

struct ControlPortInterfaceHalf {
    const std::vector<ControlPortInterfaceOpDecl>* ops;
    //   nullptr = 这一台自己管自己的生死（没有界面层的那一台就是这样）。
    const ControlPortLifeOwner* life;
};

//   本前端组合进来的那一半：**每一个前端各定义一次** —— 界面层那一半（src/gui）给出它那几条，
//   没有界面层的那个前端（src/cli）给 nullptr。没有它 = 这一台宿主的表里没有这一层的那几条请求，
//   机读出口也不报那一张表（缺席就是「没有这一层」，不是一张空表）。
const ControlPortInterfaceHalf* control_port_interface_half();

}  // namespace mmdm
