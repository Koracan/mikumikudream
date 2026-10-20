#pragma once

#include <string>

namespace mmdm {
namespace gui {

//  空串 = 可以起：要么 QT_QPA_PLATFORM 没点名（那天用 Qt 自己的缺省平台），要么点名的每个平台的
//  q<name>.dll 都在某个平台插件目录里。
std::string platform_plugin_refusal();

//  每个要建 QApplication 的入口在此之前的那一句：没点名平台就选 offscreen，然后平台起不来就打印并停下。
//  它停在这里而不返回，因为每个调用点的下一句就是要建的那个 QApplication。
void use_offscreen_unless_overridden_or_stop();

//  「起不来」那句话只有这一处措辞与这一处输出；窗口那条路把退出码返回，无头入口拿它去停。
int say_platform_refusal(const std::string &refusal);

}
}
