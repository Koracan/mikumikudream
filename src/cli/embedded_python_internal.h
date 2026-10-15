#ifndef MMDM_CLI_EMBEDDED_PYTHON_INTERNAL_H
#define MMDM_CLI_EMBEDDED_PYTHON_INTERNAL_H

//   嵌入解释器那一族**内部**的接口：跨文件用到、而**定义各自只有一处**的那三个名字（拆开之前
//   它们住在那一个编译单元的匿名名字空间里，于是只有那一处看得见）。别处只读这里的声明。
//      * 会话那一格：定义在 embedded_python.cpp（绑它的那一个入口也在那一份里）；
//      * 那一族拒绝类型的元组：定义在 embedded_python_module.cpp（PyInit_mmdm 填它）；
//      * 算子层那个模块的初始化函数：定义在 embedded_python_module.cpp。

#include "cli/embedded_python.h"

namespace mmdm {

//   这一次执行绑的那份会话（见 embedded_python.h 那一节）。
extern SessionAccess* g_session_access;

//   (上面那四个拒绝类,) —— "这是不是拒绝"只问这一句。
extern PyObject* g_refusal_types;

//   解释器起停时把它交给 PyImport_AppendInittab（`import mmdm` 那一个名字就指向它）。
PyObject* PyInit_mmdm();

}  // namespace mmdm

#endif
