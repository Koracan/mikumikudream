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

Language language();
const char* language_code(Language language);
QString language_name(Language language);

bool language_named(const std::string& code, Language* out);
std::string language_codes_text(const std::string& separator);

QString tr(const char* key);
QString tr(const std::string& key);

void set_language(Language language);

int on_language_changed(std::function<void()> hook);
void forget_language_hook(int handle);

QString action_label(const std::string& name);
QString action_tip(const std::string& name);

std::vector<std::string> supported_languages();

struct Catalog {
    std::string candidate;
    bool loaded = false;
    std::size_t entries = 0;
    std::size_t skipped = 0;
    std::string problem;
};
const Catalog& catalog();

std::string catalog_notice();

std::string language_request();
std::string system_locale();
std::string language_fallback();

}
}
}
