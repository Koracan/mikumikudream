#pragma once

#include "fixtures/dsl/spec_language.h"

#include <cstddef>

namespace mmdm {
namespace fixtures {
namespace dsl {

// 记录表按段分文件放，关键字查找与关键字清单在 spec_tables.cpp 里按这三张表的次序拼起来：
// 段的次序是 PMX 文件自己的次序（构图那几段），然后是动作那几段。
extern const RecordRow kPmxBodyRecords[];
extern const std::size_t kPmxBodyRecordCount;
extern const RecordRow kPmxStructureRecords[];
extern const std::size_t kPmxStructureRecordCount;
extern const RecordRow kVmdRecords[];
extern const std::size_t kVmdRecordCount;

}
}
}
