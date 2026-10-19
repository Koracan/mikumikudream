#include "gui/i18n.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QLocale>
#include <QtCore/QStringList>

#include <algorithm>
#include <cctype>
#include <map>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace i18n {
namespace {

const char* const kLanguageEnv = "MMDM_UI_LANG";
const char* const kCatalogEnv = "MMDM_I18N_CATALOG";
const char* const kCatalogSubdir = "i18n";
const char* const kCatalogName = "catalog.tsv";
const char* const kDefaultLanguage = "en";

struct State {
    Language language = Language::English;
    std::string request;    // 点名的那个：$MMDM_UI_LANG，没给就是系统区域名
    std::string locale;     // QLocale::system().name()
    std::string fallback;   // 为什么落到英文（认出中文/英文时为空）
    bool request_known = false;
    std::map<std::pair<std::string, std::string>, std::string> table;
    std::vector<std::pair<int, std::function<void()>>> hooks;
    Catalog catalog;
    std::string notice;
    int next_hook = 1;
};

std::string lower_ascii(std::string value) {
    std::transform(value.begin(), value.end(), value.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return value;
}

std::string trimmed(const QString& text) { return text.trimmed().toStdString(); }

bool good_key(const std::string& key) {
    if (key.empty()) return false;
    for (char c : key) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '.' || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}

bool good_language(const std::string& code) {
    if (code.size() < 2 || code.size() > 5) return false;
    for (char c : code) {
        if (c < 'a' || c > 'z') return false;
    }
    return true;
}

std::string base_language(const std::string& name) {
    const std::size_t cut = name.find_first_of("_-");
    return lower_ascii(cut == std::string::npos ? name : name.substr(0, cut));
}

Language language_from_name(const std::string& name, bool* known) {
    *known = true;
    const std::string base = base_language(name);
    if (base == "zh") return Language::Chinese;
    if (base == "en") return Language::English;
    *known = false;
    return Language::English;
}

std::string catalog_path() {
    const std::string given = trimmed(qEnvironmentVariable(kCatalogEnv));
    if (!given.empty()) return given;
    const QString dir = QCoreApplication::instance() != nullptr
                            ? QCoreApplication::applicationDirPath()
                            : QString::fromUtf8(".");
    const QString relative = QString::fromUtf8("%1/%2").arg(QString::fromUtf8(kCatalogSubdir),
                                                             QString::fromUtf8(kCatalogName));
    return QDir(dir).filePath(relative).toStdString();
}

void parse_catalog(State& state) {
    state.catalog = Catalog{};
    // 报出去的是**相对写法**：这一句会进探针输出，而探针输出要在净化环境里被读、被对账，
    // 所以不带构建机的绝对前缀。
    const std::string given = trimmed(qEnvironmentVariable(kCatalogEnv));
    state.catalog.candidate = given.empty() ? std::string(kCatalogSubdir) + "/" + kCatalogName : given;
    QFile file(QString::fromStdString(catalog_path()));
    if (!file.open(QIODevice::ReadOnly)) {
        state.catalog.problem = "cannot open " + state.catalog.candidate;
        state.notice = "[!] i18n catalog not loaded (tried " + state.catalog.candidate +
                       "): " + state.catalog.problem;
        return;
    }
    const QString text = QString::fromUtf8(file.readAll());
    file.close();
    std::size_t bad = 0;
    const QStringList lines = text.split(QLatin1Char('\n'));
    for (int index = 0; index < lines.size(); ++index) {
        QString line = lines.at(index);
        if (line.endsWith(QLatin1Char('\r'))) {
            line.chop(1);
            ++bad;   // 行尾规则说这里是 LF：带着 CR 的行按坏行记（判据另有一条单独钉行尾）
        }
        if (line.isEmpty() || line.startsWith(QLatin1Char('#'))) continue;
        const QStringList fields = line.split(QLatin1Char('\t'));
        if (fields.size() != 3) {
            ++bad;
            continue;
        }
        const std::string key = fields.at(0).toStdString();
        const std::string code = lower_ascii(fields.at(1).toStdString());
        const std::string value = fields.at(2).toStdString();
        if (!good_key(key) || !good_language(code) || value.empty() ||
            !state.table.emplace(std::make_pair(key, code), value).second) {
            ++bad;   // 坏字段 / 重复的 (key, 语言)：后者留第一条
        }
    }
    state.catalog.loaded = true;
    state.catalog.entries = state.table.size();
    state.catalog.skipped = bad;
    if (bad > 0) {
        state.catalog.problem = std::to_string(bad) + " unusable line(s) in " +
                                state.catalog.candidate;
        // 读到了但读坏了与读不到一样要看得见：坏掉的行对应的 key 会走回落，文案会变得不一样。
        state.notice = "[!] i18n catalog loaded with " + state.catalog.problem;
    }
}

State& state() {
    static State instance = [] {
        State built;
        built.locale = QLocale::system().name().toStdString();
        built.request = trimmed(qEnvironmentVariable(kLanguageEnv));
        if (built.request.empty()) built.request = built.locale;
        built.language = language_from_name(built.request, &built.request_known);
        if (!built.request_known) {
            built.fallback = "no catalog language for " + built.request + " (English)";
        }
        parse_catalog(built);
        return built;
    }();
    return instance;
}

}  // namespace

Language language() { return state().language; }

const char* language_code(Language value) {
    return value == Language::Chinese ? "zh" : kDefaultLanguage;
}

QString language_name(Language value) { return tr(std::string("language.") + language_code(value)); }

QString tr(const std::string& key) {
    if (key.empty()) return QString();
    State& current = state();
    const auto found = current.table.find(std::make_pair(key, std::string(language_code(current.language))));
    if (found != current.table.end()) return QString::fromStdString(found->second);
    const auto fallback = current.table.find(std::make_pair(key, std::string(kDefaultLanguage)));
    if (fallback != current.table.end()) return QString::fromStdString(fallback->second);
    return QString::fromStdString(key);
}

QString tr(const char* key) { return tr(std::string(key != nullptr ? key : "")); }

// 动作那一族的 key 从稳定名长出来：app_actions() 的 name 是**唯一**那份来源，菜单项上印的、
// 报告里"还没做"那一行、以及打包器读到的 therefore 是同一份查表（不许两边各写一份文案）。
std::string action_key_suffix(const std::string& name) {
    const std::string prefix = "mmdm_action_";
    return name.rfind(prefix, 0) == 0 ? name.substr(prefix.size()) : name;
}

QString action_label(const std::string& name) { return tr("action." + action_key_suffix(name)); }

QString action_tip(const std::string& name) { return tr("action_tip." + action_key_suffix(name)); }

std::vector<std::string> supported_languages() { return {kDefaultLanguage, "zh"}; }

bool language_named(const std::string& code, Language* out) {
    for (const std::string& name : supported_languages()) {
        if (code != name) continue;
        bool known = false;
        const Language value = language_from_name(name, &known);
        if (!known) return false;
        if (out != nullptr) *out = value;
        return true;
    }
    return false;
}

std::string language_codes_text(const std::string& separator) {
    std::string text;
    for (const std::string& name : supported_languages()) {
        if (!text.empty()) text += separator;
        text += name;
    }
    return text;
}

void set_language(Language value) {
    State& current = state();
    if (current.language == value) return;
    current.language = value;
    current.fallback.clear();
    for (const auto& hook : current.hooks) {
        if (hook.second) hook.second();
    }
}

int on_language_changed(std::function<void()> hook) {
    State& current = state();
    const int handle = current.next_hook++;
    current.hooks.emplace_back(handle, std::move(hook));
    return handle;
}

void forget_language_hook(int handle) {
    State& current = state();
    current.hooks.erase(std::remove_if(current.hooks.begin(), current.hooks.end(),
                                       [handle](const auto& hook) { return hook.first == handle; }),
                         current.hooks.end());
}

const Catalog& catalog() { return state().catalog; }

std::string catalog_notice() { return state().notice; }

std::string language_request() { return state().request; }

std::string system_locale() { return state().locale; }

std::string language_fallback() { return state().fallback; }

}  // namespace i18n
}  // namespace gui
}  // namespace mmdm
