# Peanuts Native game-profile integration audit

Date: 2026-12-26
Target repository: `mamangadipra-droid/3decker-NX`
Target branch: `experiment/peanuts-game-profiles`
Base branch: `main`
Base commit at audit: `a4e9a11dfb362fac5236cca868aad05b541b9c8b`

## Scope and safety

This is an isolated integration audit. No changes are made to `main`, upstream `3decker/3decker-NX`, or `mamangadipra-droid/peanuts-native`. No APK, ROM/NSP, game dump, extracted game data, proprietary library, or device-generated game asset is copied.

The destination repository was populated from the upstream mirror. The experiment branch was created from the destination `main` and was identical to it at the start of this audit.

## Evidence from the destination branch

### Persona 5 Strikers — `0100801011C3E000`

Files present:
- `dm/games/0100801011C3E000/game.tsv`
  - blob SHA: `4e9f2dcddb0b31574a5a8b27c1dd29feea035df9`
  - profile identifies base game 1.0.0 / v0.
  - RomFS marker: `data/motor_rsc/FieldEditor4.rdb.bin_0`.
- `dm/games/0100801011C3E000/patches.tsv`
  - blob SHA: `97c53ee4e30e728025e888c8fc3a4c9fa87b3782`
  - contains seven function fingerprint groups for the native 60 Hz timing and presentation patch.
- `dm/games/0100801011C3E000/README.md`
  - explicitly says the profile was imported but is not yet tested in 3decker-NX.

Assessment: the destination already contains a P5S 60 Hz patch profile. Do not blindly replace its profile or patch table. The previously audited Peanuts Native P5S profile snapshot had a different RomFS marker (`data/motor_rsc/system.rdb.bin`) and a distinct blob SHA (`935115945240ce9740a17caccc134da7cb4a7392`). Those markers are not interchangeable without validating the target NSP layout and matching the patch fingerprints against the exact main build. The destination profile's 60 Hz patch remains unverified on Android/3decker-NX.

### L.A. Noire — `0100830004FB6000`

Files present:
- `dm/games/0100830004FB6000/game.tsv`
  - blob SHA: `26a3163bb9d7f68d1de4c108b16bdc36a8d6d3c8`
  - identifies update 1.2 / v131072.
  - main Build ID: `40f973ce3b5ec8d79551bfd61fdd4301`.
  - RomFS marker: `final/nx/populated.bd.big.nx`.
- `dm/games/0100830004FB6000/README.md`
  - explicitly says the profile is not yet tested in 3decker-NX.
- `dm/games/0100830004FB6000/shader_map.tsv` is present.
- `dm/games/0100830004FB6000/patches.tsv` is absent.

Assessment: the previously audited Peanuts Native L.A. Noire profile snapshot was an experimental base-only v0 profile with main Build ID `ea92897a5be7ae42838b00eeb7a63415` and blob SHA `82f2e11fb208f40c4f24bcfd2d7cb7669a9b6ee2`. It is not the same build as destination update 1.2. Do not overwrite the 1.2 profile with the base-only profile or combine their shader evidence. They must remain distinct version/build profiles if both are supported.

## Integration decision

1. Keep both existing destination profiles unchanged for now.
2. Treat P5S 60 Hz support as present in profile data but **not validated in 3decker-NX Android runtime**.
3. Treat L.A. Noire update 1.2 and the Peanuts Native base-only experiment as separate build identities.
4. Do not copy shader maps, shader facts/pairs, PSO manifests, or any generated game-specific evidence until the source snapshot is available and its build identity is matched. Never copy game dumps or proprietary assets.
5. Next implementation must be a narrowly scoped, build-aware profile integration on this branch, followed by profile parser/consistency checks, Android APK build, and real-device validation.

## Access and validation limitations

The connected GitHub installation currently exposes `mamangadipra-droid/3decker-NX` as the selected repository. Attempts to fetch the Peanuts Native source files through that connection returned 404, and public raw-file retrieval was unavailable in this session. Therefore the exact current source file contents could not be re-read or safely transplanted during this audit.

No profile files were changed. No parser tests, Android build, APK test, or physical-device gameplay test were run in this audit. The upstream profile READMEs themselves mark both games as not yet tested in 3decker-NX.

## Result

The mirror and isolated branch are verified. The profile compatibility differences are documented. **Profile porting is blocked on source-file access and build-identity verification; it is not represented as completed.**
