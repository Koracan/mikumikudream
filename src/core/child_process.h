#pragma once

#include <string>
#include <vector>

namespace mmdm {

//   一个变量交给子进程；其余环境原样继承。
struct ChildEnvironment {
    std::string name;
    std::string value;
};

struct ChildRun {
    bool started = false;
    int exit_code = -1;
    std::string output;
    std::string problem;
};

//   跑一条命令并把它的 stdout 与 stderr 收成一份字节：调用者要的是「它说了什么」与「它怎么退的」，不是两条流。
//   echo 是给会跑上几十秒的那条命令的：它说的话同时写到这一个进程的 stderr 上，等的人不至于以为它死了。
ChildRun run_child(const std::string &program, const std::vector<std::string> &args,
                   const std::vector<ChildEnvironment> &environment = {}, bool echo = false);

}
