# one bone, one block and one still key: the smallest fixture this language writes.
# declaration order is the write order; a field a record does not name keeps the POD's own default.
# a name is a symbol in quotes: this file declares the ones it owns, and the MMD standard names are the
# language's. a text value is quoted prose, and every number lives in one slot: numbers, (x,y,z) tuples
# and words are all that v1 knows.
# the vmd line declares what this motion is and what it measures (kind=model_motion, measures=bone):
# a spec whose content does not agree with those two words is refused before a byte is written.
fixture one-bone-block

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.structure-group" = "構造グループ"
symbol "bone.block" = "ブロック"
symbol "material.bare" = "材質"

pmx model_name="model.structure-group" model_name_en="one-bone-block"

bone name="bone.block" name_en="block" position=(0,0,0) parent_index=none tail_offset=(0,1,0)

quad bone="bone.block" center=(0,1,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=reverse

material name="material.bare" name_en="bare" diffuse=(0.8,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

vmd version=2 model_name="model.structure-group" kind=model_motion measures=bone

bone_key bone_name="bone.block" frame=0
