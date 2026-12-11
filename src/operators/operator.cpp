#include "operators/operator.h"

namespace mmdm {
namespace operators {

bool is_a_promised_name(std::string_view name) { return !name.empty() && name.front() != '_'; }

}
}
