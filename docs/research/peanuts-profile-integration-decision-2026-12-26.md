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
- **UNKNOWN:** whether the exact Peanuts branch/device patch semantics and four offsets safely reproduce the full seven-function timing change. No matching NSO bytes or complete profile patch source were available to this run.
- **BLOCKER:** do not port the four offset rows as a substitute for the seven-function patch or invent missing option offsets. Do not change the default 60 Hz behavior until a reviewed opt-out design is implemented and tested.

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
- **VERIFIED:** the Peanuts profile has no `shader_map.tsv` content available on the default-main path through the file API in this audit; the profile metadata alone is insufficient to establish a complete shader inventory or translation compatibility.
- **BLOCKER:** do not add the base v0 as a usable second build until its complete module set, RomFS marker, package version, shader map and shader-source provenance are independently verified against the same base v0 dump.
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
| P5S option implementation | BLOCKED | Seven exact cut offsets/words and a validated option design are missing |
| L.A. Noire base-v0 profile integration | BLOCKED | RomFS identity and complete shader evidence remain unverified |
| Parser/profile tests | NOT RUN | No local checkout/runtime was available in this execution |
| Rewriter-equivalence tests | NOT RUN | Requires local test environment and exact source tree |
| Shader split/translation | NOT RUN | Requires private game data and local shader toolchain |
| Android APK build | NOT RUN | No build runner/toolchain was invoked |
| Android device validation | NOT RUN | No device session or APK was available |

## Final disposition

- Keep `main` untouched.
- Keep `experiment/peanuts-game-profiles` as an audit branch; no profile code or binary data added.
- Do not open a PR or merge.
- The next implementation cannot safely be completed from repository metadata alone. It requires local, exact-build game inputs and a runnable test/build environment. The missing inputs are not replaceable with guesses or upstream update data.
