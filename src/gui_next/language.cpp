#include "gui_next/language.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QLocale>
#include <QtCore/QStringList>
#include <QtCore/qtenvironmentvariables.h>

#include <algorithm>
#include <cctype>
#include <map>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

const char *const kLanguageEnv = "MMDM_UI_LANG";
const char *const kCatalogEnv = "MMDM_I18N_CATALOG";
const char *const kCatalogSubdir = "i18n";
const char *const kCatalogName = "catalog.tsv";

std::string lower_ascii(std::string value) {
    std::transform(value.begin(), value.end(), value.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return value;
}

std::string base_language(const std::string &name) {
    const std::size_t cut = name.find_first_of("_-");
    return lower_ascii(cut == std::string::npos ? name : name.substr(0, cut));
}

bool a_key_the_catalog_takes(const std::string &key) {
    if (key.empty())
        return false;
    for (char c : key) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' ||
                        c == '_' || c == '-';
        if (!ok)
            return false;
    }
    return true;
}

bool a_language_code_the_catalog_takes(const std::string &code) {
    if (code.size() < 2 || code.size() > 5)
        return false;
    for (char c : code) {
        if (c < 'a' || c > 'z')
            return false;
    }
    return true;
}

std::string the_catalog_path() {
    const QString given = qEnvironmentVariable(kCatalogEnv).trimmed();
    if (!given.isEmpty())
        return given.toStdString();
    const QString dir =
        QCoreApplication::instance() != nullptr ? QCoreApplication::applicationDirPath() : QString::fromUtf8(".");
    return QDir(dir)
        .filePath(QString::fromUtf8("%1/%2").arg(QString::fromUtf8(kCatalogSubdir), QString::fromUtf8(kCatalogName)))
        .toStdString();
}

struct Records {
    Language language = Language::English;
    std::map<std::pair<std::string, std::string>, std::string> table;
    CatalogRecord catalog;

    void read_the_catalog() {
        catalog.candidate = QString::fromUtf8(qgetenv(kCatalogEnv)).trimmed().isEmpty()
                                ? std::string(kCatalogSubdir) + "/" + kCatalogName
                                : the_catalog_path();
        QFile file(QString::fromStdString(the_catalog_path()));
        if (!file.open(QIODevice::ReadOnly)) {
            catalog.problem = "cannot open " + catalog.candidate;
            return;
        }
        const QString text = QString::fromUtf8(file.readAll());
        file.close();
        std::size_t unusable = 0;
        const QStringList lines = text.split(QLatin1Char('\n'));
        for (const QString &raw : lines) {
            if (raw.isEmpty() || raw.startsWith(QLatin1Char('#')))
                continue;
            const QStringList fields = raw.split(QLatin1Char('\t'));
            if (fields.size() != 3) {
                ++unusable;
                continue;
            }
            const std::string key = fields.at(0).toStdString();
            const std::string code = lower_ascii(fields.at(1).toStdString());
            const std::string value = fields.at(2).toStdString();
            if (!a_key_the_catalog_takes(key) || !a_language_code_the_catalog_takes(code) || value.empty() ||
                !table.emplace(std::make_pair(key, code), value).second)
                ++unusable;
        }
        catalog.loaded = true;
        catalog.entries = table.size();
        catalog.skipped = unusable;
        if (unusable > 0)
            catalog.problem = std::to_string(unusable) + " unusable line(s) in " + catalog.candidate;
    }

    QString the_line_for(const std::string &key) const {
        if (key.empty())
            return QString();
        const char *const first = language == Language::Chinese ? "zh" : "en";
        const auto found = table.find(std::make_pair(key, std::string(first)));
        if (found != table.end())
            return QString::fromStdString(found->second);
        const auto english = table.find(std::make_pair(key, std::string("en")));
        if (english != table.end())
            return QString::fromStdString(english->second);
        return QString::fromStdString(key);
    }
};

Records &the_records() {
    static Records records = [] {
        Records built;
        std::string asked = qEnvironmentVariable(kLanguageEnv).trimmed().toStdString();
        if (asked.empty())
            asked = QLocale::system().name().toStdString();
        built.language = base_language(asked) == "zh" ? Language::Chinese : Language::English;
        built.read_the_catalog();
        return built;
    }();
    return records;
}

std::string the_name_behind(const std::string &name, const char *const prefix) {
    const std::string head = prefix;
    return name.rfind(head, 0) == 0 ? name.substr(head.size()) : name;
}

}

Language the_language() { return the_records().language; }

const char *language_code(Language language) { return language == Language::Chinese ? "zh" : "en"; }

void choose_the_language(Language language) { the_records().language = language; }

std::vector<std::string> supported_languages() { return {"en", "zh"}; }

bool a_language_is_named(const std::string &code, Language *out) {
    for (const std::string &name : supported_languages()) {
        if (name != code)
            continue;
        if (out != nullptr)
            *out = base_language(name) == "zh" ? Language::Chinese : Language::English;
        return true;
    }
    return false;
}

QString tr(const std::string &key) { return the_records().the_line_for(key); }

bool the_catalog_holds(const std::string &key, const std::string &language) {
    const auto &table = the_records().table;
    return table.find(std::make_pair(key, lower_ascii(language))) != table.end();
}

QString tr(const char *key) { return tr(std::string(key != nullptr ? key : "")); }

QString an_action_label(const std::string &name) { return tr("action." + the_name_behind(name, "mmdm_action_")); }

QString an_action_tip(const std::string &name) { return tr("action_tip." + the_name_behind(name, "mmdm_action_")); }

QString a_menu_title(const std::string &object_name) {
    return tr("menu." + the_name_behind(object_name, "mmdm_menu_"));
}

const CatalogRecord &the_catalog() { return the_records().catalog; }

std::string catalog_notice() {
    const CatalogRecord &record = the_records().catalog;
    if (record.problem.empty())
        return std::string();
    if (!record.loaded)
        return "[!] i18n catalog not loaded (tried " + record.candidate + "): " + record.problem;
    return "[!] i18n catalog loaded with " + record.problem;
}

}
}
