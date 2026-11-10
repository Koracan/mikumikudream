// 不用 assert：Release 构建会把它优化掉，改用自报行与退出码
#include "core/model_asset.h"
#include "io/pmx_reader.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

struct NameReport {
    const char *case_name = "";
    std::size_t bones = 0;
    std::size_t wrong = 0;
    std::size_t walked_wrong = 0;
    int absent = 0;
    int absent_walked = 0;
};

void print(const NameReport &report) {
    std::printf("BONENAMES case=%s bones=%zu wrong=%zu walked_wrong=%zu absent=%d absent_walked=%d cells=6\n",
                report.case_name, report.bones, report.wrong, report.walked_wrong, report.absent, report.absent_walked);
}

//   一根骨的号与它的名字必须互相找得到：建好的那一份与被走过的那一份，交回同一个号。
NameReport the_same_bone(const mmdm::DeformSkeleton &indexed, const mmdm::DeformSkeleton &walked,
                         const char *case_name) {
    NameReport report;
    report.case_name = case_name;
    report.bones = indexed.bones.size();
    for (std::size_t i = 0; i < indexed.bones.size(); i++) {
        const mmdm::BoneIndex found = indexed.find(indexed.bones[i].name);
        if (found != static_cast<mmdm::BoneIndex>(i))
            report.wrong++;
        if (walked.find(indexed.bones[i].name) != found)
            report.walked_wrong++;
    }
    const std::string missing = "no bone answers to this name";
    report.absent = indexed.find(missing) == -1 ? 1 : 0;
    report.absent_walked = walked.find(missing) == -1 ? 1 : 0;
    return report;
}

mmdm::DeformSkeleton the_walk_over(const mmdm::DeformSkeleton &skeleton) {
    mmdm::DeformSkeleton walked;
    walked.bones = skeleton.bones;
    return walked;
}

mmdm::DeformSkeleton a_skeleton_of(const std::vector<std::string> &names, bool with_the_index) {
    mmdm::DeformSkeleton skeleton;
    skeleton.bones.resize(names.size());
    for (std::size_t i = 0; i < names.size(); i++) {
        skeleton.bones[i].name = names[i];
        skeleton.bones[i].index = static_cast<mmdm::BoneIndex>(i);
    }
    if (with_the_index)
        skeleton.names.build(skeleton.bones);
    return skeleton;
}

}

int main(int argc, char **argv) {
    std::printf("INSTRUMENT version=1 lines=3 cells=2\n");
    if (argc < 2) {
        std::printf("PROBLEM the instrument needs one model file path\n");
        return 2;
    }
    mmdm::ModelAsset loaded;
    std::string error;
    if (!mmdm::load_model_file(argv[1], loaded, error)) {
        std::printf("PROBLEM the instrument could not read its model: %s\n", error.c_str());
        return 2;
    }
    print(the_same_bone(loaded.skeleton, the_walk_over(loaded.skeleton), "the-model-this-repository-ships"));

    const std::vector<std::string> twins = {"the same name", "the same name", "another name"};
    print(the_same_bone(a_skeleton_of(twins, true), a_skeleton_of(twins, false), "two-bones-one-name"));

    const std::vector<std::string> none;
    print(the_same_bone(a_skeleton_of(none, true), a_skeleton_of(none, false), "no-bones-at-all"));
    return 0;
}
