//   票 03 的器械：安装期那组不变量有一条可读的观测面。
//
//   为什么这一份读数只有这里读得到：安装函数（src/registration）既是唯一的**合成点**（一个名字的两半
//   在这里并成一条算子）也是唯一的**校验点**（合不起来的地方进它交回来的问题清单），而机读出口在前
//   六票里被逐字节冻结 —— "装不上"要成为一条具名红，就只能是这里打出来的一份 stdout。
//
//   为什么把**声明那一侧**也打出来：注册表里那条算子的 execute / invoke 是安装期从九份清单里合成
//   出来的**结果**，"声明说有哪几条路"与"哪个函数指针真的在"是两件事，判据要两向对账。而判据不许去
//   读源码里的清单（那会把清单的书写顺序与安装函数的写法钉成契约），所以两份读数都从这个进程里读。
//
//   这个器械自己不下结论：它只把两类事实逐行打出来（每行一个 key=value 序列，判据按键读、不按位置
//   读），红与绿全部留给判据说 —— 一份读数说过的话，判据就不必再猜一遍。
#include "operators/registry.h"
#include "registration/registration.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

//   两条路那一位只有这一种序列化（顺序固定 = 机读，不是"清单里哪一种先写"）：none 也要说得出来 ——
//   "一条路都没有"是一个会被判到的读数，不能与"这一行没打出来"混成同一样东西。
const char* ways_of(bool the_headless_way, bool the_interactive_way) {
    if (the_headless_way && the_interactive_way) return "execute,invoke";
    if (the_headless_way) return "execute";
    if (the_interactive_way) return "invoke";
    return "none";
}

}  // namespace

int main() {
    //   装一次（与两个前端同一处、同一份注册表），问题清单逐行打出来：空清单 = 全装上了。
    const std::vector<std::string> problems = mmdm::install_the_operators();
    for (const std::string& problem : problems) std::printf("PROBLEM %s\n", problem.c_str());

    //   模块表：模块名 + 本模块清单交了几条声明。逐条声明也打出来（名字 + 它自己填了哪几条路）——
    //   一份声明只说自己那一半，一个名字有两条路时那两条路是两份声明给的。
    for (const mmdm::OperatorModule& module : mmdm::operator_modules()) {
        const std::vector<mmdm::Operator> declaration_list = module.operators();
        std::printf("MODULE name=%s declarations=%zu\n", module.module, declaration_list.size());
        for (const mmdm::Operator& declaration : declaration_list) {
            std::printf("DECLARATION module=%s name=%s ways=%s\n", module.module, declaration.name.c_str(),
                        ways_of(declaration.execute != nullptr, declaration.invoke != nullptr));
        }
    }

    //   装完之后注册表长什么样：名字、哪几条路有实现函数、声明的上下文那几位，以及声明里那四样（名字
    //   那一格、可见性、写不写编辑数据、答案带不带数据）。**路那一格读的是实现函数**（"哪几条路上真的
    //   有东西"），与声明说的那几条在安装期对过（对不上就进问题清单）—— 所以这一行同时是"声明说的"与
    //   "装出来的"两向对账的那一半。名字序由注册表自己给（出口也照它排），这里不另排一份。
    const mmdm::Registry& registry = mmdm::Registry::instance();
    for (const std::string& name : registry.names()) {
        const mmdm::Operator* op = registry.find(name);
        if (op == nullptr) continue;
        std::printf("OPERATOR name=%s ways=%s context=%u visibility=%s writes_edit_data=%d"
                    " answer_carries_data=%d params=%zu\n",
                    name.c_str(), ways_of(op->execute != nullptr, op->invoke != nullptr),
                    op->context_requirements,
                    op->declaration.visibility == mmdm::OperatorVisibility::Internal ? "internal" : "visible",
                    op->declaration.writes_edit_data ? 1 : 0, op->declaration.answer_carries_data ? 1 : 0,
                    op->params.size());
    }
    return 0;
}
