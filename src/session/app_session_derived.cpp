#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace session {

void AppSession::the_call_ended() { derived_.settle(); }

void AppSession::settle_the_derived_budget() { derived_.settle(); }

std::string AppSession::derived_store_ledger_json() const { return derived_.ledger_json(); }

std::string AppSession::derived_store_ledger_text() const { return derived_.ledger_text(); }

bool AppSession::set_the_derived_store_budget(long long bytes, std::string *problem) {
    if (bytes <= 0) {
        if (problem != nullptr)
            *problem = "the derived store's budget is a positive number of bytes (" + std::to_string(bytes) +
                       " is not one): a store with no budget is not this store";
        return false;
    }
    derived_.budget_bytes = bytes;
    return true;
}

}
}
