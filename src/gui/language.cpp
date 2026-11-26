#include "gui/language.h"

#include "core/text_builder.h"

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

bool a_key_catalog_takes(const std::string &key) {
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

bool a_language_code_catalog_takes(const std::string &code) {
    if (code.size() < 2 || code.size() > 5)
        return false;
    for (char c : code) {
        if (c < 'a' || c > 'z')
            return false;
    }
    return true;
}

std::string catalog_path() {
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

    //   The Python reader in this process takes the language from the environment too, so every switch has to land
    //   there, and both a first pick off the system locale and a later one go through here.
    void speak(Language asked) {
        language = asked;
        qputenv(kLanguageEnv, QByteArray(language_code(asked)));
    }

    void read_catalog() {
        const std::string path = catalog_path();
        catalog.candidate = QString::fromUtf8(qgetenv(kCatalogEnv)).trimmed().isEmpty()
                                ? TextBuilder().literal(kCatalogSubdir).literal("/").literal(kCatalogName).take()
                                : path;
        //   The Python reader looks the file up by this name, so the file this window resolved is the one published.
        qputenv(kCatalogEnv, QByteArray::fromStdString(path));
        QFile file(QString::fromStdString(path));
        if (!file.open(QIODevice::ReadOnly)) {
            catalog.problem = TextBuilder().literal("cannot open ").literal(catalog.candidate).take();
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
            if (!a_key_catalog_takes(key) || !a_language_code_catalog_takes(code) || value.empty() ||
                !table.emplace(std::make_pair(key, code), value).second)
                ++unusable;
        }
        catalog.loaded = true;
        catalog.entries = table.size();
        catalog.skipped = unusable;
        if (unusable > 0)
            catalog.problem = TextBuilder()
                                  .integer(static_cast<long long>(unusable))
                                  .literal(" unusable line(s) in ")
                                  .literal(catalog.candidate)
                                  .take();
    }

    QString line_for(const std::string &key) const {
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

Records &records() {
    static Records records = [] {
        Records built;
        std::string asked = qEnvironmentVariable(kLanguageEnv).trimmed().toStdString();
        if (asked.empty())
            asked = QLocale::system().name().toStdString();
        built.speak(base_language(asked) == "zh" ? Language::Chinese : Language::English);
        built.read_catalog();
        return built;
    }();
    return records;
}

std::string name_behind(const std::string &name, const char *const prefix) {
    const std::string head = prefix;
    return name.rfind(head, 0) == 0 ? name.substr(head.size()) : name;
}

}

Language language() { return records().language; }

const char *language_code(Language language) { return language == Language::Chinese ? "zh" : "en"; }

void choose_language(Language language) { records().speak(language); }

std::vector<std::string> supported_languages() { return {"en", "zh"}; }

std::string supported_languages_text(const std::string &separator) {
    TextBuilder text;
    for (const std::string &one : supported_languages()) {
        if (text.value().size() != 0)
            text.literal(separator);
        text.literal(one);
    }
    return text.take();
}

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

QString tr(const std::string &key) { return records().line_for(key); }

bool catalog_holds(const std::string &key, const std::string &language) {
    const auto &table = records().table;
    return table.find(std::make_pair(key, lower_ascii(language))) != table.end();
}

QString tr(const char *key) { return tr(std::string(key != nullptr ? key : "")); }

QString an_action_label(const std::string &name) {
    return tr(TextBuilder().literal("action.").literal(name_behind(name, "mmdm_action_")).take());
}

QString an_action_tip(const std::string &name) {
    return tr(TextBuilder().literal("action_tip.").literal(name_behind(name, "mmdm_action_")).take());
}

QString a_menu_title(const std::string &object_name) {
    return tr(TextBuilder().literal("menu.").literal(name_behind(object_name, "mmdm_menu_")).take());
}

std::string menu_titles_text() {
    QStringList titles;
    for (const char *key : {"menu.file", "menu.edit", "menu.view", "menu.help"}) {
        QString title = tr(key);
        title.remove(QLatin1Char('&'));
        titles << title;
    }
    return titles.join(QLatin1Char(',')).toStdString();
}

const CatalogRecord &catalog() { return records().catalog; }

std::string catalog_notice() {
    const CatalogRecord &record = records().catalog;
    if (record.problem.empty())
        return std::string();
    if (!record.loaded)
        return TextBuilder()
            .literal("[!] i18n catalog not loaded (tried ")
            .literal(record.candidate)
            .literal("): ")
            .literal(record.problem)
            .take();
    return TextBuilder().literal("[!] i18n catalog loaded with ").literal(record.problem).take();
}

}
}
