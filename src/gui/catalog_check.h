#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

struct CatalogGap {
    std::string key;
    std::string language;
};

//   What the catalog check counted and what it could not find. The check is about provenance and not about text:
//   every menu title and every menu row names a key, and every language this build has needs a line for it.
struct CatalogCheck {
    bool loaded = false;
    std::string candidate;
    std::string problem;
    std::size_t menu_keys = 0;
    std::size_t action_keys = 0;
    std::vector<std::string> languages;
    std::vector<CatalogGap> gaps;
};

CatalogCheck check_the_catalog();

//   The counts the check stands on, in the one line the smoke entry prints.
std::string the_catalog_counts(const CatalogCheck &check);

//   One failure line per missing key/language pair, or the one line that says the catalog did not load; empty when
//   every menu label has a source in every language.
std::string the_catalog_failures(const CatalogCheck &check);

}
}
