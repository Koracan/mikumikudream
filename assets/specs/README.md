# Spec texts

One file here is one fixture: a PMX model and a VMD motion, written by the
`_generate_fixtures` operator, which reads `spec_dir` (this directory is its default) and writes the `output_dir`
a call names.

Declaration order is the write order. Records of one section land on disk in the order they appear, and the
keys of one track land in the order they appear; nothing sorts by frame number or by name. The sections
themselves keep the order of the file format (materials, bones, morphs, display frames, rigid bodies, joints,
soft bodies; bone, morph, camera, light, self shadow, ik) whatever order the lines were declared in: a record
only sees what is declared above it, so a reference that points forward is refused, not resolved later. A
child row belongs to the record above it (ik_link to the bone, morph_* to the morph, frame_element to the
display frame, soft_body_anchor and pinned_vertex to the soft body, ik_enable to the ik_key, tri to the
material).

A field name is the field of the io struct it lands in (`src/io/pmx_file.h`, `src/io/vmd_file.h`), one
table row per field. The two surface rows are the exception: `quad` takes the corners and the skinning of
the four vertices it grows, `tri` takes three vertex indices of vertices already written and grows none.
A name is a quoted symbol; an index field is a quoted symbol too, or the word `none`
for -1; an enum is one of the words of its table; flags are those words in a tuple; a field a record does
not name keeps the POD default. `camera_key` is the one record that must name every field of its table.

A fixture owns the names it writes. `symbol "bone.block" = "ブロック"` declares one, above the
lines that use it, and the bytes carry the text. The words of the MMD standard skeleton and its morphs are
not a fixture's: they are the language's, one table beside the parser, and a spec writes them (`bone.center`,
`morph.blink`) without declaring anything. A fixture declaring one of those is refused: a name with two
sources is a name that can disagree with itself.

The `vmd` record names every field of its table, and two of them are declarations: `kind` is
`model_motion` or `camera_motion`, and `measures` is the one section the fixture exists to judge
(`bone`, `morph`, `camera`, `light` or `ik` -- the section names of the file). The writer refuses a spec whose
content does not agree with those two words: a model motion carrying a camera section, a camera motion carrying
bone/morph/IK keys, a camera motion without a camera key, a model motion with neither bone nor morph keys, a
declared section the content does not carry, and a declared section with a non-empty camera or light section in
front of it. The measured fact behind the camera half: a non-empty camera section makes MMD stop reading every
section behind it, so "that section was not read" would pass for "different semantics". There is no exemption
list -- a spec that disagrees with itself does not generate at all.

`all-sections.spec` writes one of each section; `one-bone-block.spec` and `camera-track.spec` are the
smallest samples of a model motion and a camera motion; `material-morph.spec` is two quads where one
material morph rewrites the second quad's colour, so the picture changes with that weight and nothing else;
`arms-without-ik.spec` is the model the controller
tickets judge against: the MMD standard arm chain with a twist bone in the middle (driven by append), the
shoulder above it and outside the chain, the model's own leg IK with joint limits, and no IK on the arms.
