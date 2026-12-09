# two quads, one material morph: the second quad's material colour is the one the morph rewrites, so the
# picture this fixture draws changes with a weight and with nothing else. The morph is a material morph
# (PMX type 8); its offset moves one material's diffuse from where the asset put it toward red.
fixture material-morph

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.material-morph" = "材質形態"
symbol "material.bare" = "材質"
symbol "material.blush" = "照れ"
symbol "morph.blush" = "照れ"

pmx version=2.1 model_name="model.material-morph" model_name_en="material morph"

material name="material.bare" name_en="bare" diffuse=(0.8,0.8,0.8,1) ambient=(0.5,0.5,0.5) index_count=6
material name="material.blush" name_en="blush" diffuse=(0.8,0.8,0.8,1) ambient=(0.5,0.5,0.5) index_count=6

bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0)

quad bone="bone.center" center=(-1.2,8,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=reverse
quad bone="bone.center" center=(1.2,8,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=reverse

morph name="morph.blush" name_en="blush" category=other type=material
morph_material material_index="material.blush" operation=multiply diffuse=(2,0.4,0.4,1)

vmd version=2 model_name="model.material-morph" kind=model_motion measures=morph

morph_key morph_name="morph.blush" frame=0 weight=1
