#include "gui_next/catalog_check.h"

#include "gui_next/action_table.h"
#include "gui_next/language.h"

namespace mmdm {
namespace gui {
namespace {

std::string the_action_key(const std::string &name) {
    const std::string head = "mmdm_action_";
    return "action." + (name.rfind(head, 0) == 0 ? name.substr(head.size()) : name);
}

void note_the_key(CatalogCheck &check, const std::string &key) {
    for (const std::string &language : check.languages) {
        if (!the_catalog_holds(key, language))
            check.gaps.push_back(CatalogGap{key, language});
    }
}

}

CatalogCheck check_the_catalog() {
    CatalogCheck check;
    const CatalogRecord &record = the_catalog();
    check.loaded = record.loaded;
    check.candidate = record.candidate;
    check.problem = record.problem;
    check.languages = supported_languages();
    for (const MenuTitle &one : the_menus()) {
        ++check.menu_keys;
        note_the_key(check, one.catalog_key);
    }
    for (const MenuAction &row : the_menu_actions()) {
        ++check.action_keys;
        note_the_key(check, the_action_key(row.name));
    }
    return check;
}

std::string the_catalog_counts(const CatalogCheck &check) {
    std::string languages;
    for (const std::string &one : check.languages)
        languages += (languages.empty() ? "" : ",") + one;
    return "i18n catalog: menu.*=" + std::to_string(check.menu_keys) +
           " action.*=" + std::to_string(check.action_keys) + " languages=" + languages +
           " gaps=" + std::to_string(check.gaps.size());
}

std::string the_catalog_failures(const CatalogCheck &check) {
    if (!check.loaded)
        return "[FAIL]   i18n catalog [menu.* / action.*]: cannot check where the labels come from: " + check.problem +
               " (tried " + check.candidate + ")";
    std::string lines;
    for (const CatalogGap &gap : check.gaps) {
        const std::string line = "[FAIL]   " + gap.key + " [i18n " + gap.language +
                                 "]: the catalog has no line for this menu label in this language";
        lines += (lines.empty() ? "" : "\n") + line;
    }
    return lines;
}

}
}
