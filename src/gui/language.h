#pragma once

#include <QtCore/QString>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The two languages this build has. Which one a run is in is decided once, at the first question asked of this
//   module: the language named in the environment, or the system locale's language when nothing was named.
enum class Language { English, Chinese };

Language language();
const char *language_code(Language language);
void choose_language(Language language);
bool a_language_is_named(const std::string &code, Language *out);
std::vector<std::string> supported_languages();
//   The languages this build has as the one list a cell declares: the values a script reads and the sentence a refusal
//   names are both this, so adding a language is one line above.
std::string supported_languages_text(const std::string &separator);

//   One line of the catalog. A key the catalog does not carry comes back as the key itself, so a missing translation is
//   visible in the window instead of silently empty.
QString tr(const char *key);
QString tr(const std::string &key);

//   Whether the loaded catalog carries a line for this key in this language. tr() falls back to English and then to
//   the key itself, so it cannot answer this: a missing line is exactly what the fallback hides.
bool catalog_holds(const std::string &key, const std::string &language);

//   A menu entry's label and status text, from the stable name of the entry (mmdm_action_new_project -> action.new_project).
QString an_action_label(const std::string &name);
QString an_action_tip(const std::string &name);
QString a_menu_title(const std::string &object_name);

//   The four titles the menu bar shows in this language, joined the way the language reading spells them: one name per
//   menu, in the order the bar holds them. They are the catalog's own lines, so nothing else has to know them.
std::string menu_titles_text();

//   What the catalog read: which file it tried, whether it opened, how many lines it kept and how many it could not use.
//   The window's own i18n line and the language cell in the status bar both read this one record.
struct CatalogRecord {
    std::string candidate;
    bool loaded = false;
    std::size_t entries = 0;
    std::size_t skipped = 0;
    std::string problem;
};

const CatalogRecord &catalog();
std::string catalog_notice();

}
}
