# Persona 5 Strikers (`0100801011C3E000`)

> **3decker-NX:** PLAYABLE-TESTED on Android (user-confirmed, 60 Hz default configuration). The device result below is from the player's real-device session; compatibility is specific to the recorded device, driver, game build and tested configuration.

Base game 1.0.0 (`v0`), SDK 8.3.2. Koei Tecmo's KTGL on NVN. Modules `main`, `subsdk0` (NintendoSDK_movie) and `sdk`. The two DLC packages provide licenses for indices 1 and 2.

## Memory and rendering

- The NPDM declares no system resource. The SDK sets a 3.14 GB heap in the same 4 GiB partition used by other games without virtual address memory.
- NVN sets the upper-left window origin and near = 0 depth mode. The profile's `depth_mode zero` makes the pipeline prebuild use the same vertex entry points as the running game.
- The shader split found 23,092 unique keys: 20,241 pixel, 2,653 vertex, 196 compute and two geometry. The KTGL RDB archives supply 22,976 keys and `main` supplies 116. The existing [RDB reader](../../../peanuts-docs/reference/shaders.md#g2s-containers-in-ktgl-rdb-archives) reads the archives.

## Mac validation

On an Apple M6 with Xcode 27.2 (27B52), all 23,092 Mac shaders compiled, with no undecoded bindings or reported translation losses. The windowed run rendered the startup logos, title and menu, granted the DLC items on New Game, and reached the opening Shibuya battle. A 300-frame standing-still window in the battle measured frame time p50 33.34 ms and p95 34.81 ms, with 3.3 GB resident and 2.3 GB allocated by Metal. This diagnostic launch disabled pipeline prebuild and paused for 15.5 seconds at the battle transition while compiling 48 first-use pipelines.

## Android validation

- **PLAYABLE-TESTED (user-confirmed):** Persona 5 Strikers base v0 / 1.0.0, Build ID `c4df04f647bdc727926348bd9a9918c8`, on Adreno 829 with Turnip `v27.0.0-R4-patched`. APK was built by GitHub Actions run [51941620703](https://github.com/mamangadipra-droid/3decker-NX/actions/runs/51941620703), including `nximport` and the 24 absolute 60 Hz `cut` rows. The real-device log was `0100801011C3E000-20261226-192126.log`; the `DM_P5S_30HZ` option was off (default 60 Hz).
- Across 8,231 frames, present interval remained `1` for 100% of frames and the window frame rate was 60 fps; no interval 1 → 2 transition was observed. Gameplay measured 58.6–60.2 fps, with 1,000–1,432 draws/frame, GPU p50 9.4–12.5 ms, thermal level 3 and headroom 1.00–1.05. No crash or SIGSEGV was reported.
- This confirms the tested default 60 Hz configuration on the recorded device. It does not establish compatibility on every GPU/driver or validate the optional 30 Hz mode.

## Frame rate

- The 1.0.0 build runs at 60 fps by default. Strikers has its own integer and float update rates, a half-rate flag, and a counter step in 1/60-second units. At 30 fps the counters advance by two units on each update. Changing only the host present policy or the KTGL interval left the update task at 30 Hz. Raising the task rate and halving its time step still doubled gameplay speed because the game counters kept advancing two units per update.
- The timing patch selects the game's 60 Hz settings at startup and scene resets, including a one-unit counter step and a one-vsync KTGL interval. The native KIDS task then schedules 60 updates per second with a 1/60-second step. The rewriter checks all seven function fingerprints and applies the changes together. Builds that fail the match keep their original timing. The corresponding functions in Hyrule Warriors: Age of Calamity 1.4.1 and Fire Emblem Warriors: Three Hopes 1.0.2 did not match. Two Switch patches helped identify the timing globals and their writers. [Local patch](patches.tsv) · [Masagrator's timing globals](https://gbatemp.net/threads/persona-5-scramble-strikers-60-fps-hack.560111/) · [theboy181's writer sites](https://github.com/theboy181/switch-ptchtxt-mods/tree/main/Persona%205%20Strikers/%5B0100801011C3E000%5D/1.0.0)
- In the opening Shibuya battle on the same Apple M6, a 300-frame window at 60 fps measured p50 16.66 ms and p95 17.12 ms. The KIDS clock advanced 10.00 game seconds in 10.02 wall seconds. The player confirmed normal speed during the 60 fps Mac test.

## Running

Point [`scripts/build_ipa_from_nsp.py`](../../../scripts/build_ipa_from_nsp.py) at the NSP folder with the local keys file and `--title-id 0100801011C3E000` if it holds more than one title. The default output is `Persona5Strikers.ipa`. Use `--platform mac` for the Mac host and its run command. Add `DM_METAL_HUD=1` to that command to show the performance HUD.

From the title screen, choose New Game and dismiss the DLC notices. At the opening cutscene's skip prompt, choose Yes to reach the battle. On a Mac keyboard, J confirms, WASD moves, and Shift with the arrow keys moves the camera.

## Found on this game

- **3decker-NX 1.6.0: crash at the start of `nnMain` on Android (report #189, AYN Thor, Adreno 740, Turnip T31v2), fixed in the profile, phone check open.** The log said `[mem] SetHeapSize 0xc9400000 + modules 0x4200000 > app pool 0xcd500000 (used memory reported 0x4000000 + bss 0)`, then `SIGSEGV pc=main+0x4c3d40 lr=main+0x4c7650 addr=0x9fff30` (a write, nothing mapped, `x0=0`) on the main thread. Android's rewritten modules take 65.6 MB, over the default 64 MB of used memory; the game asks for pool − used memory, so the host refused the heap (ResultLimitReached) and the game went on with a null heap, writing near the top of a 10 MB block at base 0. The [heap-sized-from-used-memory case](../../../peanuts-docs/reference/memory.md#heap-sized-from-the-application-pool-less-used-memory), as in Age of Calamity: the profile now reports `mem_used 0x4600000` (`profile_guess.py`'s value for this log; `dm/tools/tests/test_p5s_heap.py`). The Mac runs above did not meet it (their rewritten modules differ).
- [Play statistics without a user ID](https://github.com/seedds/nxnative/blob/main/docs/reference/services.md#play-statistics-without-a-user-id): startup dereferenced a null applet proxy. The host now returns zero play records from the SDK overload the game calls.

## Open

- Verify combat beyond the opening battle's standing-still check, later areas and save/load on the Mac.
- Optional 120 fps needs separate timing corrections. A diagnostic run on the Apple M6 reached a median frame time of 8.34 ms and advanced the KIDS clock 10.00 game seconds in 5.02 wall seconds. A second run with a 1/120-second KIDS step advanced that clock 5.00 game seconds in 5.02 wall seconds, while the separate startup counter at `main+0x504008` still added 120 ticks per second. Its 60 fps baseline added 120 ticks in 2.15 seconds. Other readers use the same whole-tick step as a divisor, for example `main+0x1fb560`. A 120 fps mode needs an audit of the readers before they can receive fractional steps or alternate between zero and one tick.
- The iOS build and device validation remain open.
