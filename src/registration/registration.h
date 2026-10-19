//   组合根：**唯一**那张模块表与**唯一**那个安装入口。
//
//   为什么注册不是每个模块自己的静态副作用：静态初始化的先后没有保证（"一个名字两条路"的两半就落在
//   两个翻译单元里，只能等装完再回头验收），而"那条算子到底在不在注册表里"还取决于链接器有没有把那个
//   目标文件裁掉 —— 那是链接开关说了算的事实，不是声明说了算的。清单把这件事实搬到编译器与链接器
//   必须看见的地方：这张表引用每一份清单，每一份清单引用本模块每一条算子的工厂，于是少了谁链接都
//   过不去。
#pragma once

#include <string>
#include <vector>

#include "cpu_render/renderer.h"
#include "operators/registry.h"

namespace mmdm {

//   一个模块交出来的那份清单：模块名（问题清单点名用）+ 返回本模块算子的函数。
struct OperatorModule {
    const char* module;
    std::vector<Operator> (*operators)();
};

//   渲染器那张表的一行 —— 与上面的算子清单同形：模块名（问题清单点名用）+ 返回这一份渲染器的函数。
struct RendererModule {
    const char* module;
    std::vector<cpu_render::Renderer> (*renderers)();
};

//   十份清单，顺序固定（按模块名字母序）。想知道"一共有哪几条算子"的只有这一处。
//   其中一份不是模块：界面层交进来的那一条（哪一层交进来的那一份由链接决定，见
//   operators/interface_layer_operators.h）。
const std::vector<OperatorModule>& operator_modules();

//   渲染器那张表：与上面那张同形，也只在组合根装一次。
const std::vector<RendererModule>& renderer_modules();

//   照表把每一份清单装一次，返回**问题清单**（空 = 全装上了）。
//
//   安装期是唯一的**合成点**：一个名字的两半在这里并成一条算子（execute 与 invoke 各取一半，其余那
//   几格由带它的那一半给）。它也是唯一的**校验点**：合不起来、一条路都没有、两半对同一格说法不一致，
//   都进这份清单 —— 装不上就当编程错误处理，而不是让一条半残的算子留在注册表里。
//
//   重复调用不重复装：第二次返回同一份结论（装第二遍会把每条算子都当成撞名）。
std::vector<std::string> install_the_operators();

//   前端用的那一个：装不上就把每条问题打一行 [FAIL] 到 stderr，然后当场终止进程。
//   装不上是**编程错误**（清单与声明自相矛盾），不是一次调用的结局 —— 退出码那四个值是"一次调用的
//   结局"的闭集，不往里加第五个值。
void install_the_operators_or_stop();

}  // namespace mmdm
