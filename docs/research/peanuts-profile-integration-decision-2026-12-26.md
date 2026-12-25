# Peanuts profile integration — engineering decision and validation record

Date: 2026-12-26
Target branch: `experiment/peanuts-game-profiles`
Base branch: `main`
Scope: Persona 5 Strikers (0100801011C3E000) and L.A. Noire (0100830004FB6000)
Mode: source/GitHub audit; no proprietary game data used.

## Executive decision

**NO-GO for importing either Peanuts Native profile wholesale.** The source audit found concrete build-identity and integration blockers. The existing 3decker-NX profiles remain unchanged. No runtime compatibility claim is made.

The GitHub connector can now read both repositories. The Peanuts Native repository is available; earlier 404s were not a continuing access blocker. However, the two relevant Peanuts profiles are experimental/branch-specific and must not be treated as release-ready.

## Snapshot

- 3decker-NX default branch `main`: `a4e9a11dfb362fac5236cca868aad05b541b9c8b`.
- Experiment branch was compared against main: ahead by 1, behind by 0, exactly one existing documentation-only commit at the time of comparison.
- Peanuts Native default branch is `main`; repository access confirmed.
- No working tree, local toolchain, Android device, or APK artifact was available through this GitHub-only execution path.
- No source/profile files were modified by this audit.

## Persona 5 Strikers

### Verified identities

3decker-NX `dm/games/0100801011C3E000/game.tsv`:
- Blob SHA: `4e9f2dcddb0b31574a5a8b27c1dd29feea035df9`.
- Base v0 / 1.0.0.
- Main Build ID: `c4df04f647bdc727926348bd9a9918c8`.
- RomFS marker: `data/motor_rsc/FieldEditor4.rdb.bin_0`.
- `mem_used=0x4600000`.

Peanuts Native `dm/games/0100801011C3E000/game.tsv` on default main:
- Blob SHA: `935115945240ce9740a17caccc134da7cb4a7392`.
- Same v0 / 1.0.0 main Build ID.
- RomFS marker: `data/motor_rsc/system.rdb.bin`.
- Contains four `fps_lock` rows for the same main build and declares `fps_modes=30,60`.

### Findings

- **VERIFIED:** executable main Build ID agrees, but the RomFS marker differs. This is a content identity mismatch until checked against the exact dump; do not overwrite the 3decker marker.
- **VERIFIED:** the 3decker README describes a seven-function, all-or-nothing `MATCH_CUTS` timing patch and says the functions must all match before application.
- **VERIFIED:** the 3decker README explicitly identifies the missing 30 Hz fallback as open work. Its existing `option_patch` mechanism is offset-based, while P5S timing is function-matched. The README says the seven function offsets must be read from the player's own dump and every cut needs an expected/replacement word row.
- **VERIFIED:** the Peanuts default-main profile contains four `fps_lock` entries; the 3decker README says the 60 Hz timing implementation uses seven function fingerprints. These are not equivalent representations.
- **VERIFIED:** the 3decker experiment branch already contains `dm/games/0100801011C3E000/patches.tsv` (blob `97c53ee4e30e728025e888c8fc3a4c9fa87b3782`): seven `match_function` entries with their fingerprints and grouped `match_cut` original/replacement words, plus a binding that records 1.0.0 main validation. This is stronger evidence than the profile metadata alone.
- **UNKNOWN:** the absolute function start offsets in the user's exact v0 `main` NSO. The seven patch entries are function-relative and do not provide the absolute `main` offsets required by the existing `option_patch` mechanism. The NSO itself was not available as a file in this GitHub audit.
- **BLOCKER:** do not invent the seven absolute offsets or port the four Peanuts `fps_lock` rows as a substitute. The 30 Hz opt-out remains blocked until the exact NSO yields verified function starts and a complete reverse-word `option_patch` table, followed by rewriter-equivalence tests.

### Required completion evidence

1. Use the user's own matching v0 main NSO to resolve all seven function starts and cut words.
2. Verify all seven function fingerprints and exact original/replacement instruction words against Build ID `c4df04f647bdc727926348bd9a9918c8`.
3. Implement a narrowly scoped option that selects the game's original 30 Hz timing while retaining the current 60 Hz path by default; ensure startup and scene-reset writes are both restored consistently.
4. Run the rewriter-equivalence suite and tests for option on/off, malformed/missing offsets, and mismatch fail-closed behavior.
5. Build and test on Android; measure game-time versus wall-time in a controlled gameplay segment at 30 and 60 fps. Do not infer game speed from display FPS alone.

## L.A. Noire

### Verified identities

3decker-NX `dm/games/0100830004FB6000/game.tsv`:
- Blob SHA: `26a3163bb9d7f68d1de4c108b16bdc36a8d6d3c8`.
- Update 1.2 / v131072.
- Main Build ID: `40f973ce3b5ec8d79551bfd61fdd4301`.
- RomFS marker: `final/nx/populated.bd.big.nx`.
- Shader map is referenced by the README for 8,968 shaders.

Peanuts Native `dm/games/0100830004FB6000/game.tsv` on default main:
- Blob SHA: `82f2e11fb208f40c4f24bcfd2d7cb7669a9b6ee2`.
- Experimental base v0 / no update.
- Main Build ID: `ea92897a5be7ae42838b00eeb7a63415`.
- RomFS marker text is the same path as the 3decker update profile, but Peanuts explicitly says the base dump's RomFS identity/version remains unverified.
- Profile is explicitly not release-ready.

### Findings

- **VERIFIED:** the two profiles target different main Build IDs and different game versions. They must remain separate build rows; the Peanuts base v0 cannot replace the 3decker update 1.2 profile.
- **VERIFIED:** Peanuts profile comments state that the RomFS identity/version is unverified and capture remains gated on exact registered module set and matching RomFS/version identity.
- **VERIFIED:** the 3decker update 1.2 README says the shader map includes WAD arrays, loose GLSLC, boot captures and main shaders, and that the profile is not yet tested in 3decker-NX itself.
- **VERIFIED:** Peanuts Native `dm/games/0100830004FB6000/shader_map.tsv` is present on `main` (blob `c685aff55e06ee0f67220f48899bf417aacc15a6`), with 4,515 data rows: 942 vertex and 3,573 pixel entries across `vs_final.bin`, `ps_final.bin`, `ps_main.bin`, `vs_main.bin`, `vs_runtime.bin`, and `ps_runtime.bin`. The Peanuts profile README describes this as an experimental v0 map and says runtime GLSLC captures remain unverified.
- **VERIFIED:** the 3decker update 1.2 map is a different file (blob `216ef530c9aecad59ea88e91651e42384f643ff1`) with 8,968 rows: 1,834 vertex and 7,134 pixel entries. The two maps share source-path families but contain different control hashes and row counts; they are not interchangeable.
- **BLOCKER:** the base-v0 map's presence does not establish complete shader coverage or successful translation. Keep it as experimental evidence until the exact base v0 RomFS/package identity and map provenance are confirmed, runtime GLSLC needs are resolved, and the v0 map is tested independently. Do not borrow update 1.2 shader rows.
- **BLOCKER:** no game dumps, shader binaries, APKs, proprietary assets, or native libraries may be copied to GitHub.

### Required completion evidence

1. Match all six NSO module Build IDs and the RomFS marker to the same base v0 dump.
2. Produce a complete base-v0 shader inventory with provenance, and verify the shader reader can split/translate all required shader forms without borrowing update 1.2 evidence.
3. Confirm `game.py`, shader discovery, packer and runtime capture select the right build-specific shader data for v0 and v131072.
4. Run profile validation and shader tests for both builds, then build and device-test each build separately.
5. Keep the update 1.2 profile unchanged while base v0 remains experimental.

## Integration architecture and test findings

- `dm/games/game.py` stores multiple build rows in a profile and selects profile by base title ID. The build table distinguishes version strings and module Build IDs.
- The profile also has a single profile-level `shader_versions` key, so multi-build shader selection must be proven through the actual shader/build pipeline; simply appending another build row is not sufficient evidence.
- `dm/tools/tests/test_patches.py` checks build-ID ownership, patch table schema, function-match rules, and external profile selection. It does not itself prove game runtime compatibility.
- `dm/tools/nso_match.py` uses strict function fingerprints and original-byte checks; this is the preferred mechanism for build-independent matching where supported, rather than guessed offsets.
- `scripts/build_ipa_from_nsp.py` is the packaging path; its behavior must be checked with exact local inputs before any claim that a profile is buildable.

## Validation matrix

| Check | Result | Reason |
|---|---|---|
| GitHub access to both repos | PASS | Repository metadata and file reads succeeded |
| Profile/build identity comparison | PASS | Exact game.tsv blobs and Build IDs read |
| P5S option implementation | BLOCKED | Seven function-relative cut sets are present and the rewriter supports MATCH_CUTS; absolute function-start offsets needed by option_patch are still missing |
| L.A. Noire base-v0 profile integration | BLOCKED | RomFS identity and complete shader evidence remain unverified |
| Parser/profile tests | NOT RUN | No local checkout/runtime was available in this execution |
| Rewriter-equivalence tests | NOT RUN | Requires local test environment and exact source tree |
| Shader split/translation | NOT RUN | GitHub map metadata was inspected; no local split/translation run was available |
| Android APK build | NOT RUN | No build runner/toolchain was invoked |
| Android device validation | NOT RUN | No device session or APK was available |

## Final disposition

- Keep `main` untouched.
- Keep `experiment/peanuts-game-profiles` as an audit branch; no profile code or binary data added.
- Do not open a PR or merge.
- The next implementation cannot safely be completed from repository metadata alone. It requires local, exact-build game inputs and a runnable test/build environment. The missing inputs are not replaceable with guesses or upstream update data.


## 2026-12-26 follow-up correction

A second source pass recovered evidence that was not available in the first pass:

- The P5S seven-function patch table is present in the experiment branch. The remaining 30 Hz option blocker is specifically the missing absolute function-start offsets from the exact v0 main NSO, not missing function fingerprints or cut-word definitions.
- The L.A. Noire Peanuts base-v0 shader map is present and has 4,515 rows. The earlier statement that the map could not be retrieved was incomplete and is superseded by the verified blob SHA and row counts above.
- These corrections do not change the NO-GO decision: neither game has been built or validated in 3decker-NX on Android, and L.A. Noire's base-v0 map remains experimental rather than proven complete.

- **VERIFIED:** 3decker's `dm/tools/patch_nso.py` loads profile `MATCH_CUTS` tables and resolves them against function fingerprints; `dm/tools/nso_match.py` explicitly parses and validates `match_function` / `match_cut` rows. The existing seven-function P5S patch is therefore on a supported rewriter path.
- **VERIFIED:** `dm/games/game.py` validates `option_patch` rows as `<option ENV> <registered main build> <aligned absolute 0xoffset> <expected LE word> <replacement LE word>`, with duplicate-site and option-group checks. The P5S patch table supplies the function-relative cut offsets and exact instruction words, but not the absolute function start addresses. This confirms the blocker is address resolution from the exact v0 main NSO, not a missing rewriter feature or missing cut-word definitions.
