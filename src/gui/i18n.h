#pragma once

#include <QtCore/QString>

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace i18n {

enum class Language { English, Chinese };

// 启动时按系统区域选一次（$MMDM_UI_LANG 能显式点名）；之后由 set_language 改。
Language language();
const char* language_code(Language language);
QString language_name(Language language);

bool language_named(const std::string& code, Language* out);
std::string language_codes_text(const std::string& separator);

// 窗口里每一句面向人的文案都从这里出。回落链是**三段**，任何一段都不许空、不许抛：
//   1. 目录里有这一种语言的这一条  -> 那一句；
//   2. 没有这一种语言，但有英文默认 -> 英文默认（目录里每条都带 en 行）；
//   3. 连英文默认都没有（目录没读到 / key 不在目录里）-> key 本身。
QString tr(const char* key);
QString tr(const std::string& key);

void set_language(Language language);

// 改语言之后窗口要重画的那些标题（Qt 自己管的那些）靠这个钩子；返回句柄，窗口析构时还回去。
int on_language_changed(std::function<void()> hook);
void forget_language_hook(int handle);

// 动作那一族的 key 从**稳定名**长出来（app_actions() 里的 name）：菜单项上印的那一句（label）
// 与报告 / 状态提示用的那句人话（what）都从这里取，于是渲染、报告与打包器读到的永远是同一份。
QString action_label(const std::string& name);
QString action_tip(const std::string& name);

// 目录里该有哪些语言（打包器按它枚举：一份语言一个 README 版本）。
std::vector<std::string> supported_languages();

struct Catalog {
    std::string candidate;   // 试过的那一条路径（相对写法：不含构建机前缀）
    bool loaded = false;
    std::size_t entries = 0;
    std::size_t skipped = 0;  // 读到了但**用不了**的行数（坏行 / CRLF / 重复）
    std::string problem;      // 没读到的原因；读到但有坏行时是那些行的计数
};
const Catalog& catalog();

// 目录没读到时贴在状态栏上的那一句。它是**诊断**：说话的对象是 i18n 这一层自己，
// 所以它是英文接口文本，不进目录（目录正是它缺的那份东西）。
std::string catalog_notice();

// 这三条是「为什么是现在这一种语言」的读数（探针那条 [I18N] 行报的就是它们）。
std::string language_request();   // $MMDM_UI_LANG，没给时是系统区域名
std::string system_locale();      // QLocale::system().name()
std::string language_fallback();  // 落到英文的理由（认出中文/英文时是空串）

}  // namespace i18n
}  // namespace gui
}  // namespace mmdm
