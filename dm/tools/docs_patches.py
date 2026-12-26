#!/usr/bin/env python3
# Writes peanuts-docs/agents/game-patches.md, the index of game-specific code: per game, the rewriter's patches of its builds (CUTS, OBS, FRAME_STEP sites, MATCH_CUTS and CAPABILITIES of its
# dm/games/<id>/patches.tsv and patches.py, with each patch's reason), the host's rows keyed by its build IDs (32-hex string literals in dm/host, dm/gfx and the mod libraries' dm/mods), and each patch's binding (below); then the SDK
# cuts of dm/tools/sdk_patches.py by sdk build and the games that ship it, the SDK-wide function-matched rules, translator rules keyed by a shader's code hash, and the profile keys that switch
# host behaviour away from their default, with the games that set them. The gaps (patches bound tighter than they could be) are listed first: the work list. Frame-step sites are found by running each
# FRAME_STEP function against a recording context (no game files). Run it after changing a patch file, a build-keyed host table or a profile key; --check only reports whether the page is
# current (dm/tools/tests/test_docs.py runs it).
# Usage: docs_patches.py [--check]
import importlib.util, re, subprocess, sys, pathlib, types

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'dm/tools')); sys.path.insert(0, str(REPO / 'dm/games'))
import game   # noqa: E402

OUT = REPO / 'peanuts-docs' / 'agents' / 'game-patches.md'
SDK = REPO / 'dm/tools/sdk_patches.py'
SDK_DATA = REPO / 'dm/tools/sdk_patches.tsv'   # its rows (CUTS, BINDING), which it reads
HOST = ['dm/host', 'dm/gfx', 'dm/mods']   # tracked files only (a mod library's code is a game's too): dm/host/gen and other build output are git-ignored
HOST_EXT = ('.c', '.m', '.mm', '.h', '.swift')
# What a build-keyed host table does (the table's name in the source; a row of another table is listed under its own name)
TABLES = {'fps_lock': 'engine frame limit set to fps_target (profile fps_lock row)', 'drs_floor': 'dynamic-resolution floor kept by the host (profile drs_floor row)'}
# Profile keys that are not behaviour switches: per-game data or controls, not something the host does differently
NOT_SWITCHES = {'pad_layout', 'depth_mode', 'mem_used', 'sys_resource', 'address_space', 'fastboot_env', 'devtools', 'romfs_substitute', 'screen_mode_note'}   # fastboot_env: a test-run preset (DM_FASTBOOT), not a change to how the game runs

# ---- Binding: what a patch's correctness is anchored to, from the loosest (GitHub issue #635). A patch is at its goal when its binding is the loosest it could have; the gap between the two
# is the work list. A patch file's BINDING is a list of {'what', 'now', 'goal', 'purpose', 'why'} with an optional 'blocked' (why the gap cannot close yet) or 'kept' (why it stays
# open on purpose: a decision, not an oversight), and an optional 'checked' (what was checked on game files, and when; without it the goal is a judgement); the host's build-keyed rows,
# translator rules and profile switches have their entries below, since they have no patch file. Every one must be classified: the page is not written otherwise. A bring-up need not guess
# the goal: a game's own build-bound patch may say goal 'unreviewed' (listed under Gaps, after the reviewed ones); nothing shared (sdk_patches.py, host rows, translator rules, switches) may
BINDINGS = {   # binding: (anchored to, found by, survives)
    'host': ('Horizon / NVN / Vulkan semantics', 'nothing in the binary', 'every game and update'),
    'sdk': ('Nintendo SDK code (the `sdk` module)', 'a symbol, or a fingerprint of a reviewed SDK implementation', 'any game shipping that implementation'),
    'engine': ('middleware code: Unreal, Unity, Snowdrop, KTGL, sead, PhysX', 'a registered name, a string, or a fingerprint per engine version', 'any game on that engine version'),
    'game': ("the game's own code, or its profile's data", 'a function fingerprint (`MATCH_CUTS`), or a profile key', "the game's updates that keep the function"),
    'build': ('fixed offsets', 'the NSO build ID', 'nothing: redone for every update'),
}
RANK = {b: i for i, b in enumerate(BINDINGS)}
PURPOSES = ('address space', 'memory', 'race', 'frame rate', 'power', 'rendering', 'shaders', 'runtime')
UNREVIEWED = 'unreviewed'   # a goal nobody has judged yet


def binding_error(e, own=False):   # what is wrong with a BINDING entry (own: in a game's own patches.tsv or patches.py), or None
    if not isinstance(e, dict) or set(e) - {'what', 'now', 'goal', 'purpose', 'why', 'blocked', 'kept', 'checked'} or \
            not all(isinstance(e.get(k), str) and e[k] for k in ('what', 'now', 'goal', 'purpose', 'why')) or not all(isinstance(e[k], str) and e[k] for k in ('blocked', 'kept', 'checked') if k in e):
        return f'not {{what, now, goal, purpose, why[, blocked or kept][, checked]}} strings: {e!r}'
    if e['goal'] == UNREVIEWED:
        if not own or e['now'] != 'build': return f'{e["what"]}: only a game\'s own build-bound patch may leave its goal unreviewed'
        if 'blocked' in e or 'kept' in e: return f'{e["what"]}: an unreviewed goal has no gap to block or keep'
    elif e['now'] not in RANK or e['goal'] not in RANK: return f'{e["what"]}: bindings are {", ".join(BINDINGS)}'
    elif RANK[e['goal']] > RANK[e['now']]: return f'{e["what"]}: the goal {e["goal"]} is tighter than the binding now, {e["now"]}'
    if e['purpose'] not in PURPOSES: return f'{e["what"]}: purposes are {", ".join(PURPOSES)}'
    if ('blocked' in e or 'kept' in e) and e['now'] == e['goal']: return f'{e["what"]}: blocked and kept are reasons a gap stays open; this patch is at its goal'
    if 'blocked' in e and 'kept' in e: return f'{e["what"]}: a gap is blocked or kept, not both'
    return None


def same(e): return (e['what'], e['now'], e['goal'], e['purpose'])   # one patch, wherever it is listed (several games, or a cut and its host row)
def status(e):
    if e['goal'] == UNREVIEWED: return UNREVIEWED
    return 'at goal' if e['now'] == e['goal'] else f'blocked: {e["blocked"]}' if 'blocked' in e else f'kept: {e["kept"]}' if 'kept' in e else 'gap'
def checked(e): return f'checked: {e["checked"]}' if 'checked' in e else 'judgement'
def reason(e): return e["why"][:1].upper() + e["why"][1:]
def arrow(e): return f'`{e["now"]}`' if e['now'] == e['goal'] else f'`{e["now"]}` → {UNREVIEWED}' if e['goal'] == UNREVIEWED else f'`{e["now"]}` → `{e["goal"]}`'
def payoff(gap):   # the Gaps order: open gaps, then blocked, kept and unreviewed ones; in each, the most games reached first, then the farthest from the goal
    e, _, ids = gap
    group = 3 if e['goal'] == UNREVIEWED else 1 if 'blocked' in e else 2 if 'kept' in e else 0
    return group, -max(1, len(ids)), RANK.get(e['goal'], 0) - RANK[e['now']], e['what'].casefold()


# The host's build-keyed rows: (table, the start of the row's label ('' = any), main build ('' = any), entry); the first that fits classifies a row
HOST_BINDING = [
    ('k_heap_create', '', 'aee6dccc06d9c05b42061e2019123a61', {'what': 'New Super Mario Bros. U Deluxe heap sizes for 32-bit memory in main 1.0.2 (DM_A32_HEAP_FIT)', 'now': 'build', 'goal': 'engine', 'purpose': 'memory',
     'why': "sead::ExpHeap::create (main+0x8f5d68), its forwarder and the vtable slot are this build's addresses; the two heaps are named in the game's own words (SoundHeap, CourseCacheMgr)",
     'blocked': 'one build on hand; ExpHeap::create could be found by function fingerprint in every sead game'}),
    ('', '', 'a71ec0b9ff4f54cb41a5de4cf7472d89', {'what': "Luigi's Mansion 2 HD GPU memory pools' and clip player's sizes in main 1.0.0 (DM_A32_HEAP_FIT, DM_A32_POOL_CAP, DM_A32_HEAP_LOG)", 'now': 'build', 'goal': 'engine', 'purpose': 'memory',
     'why': "the hooked functions, their first words and the callers' return addresses are this build's (a32_host_app.c fixed_pools_install)",
     'blocked': 'one build on hand; the functions could be found by function fingerprint'}),
    ('', '', 'd467f5ad367bbee88c51f8c468143cf2', {'what': "Pikmin 3 Deluxe root heap size in main 1.2.0 (DM_A32_HEAP_FIT)", 'now': 'build', 'goal': 'engine', 'purpose': 'memory',
     'why': "the hooked functions, their first words and the callers' return addresses are this build's (a32_host_app.c fixed_pools_install)",
     'blocked': 'one build on hand; the functions could be found by function fingerprint'}),
    # 3DECKER-NX: the widescreen callbacks ported from Polar (dm/host/android/unravel_wide.c, ysx_wide.c, ol2_wide.c), its entries
    ('', '', 'f04d4fe8bf580369c4a44a810645ece7', {'what': 'Unravel Two camera aspect callback in main 1.0.1', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "PhyreEngine's projection builder (main+0x2ac2c0, aspect in s0) and the camera aspect stores (the persistent camera apply at main+0x2abe9c, m_aspect at +0x130; three stack cameras storing s8 to struct+0x130 at main+0x2ad168/+0x2e19d8/+0x2d9a74) are this build's addresses; the aspect getter (main+0x209c40) and the screen-size fitter on it (main+0x391cd0) stay ungated, so only the projections widen (Hor+)",
     'blocked': 'one build on hand; the builder entry and the aspect stores could be found by function fingerprint (the getter call feeding the store/builder)'}),
    ('', '', 'c55f6b8aefa54324c8e3debe0912c57c', {'what': 'Ys X: Nordics perspective camera aspect callback in main 1.0.3', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "Falcom's camera update (main+0x8ff49c) perspective arm computes aspect = (float)width/height (fields +0xa8/+0xac, fdiv at main+0x8ff698) and stores it to the stack parameter block at main+0x8ff6bc; the orthographic and child-copy arms and the presenter's window/crop fitting stay ungated, so only the perspective projections widen (Hor+)",
     'blocked': 'one build on hand; the aspect store could be found by function fingerprint (the width/height fdiv feeding the parameter block)'}),
    ('', '', 'f18acda7a11cb2875beda73d69d915a1', {'what': 'Outlast 2 view aspect callback in main 1.0.0', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "ULocalPlayer::CalcSceneView (main+0x760b1c) builds the projection matrix each frame: the default arm divides the view rect width/height at main+0x761100 (sx = (1.6/aspect)/tan, sy = 1.6/tan), the constrained arm (PlayerCamera flag at camera+0x26c bit 1) scales x by 1.0/tan at main+0x7611b4 and y by the custom aspect at camera+0x274; the gates adjust only the aspect divisor and the sx dividend on a frame ratio, so fov and the clip planes keep their shipped form (Hor+)",
     'blocked': 'one build on hand; the divisions could be found by function fingerprint (CalcSceneView\'s rect aspect fdiv feeding the two tanf projection arms)'}),
    ('', '', '39adb54619956c8e93d3a37777f32ece', {'what': 'DRAGON BALL FighterZ window, camera and UI picture-shape callback in main 1.33', 'now': 'build', 'goal': 'engine', 'purpose': 'rendering',
     'why': "the callback writes the width r.SetRes's sink just parsed and the view info's aspect fields at fixed offsets, and its two gates sit at fixed addresses of this build; the UI part keys on Slate's vertex shaders, not on the build",
     'blocked': "one build on hand; the sink and CalculateProjectionMatrixGivenView are plain Unreal Engine 4 code a function fingerprint could find in other Unreal Engine 4 games"}),
    # PEANUTS: Document the two exact builds with reviewed clock hooks.
    ('', '', '4b159f0f7a360669738390ee8657b4f0', {'what': 'ASTRAL CHAIN elapsed-time step on Android', 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
     'why': 'the elapsed-time hook and its cinematic flag are verified for this build', 'blocked': 'a new build needs its clock and timer hooks checked'}),
    ('', '', '277178b7dba1b6d4949a84778d4abc58', {'what': 'Tears of the Kingdom elapsed-time step on Android', 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
     'why': 'the FPSLocker frame-step sites and the elapsed tick field are specific to this build', 'blocked': 'a new build needs its timing hooks checked',
     'checked': 'Thor cave tests at the 20, 30, 60 and 120 FPS caps, 2026-11-18'}),
    ('', '', 'e0f3ccfaf50065ae4ea01eb5aeb13b1a', {'what': 'Ocarina of Time camera and 2D layer aspect callback in main v131072', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "the callback reads sead's PerspectiveProjection fields, the same in every title of this engine, but its eight gates (five cameras, the HUD canvas, the movie viewport and the save picture) are fixed addresses of this build",
     'blocked': 'one build on hand; the projection reads are plain sead code a function fingerprint could find'}),
    ('', '', 'e25c90c1c136638885659fd55bf8a03b', {'what': 'Donkey Kong Bananza camera and layout aspect callback in main v458752', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "the callback reads the scene camera updater's aspect and fovy and the layout draw info's projection at fixed offsets, and the gates sit at fixed addresses of this build; the projection update and the layout setup are plain code a function fingerprint could find",
     'blocked': 'one build on hand'}),
    ('', '', '250a510a934129cb38e930c9a29082b6', {'what': 'Mario Tennis Fever scene size callback in nro0 1.1.1 (Phone 540p)', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "the callback writes the scene's size record the game's own size function fills, a layout of this build at a fixed gate address",
     'blocked': 'one build on hand; the join of the size function could be found by function fingerprint (the 4/5 and 2/3 multiplies after GetCurrentGraphicsScale)'}),
    ('', '', 'd00e4f399e411d0613aa8d26b1c02fef', {'what': 'Mario Kart World camera and 2D layer aspect callback in main 1.8.0', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "the callback reads sead's PerspectiveProjection fields and nn::ui2d's DrawInfo matrix, the same in every title of this engine, but its five gates (two camera aspect stores, two projection getter calls and one rows read) are fixed addresses of this build",
     'blocked': 'one build on hand; the aspect stores and the getter calls could be found by function fingerprint'}),
    ('', '', '76a489f3bd3642fa5e18bd83d32c98ba', {'what': 'Pokopia camera aspect hooks in main v2.0.1', 'now': 'build',
     'goal': 'game', 'purpose': 'rendering',
     'checked': 'main 76a489f3bd3642fa5e18bd83d32c98ba (Fold 7 observation, 2026-11-11)',
     'why': 'camera layout/offsets are specific to this exact game build',
     'blocked': 'future game builds require exact offset and original-word validation'}),
    ('fps_lock', 'Unity', '', {'what': "Unity's Application.targetFrameRate at a fixed address", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'why': 'an IL2CPP player registers the setter by its icall name, so the field can be found in any Unity game; whether to raise it stays the profile\'s'}),
    ('fps_lock', 'RE Engine', '', {'what': "RE Engine's frame limit at a fixed pointer", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'why': 'engine code other RE Engine games ship', 'blocked': 'one RE Engine game here'}),
    ('fps_lock', 'NLG', '', {'what': "Next Level Games' frame limiter target at a fixed address", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'why': "the studio's engine, which its other games ship", 'blocked': 'one game on that engine here'}),
    ('fps_lock', 'MT Framework target frame rate', '', {'what': "MT Framework's target frame rate float behind a fixed global (Dragon's Dogma: Dark Arisen)", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'checked': "main 2cdb9b9d70010e88 (1.0.1), where the row was written, from a community cheat for that build (1.0.0's main differs and has no row)",
     'why': "Capcom's engine code that other MT Framework games ship: the frame limiter reads the float, and a function fingerprint of it could find the global in another build",
     'blocked': 'one build on hand'}),   # 3DECKER-NX: from peanuts-native #1235 (stiben7)
    ('fps_lock', 'Criterion', '', {'what': "Criterion's 60 fps mode, frame ticks and game step at fixed addresses", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'why': "the studio's engine, which its other games ship", 'blocked': 'one game on that engine here'}),
    ('fps_lock', 'FIFA', '', {'what': "Frostbite's frame regulator at a fixed pointer", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'why': "engine code other Frostbite games ship (the simulation's own rate is already set by name)", 'blocked': 'one Frostbite game here'}),
    # PEANUTS begin: the fork's fps_lock rows (formerly hle_fpslock.c k_locks)
    ('fps_lock', 'Grezzo frame controller', '', {'what': "Grezzo's frame controller least and most extra vsyncs behind a fixed global (Link's Awakening)", 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
     'checked': "main 909e904af78ac1b8 (1.1.0), where the row was found; another project describes the same bytes for 1.0.1",
     'why': "the game's own frame controller: its clamp to the two bytes and the game manager's pointer are plain code a function fingerprint could find",
     'blocked': 'one build on hand'}),
    ('fps_lock', 'Grezzo frame governor', '', {'what': "Grezzo's frame governor enable and last-frame-slow bytes at a fixed address (Echoes of Wisdom)", 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
     'checked': 'main 9f221e1afa65ba54 (1.1.0), where the row was found',
     'why': "the game's own frame governor, rewritten since Link's Awakening (no least and most bytes): the game manager is a static object the frame task's code names, which a function fingerprint could find",
     'blocked': 'one build on hand'}),
    ('fps_lock', 'Persona 5 Royal', '', {'what': "Persona 5 Royal's present interval at the end of a fixed pointer chain", 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
     'checked': 'main d4b150b29a931cd3 (1.0.2): the chain is that of a community cheat for this build, its first pointer lies in bss; the code that makes the chain was not found',
     'why': "the game's own display object behind a global of main, at offsets of this build",
     'blocked': 'one build on hand, and the function that builds the chain is not located yet'}),
    ('fps_lock', 'Game Freak', '', {'what': "Game Freak's frame time of present interval 2 at a fixed address (Pokémon Sword and Shield)", 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
     'checked': 'Sword main a3b75bcd3311385a and Shield main a16802625e7826bf (1.3.2): the same offset in both',
     'why': "the game's own table of frame times by present interval (16666667, 33333334, 50000000 ... ns as 64-bit words), which a search for those values could find in any build",
     'blocked': 'one version of each game on hand'}),
    ('fps_lock', 'VC FrameLock', '', {'what': "Visual Concepts' g_FrameLockStruct channels and resolved frame lock at fixed addresses (NBA 2K26)", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'checked': 'main e7d2cd194bd65809 (1.03), where the rows were found by disassembly of VCScreen_SetFrameLock',
     'why': "Visual Concepts engine frame-lock globals shared across 2K titles, referenced from VCScreen_SetFrameLock and findable by function fingerprint",
     'blocked': 'one Visual Concepts title and build on hand'}),
    ('fps_lock', 'VCScreen', '', {'what': "Visual Concepts' VCScreen present interval behind a fixed global pointer chain (NBA 2K26)", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'checked': 'main e7d2cd194bd65809 (1.03), verified at 30 fps and 60 fps on AYN Odin 2',
     'why': "Visual Concepts engine display object present-interval field set by VCScreen_SetFrameLock",
     'blocked': 'one Visual Concepts title and build on hand'}),
    # PEANUTS end
]
# NieR:Automata 1.0.3's frame interval (fps_lock interval rows) and dynamic-resolution floor (drs_floor rows), formerly hle_fpslock.c k_nier_dr: one entry, as before
NIER = {'what': "NieR's frame interval and dynamic-resolution floor at fixed addresses", 'now': 'build', 'goal': 'game', 'purpose': 'frame rate',
        'checked': "both releases' mains, where these rows were found",
        'why': "the game's own display object; the Asian release's function is the global one's 0x13c0 further on, so the rewriter's function match could give the host both releases' addresses"}
HOST_BINDING[0:0] = [('fps_lock', 'NieR frame', '', NIER), ('drs_floor', 'NieR dynamic resolution', '', NIER)]
# Translator rules keyed by one shader's code hash: (the start of the rule's comment, entry)
SHADER_BINDING = [
    ('Tears of the Kingdom 1.4.3 visibility counter', {'what': 'one vertex shader\'s visibility counter (VertexCounterLowering)', 'now': 'game', 'goal': 'host', 'purpose': 'shaders',
     'why': 'a general lowering of subgroup ballots in vertex shaders would cover any shader that counts that way'}),
]
# Profile switches: (key, the start of its value ('' = any), entry). A key is per-game data, so `game`; its goal is `host` where it is the semantics every game should get
DEFAULT_SOON = 'a default for every game after `regress.py check` on the games'
SWITCH_BINDING = [
    ('game_args', '-SwitchVirtualAddressSpaceSize=2048', {'what': "the game's own argument caps Unreal's address region at 2 GB", 'now': 'game', 'goal': 'host', 'purpose': 'memory',
     'why': "as the profiles from nx2android (MIT) have it; the rewriter's engine-wide gate (dm/tools/ue_region.py) made it unneeded in our other Unreal games, and the two that keep it have not been run here yet"}),
    ('option_patch', '', {'what': 'opt-in expected-byte code words', 'now': 'build', 'goal': 'build', 'purpose': 'rendering', 'why': 'literal instructions of a registered main build; an explicit restart option selects them independently of FPS'}),
    ('render_cond', 'off', {'what': 'NVN conditional rendering not evaluated: everything drawn', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',
     'why': "evaluation is the default for every game (what the GPU does; DM_RENDER_COND=0 / 1 for one run), but the replay decides a condition on the CPU at record time: a condition on report pairs no report of the submission writes read 0 / 0 and dropped Portal 2's furniture. The Vulkan replay can now leave such a condition to the GPU (DM_VK_RC_GPU=1: VK_EXT_conditional_rendering, a predicate pass at the condition's place in the queue; off by default, peanuts-docs/reference/rendering.md); the row goes once a run with it on and the row removed draws the vault's furniture, and the Metal host, which still decides at record time, either gets the same or is shown not to need it"}),
    ('gpu_timestamps', '', {'what': 'timestamp reports per segment', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',
     'why': "what hardware records, now the host's default for every game (dm/gfx/nvn/nvn_gpu_ts.h, since 0.1.11; DM_NVN_GPU_TS=submission for one run): a `segment` row repeats the default and goes once the phone A/B is done; a `submission` row still forces the old timestamps"}),
    ('android_window', '1920x1080', {'what': "the Android launcher's default Game resolution, the launcher's own default written out", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the same default as without the key (Phone 1080p), named in the profile so that one line changes the game's default output (Fire Emblem Fortune's Weave: handheld; original would give docked)"}),
    ('android_window', 'original', {'what': "the Android launcher's default Game resolution: the game's own size", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "a game with graphics_scale rows whose start is not Phone 1080p keeps that start as its default (Mario Tennis Fever: console scale 1, 2048x1152), so adding the rows changes no player's picture"}),
    ('android_window', '', {'what': "the Android launcher's default Game resolution", 'now': 'game', 'goal': 'host', 'purpose': 'frame rate',
     'why': "a workaround while the game's upscaler is too slow on Adreno with Turnip at 1080p: the faster upscaler makes it unneeded"}),
    ('core_preempt', 'lock_always', {'what': "one core's guest threads take turns for the whole session, a core's lock held in guest code and given up at SVCs (core_preempt lock_always; hle_thread.c)", 'now': 'game', 'goal': 'game', 'purpose': 'race',   # 3DECKER-NX
     'checked': "not yet: reports #24 (Adreno 830) and #35 (Adreno 650) crashed in water levels of Super Mario Galaxy 1.3.1 without it",
     'why': "the Wii game's threads, pinned by Hagi to core 0 (mask 0x1), share GX's single FIFO writer pointer (main+0x916050) as on the Wii's one CPU: two of them running at the same moment let one clear it while another built a display list (main+0x2621f0, a read at 0x10). Horizon never runs two threads of one core at once, so the lock is the console's own behaviour, not a guard. Super Mario Maker 2: its workers pinned to cores 0 to 2 hand jobs over without locks in the same way (its README.md, Threads)"}),
    ('core_preempt', 'lock', {'what': "one core's guest threads take turns, a core's lock held in guest code and given up at SVCs, for the first 20 s (DM_CORE_PREEMPT=lock; hle_thread.c)", 'now': 'game', 'goal': 'game', 'purpose': 'race',   # PEANUTS: #641
     'checked': "Xenoblade Chronicles: Definitive Edition 1.1.2 on the AYN Thor, 2026-12-08 (no lock 3 of 12 boots crashed, a lock of each core with Horizon's own scheduling points 1 of 25)",
     'why': "a timing guard against the game's own cross-core race, not a host gap: every crash, with and without a lock, is the same memset (sdk+0xc9e24, a size read from a resource block, the same wild size in different boots) on thread CPU(3), the only thread pinned to core 2 (mask 0x4), while the main thread and resource_creater are pinned to core 0 (mask 0x1) and DevFileThread to core 1 (mask 0x2). Horizon runs those cores at the same moment, so no scheduling of one core's threads can keep them apart: a lock given up only where Horizon switches threads (DM_CORE_PREEMPT=lock, held for good) still crashed 1 boot of 25. This row's lock gives core 0 up at every SVC for the first 20 s, which slows the main thread's boot enough that 0 of 60 boots crashed. The evidence is the game's own core masks, so the class is compat; the row goes when a cut of the read on core 2 (a compat patch) replaces it"}),
    ('qos_edges', '18,44', {'what': "the priority edges of the guest priority to host QoS / nice mapping (qos_map, or the DM_QOS_MAP option): Hagi's audio and DSP threads (<= 18) above main and subsdk0", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',   # 3DECKER-NX, from Polar
     'why': "Polar (hidayat077/Polar 17eb912c6, 553e04007): the Wii layer's real-time audio and DSP threads at the Switch priorities 0-17, the recompiled game at 19-44; JASDriver's 560-frame ring underran on an SD870 while every thread ran at one class. The edges are this engine's own priority layout, so they stay a game key; they only act when the mapping is on (an option here)"}),
    ('mem_fileback', '', {'what': 'shader-code pools not file-backed by default', 'now': 'game', 'goal': 'host', 'purpose': 'frame rate',
     'why': "a game that makes and finalizes shader-code pools all the time reads each back from flash at its placement (DRAGON BALL FighterZ: 10-34 ms frames); a host that kept short-lived pools anonymous by their lifetime would need no key"}),
    ('pool_giveback', '', {'what': "finalized pools given back on a worker thread", 'now': 'game', 'goal': 'host', 'purpose': 'frame rate',
     'why': "what the game's thread should not wait for (DRAGON BALL FighterZ: 8-19 ms per give-back on its render thread); off by default until more games are checked with it"}),
    ('tex_alias_formats', '', {'what': "an image each for textures of two formats over one memory", 'now': 'game', 'goal': 'host', 'purpose': 'frame rate',
     'why': "sharing one image makes every target of that format and size uncompressed on Adreno, which a game that only reuses the memory does not need (New Super Mario Bros. U Deluxe: 15.7 against 7.9 ms of GPU time a frame); a host that saw whether the second texture is read before it is written would need no key"}),
    ('mem_map_limit', '', {'what': 'MapPhysicalMemory limited to the application pool', 'now': 'game', 'goal': 'host', 'purpose': 'memory',
     'why': "Horizon's limit, on for every game, now at the larger of the profile's app_pool and the Switch's 3285 MiB (dm/host/map_limit.h, since 0.1.11; DM_MEM_MAP_LIMIT=2 turns it on over a row): the pool a profile chose for address room no longer caps the game's maps, so an `off` row goes once the phone A/B is done"}),
    ('alloc_big_align', '', {'what': "StandardAllocator blocks of 64 KB and more aligned to 64 KB", 'now': 'game', 'goal': 'host', 'purpose': 'memory',
     'why': "on for every game (host default, dm/host/sa_align.h: a memory pool's GPU address is big-page aligned on hardware and is the CPU address here, so large blocks get that alignment; DM_ALLOC_BIG_ALIGN=0 turns it off for one run) in heaps seen with 8 MB free: a row keeps it in small heaps too, where the default leaves the SDK's alignment (its padding does not fit there), for an engine that cuts ring heaps from such blocks; `off` keeps the SDK's alignment in every heap, for a game whose many blocks of a little over 64 KB the padding spreads out until a large block no longer fits (Streets of Rage 4)"}),
    ('avc_low_latency', '', {'what': 'MediaCodec low latency for H.264 movies in decode order', 'now': 'game', 'goal': 'host', 'purpose': 'runtime',   # PEANUTS
     'why': "on for every game (c2.qti.avc.decoder keeps the last pictures of such a stream until end of stream, which Donkey Kong Country Returns HD's player never sends; DM_AVC_LOW_LATENCY=0 turns it off for one run): `off` only for a game whose movies a decoder plays worse in low latency, none known"}),
    ('audio_clock', 'own', {'what': "the audio follower counts presented frames by real time, as for an elapsed-time step or an Unreal main: the sound keeps real time", 'now': 'game', 'goal': 'host', 'purpose': 'runtime',   # PEANUTS
     'why': "whether a game steps by frames or by measured time is in its code, not its frames: a host that measured the game's own clock (a timer it reads each update) could follow either kind"}),
    ('ikb_appear_delay', '', {'what': 'delay ticks between InlineKeyboard Appear and Calc text delivery (DM_SWKBD_INLINE_DELAY)', 'now': 'game', 'goal': 'host', 'purpose': 'runtime',   # PEANUTS
     'why': "a host gap, not the game's: the host asks for the text on a fixed Calc tick after Appear, while the applet on hardware answers once its own appear sequence has run, and some games (Monster Hunter Stories 2) miss the callbacks on the first tick; defaults to 0 (1 tick). The key goes once hle_swkbd.c times the text after Appear as the applet does, for every game"}),
    ('ikb_word_guard', 'on', {'what': 'InlineKeyboard UnsetUserWordInfo and empty SetUserWordInfo fire the released callback only when words were set', 'now': 'game', 'goal': 'host', 'purpose': 'runtime',   # PEANUTS
     'why': "a host gap, not the game's: the host does not follow the applet's release semantics for user words (whether UnsetUserWordInfo, or an empty SetUserWordInfo, calls the released callback when no words were registered), so off keeps the old behavior Monster Hunter Rise was checked with. The key goes once hle_swkbd.c follows the applet's release semantics for every game"}),
    ('movie_nv12_colorspace', '', {'what': 'per-game nv12-colorspace override for movie decoders (1..5)', 'now': 'game', 'goal': 'game', 'purpose': 'rendering',   # PEANUTS
     'why': "for games whose movie shader expects a fixed nv12-colorspace (e.g. 2 for Devil May Cry 3 SE) even when the H.264 stream has no VUI"}),
    ('vconv_range', '', {'what': 'CPU vertex conversion over the vertices a draw reads', 'now': 'game', 'goal': 'host', 'purpose': 'power',
     'why': "the same vertices as the whole range, for less work (DM_NVN_VCONV_CHECK checks it), now the host's default for every game (nvn_mtl.m vc_on, since 0.1.11; DM_NVN_VCONV_RANGE=0 for one run): an `on` row repeats the default; an `off` row still converts the whole range"}),
    ('tex_flush_upload', '', {'what': 'CPU-written textures uploaded after a flush', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',
     'why': 'unified memory semantics: on Android the replay now tracks GPU writes and takes these textures for every game (texture follow, DM_VK_TEX_FOLLOW, default since 0.1.11), so a row is redundant there and goes once the rule covers its game; the Metal host still reads only the key'}),
    ('tex_dirty_upload', '', {'what': 'CPU-written textures uploaded without a flush', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',
     'why': 'as tex_flush_upload, for pools the CPU writes without a flush (texture follow takes these at their first use for every game on Android)'}),
    ('push_desc_qcom_old', 'off', {'what': "draw and compute layouts without push descriptors on Qualcomm's driver before 512.800", 'now': 'game', 'goal': 'host', 'purpose': 'rendering',   # PEANUTS: #888, #907
     'why': "a rule of the driver now serves every game on those drivers: descriptor writes one thread at a time (DM_VK_DESC_LOCK), push descriptors kept; the key still forces descriptor sets there (about 45 % more replay CPU in Breath of the Wild on 512.676), so the profiles that set it drop it"}),
    ('sb_gw', 'on', {'what': "a sized storage buffer's stores counted as pending writes for buffer textures", 'now': 'game', 'goal': 'host', 'purpose': 'rendering',   # PEANUTS: #936
     'why': "the replay's default for every game (DM_VK_SB_GW, default 1), so the key changes nothing and the profiles that set it drop it"}),
    ('tbuf_copy', 'off', {'what': 'aligned read-only texel buffers viewed in place instead of copied per submission', 'now': 'game', 'goal': 'host', 'purpose': 'frame rate',   # PEANUTS
     'why': "Hogwarts Legacy binds over 1,600 static UE4 skinning texel buffers a frame; copying them every submission burns 4-5 ms of replay CPU and bloats scratch memory, while other titles still need per-submission copies for CPU-refilled particle buffers. The replay now tells them apart for every game (DM_VK_TBUF_STATIC, a buffer left alone for 8 submissions viewed in place, default 1 since 0.1.11): an `off` row is no longer needed for static buffers and still views every aligned buffer in place"}),
    ('tex_soft', '', {'what': 'large block-compressed textures kept without their finest level', 'now': 'game', 'goal': 'game', 'purpose': 'memory',
     'why': 'a loss of detail chosen for a game that does not fit a device otherwise'}),
    ('image_raw32', '', {'what': 'integer-class shader images over 4-byte textures viewed as raw R32', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',   # PEANUTS
     'why': f'what the translator declares for raw surface loads and what the Switch gives the shader; per game only until more games have run with it: {DEFAULT_SOON}'}),
    ('sparse_plain_all', '', {'what': 'uncompressed SPARSE textures in CPU-accessible plain pools tracked and 2D_ARRAY / SPARSE plain mip copies mirrored', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',   # PEANUTS
     'why': "UE4 RHIAsyncReallocateTexture2D streams BGRA8 heightmaps and 2D_ARRAY materials into SPARSE plain-pool textures; the replay's default for every game since 0.1.11 (a profile without the key, DM_VK_SPARSE_PLAIN_ALL default on), so `on` changes nothing and the profile that set it drops it; `off` keeps a game on block-compressed tracking and 2D-only mirroring"}),
    ('feedback_snap', '', {'what': 'draws that sample their own colour attachment read a snapshot', 'now': 'game', 'goal': 'host', 'purpose': 'rendering',
     'why': 'the replay could find such draws itself, at the cost of a pass split each'}),
    ('enc_thread', '', {'what': 'Metal encoding on its own thread on the Mac', 'now': 'game', 'goal': 'host', 'purpose': 'frame rate',
     'why': "what iOS does for every game, now the Mac's default too (nvn_rec.h rec_on, since 0.1.11; DM_NVN_ENC_THREAD=0 for one run): an `on` row repeats the default; an `off` row still encodes on the submit thread"}),
    ('present_snap', '', {'what': "present snapshots by default (the Apple launchers' Frame buffering)", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
     'why': "the default of a player setting (the Apple launcher's DM_PRESENT_SNAP, Frame buffering: up to one frame more display latency for a game that may run a frame ahead): a trade-off, not a fault of the host, so no default serves every game; the Metal hosts only (nvn_mtl.m mtl_snap_on), the Vulkan replay does not read it"}),
    ('pso_mtl4', '', {'what': "MTL4Compiler pipelines on iOS by default, and the offline pipeline archive and pulling libraries in the game's IPA", 'now': 'game', 'goal': 'game', 'purpose': 'shaders',
     'why': "the default of a player setting (the Apple launcher's DM_PSO_MTL4, Metal 4 pipelines: a pipeline archive kept, more memory; about 850 MB more for Breath of the Wild with the prebuild) and what build_ipa.sh packs into that game's app: a per-game memory and app-size choice on an iPhone, already the default on the Mac; the Vulkan replay does not read it"}),
    ('game_env', 'DOTNET_GCRegionRange=', {'what': ".NET's garbage-collector region range", 'now': 'game', 'goal': 'game', 'purpose': 'address space', 'why': "measured for the game's regions"}),
    ('stdalloc_cap', '', {'what': "StandardAllocator's address space", 'now': 'game', 'goal': 'game', 'purpose': 'address space',
     'why': "what the regions after it need, measured by the NSP script's region check; the host's cap is the default"}),
    ('shader_key_skip', '', {'what': 'control-section bytes left out of shader keys', 'now': 'game', 'goal': 'game', 'purpose': 'shaders',
     'why': "the engine shares one control section among shaders; leaving GLSLC's compile information out of every game's keys would change every shader key", 'checked': 'key test 2026-12-05, FC 27 on an AYN Thor (Turnip): without the row 32 or more first-menu shaders were not in the shader library, with it none'}),
    ('shader_seadprim', '', {'what': "sead's primitive drawer shaders (/SystemData/primitive_drawer_nvn_shader.bin) read into the shader table", 'now': 'game', 'goal': 'game', 'purpose': 'shaders',
     'why': "only the games that draw with them need them; read for every game, Super Mario Odyssey's table gained two shaders and its Prepare was refused", 'checked': 'PC split 2026-12-19: Odyssey 27984 shaders, its table exactly; New Super Mario Bros. U Deluxe 4799, its table exactly'}),
    ('shader_nested_zstd', '', {'what': 'zstd members inside SARC archives (a pack of .zs files) read into the shader table', 'now': 'game', 'goal': 'game', 'purpose': 'shaders',   # 3DECKER-NX
     'why': "only a game with packs of zstd files needs them; read for every game they could add shaders its table does not have, and its Prepare would be refused", 'checked': 'not yet on a dump: 3,920 of the 10,561 keys of Super Mario Maker 2 are only in such members by the source tables; made-up archives in test_split_nesting'}),
    ('cmd_reclaim', '', {'what': 'when a command memory segment the host lent goes back: at a write over its list (write), not at the grant (nvn_hostseg.h)', 'now': 'game', 'goal': 'host', 'purpose': 'race',   # 3DECKER-NX
     'why': "Super Mario Maker 2 grants 512 bytes for lists packed closer than that, over neighbours it still calls; the write rule is the exact one and could be every game's once a phone run has shown it", 'checked': 'not yet on a phone; t_nvn_hostseg'}),
    ('ue_texture_pool', '', {'what': "Unreal's texture streaming pool", 'now': 'game', 'goal': 'game', 'purpose': 'memory', 'why': "the game's own budget, raised to its Windows value"}),
    ('present_interval', '', {'what': 'one frame per display tick', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': 'right only for games whose logic does not count frames'}),
    ('fps_hold', '', {'what': 'no frame held past the cap', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': "the game's pacing", 'checked': 'key test 2026-12-06, Hyrule Warriors: Age of Calamity on an AYN Thor (Turnip), the same battle for 3 minutes: with the key 0 of 34 frame groups at 30 fps, without it 14 of 27'}),
    ('fps_target', '', {'what': 'frame rate target', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': 'a choice per game'}),
    ('fps_modes', '', {'what': 'reviewed supported frame rates', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': 'restrict the launcher to rates reviewed for this game'}),
    # PEANUTS: Document the opt-in profile switch for elapsed game time.
    ('fps_step_elapsed', '', {'what': 'launch with elapsed-time frame-step hooks enabled', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': 'keep the game clock active while display pacing selects the frame rate', 'checked': 'key test 2026-12-05, Tears of the Kingdom on an AYN Thor (Turnip), two runs: without the key the game clock ran 1.90 to 1.94 times real time'}),
    # PEANUTS: Document the Game owned default for a game whose elapsed-time plan is opt-in.
    ('fps_owned_default', '', {'what': 'the frame limit list covers the game and its Default row names 60 fps (30 without 60) where Game owned used to start it (Android, Game owned a choice)', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': "the game's own pacing where its elapsed-time plan collapses on slower phones"}),
    # PEANUTS: Document the opt-in thermal cap (Hogwarts Legacy).
    ('thermal_cap', '', {'what': 'hold 30 fps while the phone is hot (Android)', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': "a choice per game: one whose frame limits heat a phone into its GPU throttle"}),
    ('fps_limit', '', {'what': "the host's frame limit by default (Android)", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': 'a choice per game: steady frames and less heat where its own rate wanders below 60'}),
    ('ue_fps_cvar', '', {'what': "the game's own Unreal frame-limit variable", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate', 'why': "the game's own variable, which its settings apply to t.MaxFPS; the rewriter finds it by name (ue_cvar.py)", 'checked': 'key test 2026-12-06, SHIN MEGAMI TENSEI V: Vengeance on an AYN Thor (Turnip): without the row the host lifts t.MaxFPS and the game stayed at 60 fps, also after an Options change applied from the title screen; an Options change during play is not checked yet'}),
    ('perf_mode', '', {'what': 'Boost whatever the operation mode', 'now': 'game', 'goal': 'game', 'purpose': 'runtime', 'why': 'a combination a Switch 1 never reports: a choice per game'}),
    ('window_fn', '', {'what': "the window size's two getter functions, set at load (DM_WINDOW_SIZE, the Android launcher's Game resolution)", 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "the game's own constant window size, at fixed offsets per main build; a function fingerprint (two leaf functions returning the size, found from their callers) could carry it over the game's updates"}),
    ('fps_decouple', '', {'what': "sead's frame-rate controller at the measured rate, and a frame limit with presentation on the host's tick (the Android launcher), for a game whose speed follows that rate", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
     'why': "whether the game steps its world by the rate sead's controller hands it is the game's own (Ocarina of Time's framework turns it back into a present interval): the rewriter finds the controller in any main (nso_code.py sead_find) but gates it only for a profile with this key"}),
    ('fps_steps', '', {'what': "the framework's fixed steps per frame (its mode and step count), written for the frame rate cap: 30 and 20 fps at full game speed", 'now': 'build', 'goal': 'engine', 'purpose': 'frame rate',
     'why': "the framework at a fixed global per main build; a fingerprint of its frame function (the step pick from the mode, then the update loop over the count and the present interval set to it) could find it in the game's updates"}),
    ('drs_ctl', '', {'what': "the dynamic resolution's range steered while the game runs (DM_DRS, the Android launcher's Dynamic resolution)", 'now': 'build', 'goal': 'engine', 'purpose': 'rendering',
     'why': "four places in sead / agl's MaintainGpuPercentage controller, at fixed offsets per main build (each checked for its instruction); a fingerprint of the controller could find them in other games on that engine"}),
    ('graphics_scale', '', {'what': "the Switch 2 graphics scale and operation mode for each Game resolution choice (DM_GRAPHICS_SCALE, DM_OPMODE; the Android launcher)", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the game sizes its 3D scenes by the graphics scale, not by its window; which crop each scale gives was measured on the game"}),
    ('screen_mode', 'free', {'what': "the Android launcher's Console mode row stays a choice for a game whose op_mode is handheld", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
     'why': "handheld for speed, not for the game's controls: a measured choice per game"}),
    ('screen_mode', 'always', {'what': "the Android launcher's Console mode is handheld by default (always, or on a phone of 12 GB or less without a built-in gamepad)", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
     'why': "the docked frame was measured too slow, or too big for the phone's memory, in this game"}),
    ('screen_mode', 'low_ram', {'what': "the Android launcher's Console mode is handheld by default (always, or on a phone of 12 GB or less without a built-in gamepad)", 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
     'why': "the docked frame was measured too slow, or too big for the phone's memory, in this game"}),
    ('needs_firmware_fonts', '', {'what': "the Android launcher asks for the firmware's fonts before Play", 'now': 'game', 'goal': 'game', 'purpose': 'runtime',
     'why': "a warning before the start, not what makes the game run: the game is known to stop at boot with Android's fallback font"}),
    ('op_mode', '', {'what': 'the operation mode at start', 'now': 'game', 'goal': 'game', 'purpose': 'runtime', 'why': "the game's controls (handheld: the touch screen instead of a gyro pointer)"}),
]


# ---- P2 ledgers (peanuts-docs/project/ARCHITECTURE.md, "P2 A profile describes or improves"). Every profile row that sets a DM_ switch for its game (OPTION_LEDGER) and every entry of a profile code's
# BINDING (PATCH_LEDGER) is either the player's own choice or an enhancement, or a repair: it works around a problem of the host, the graphics replay, the translator or the rewriter, and
# 'retire' names the core work that makes it unneeded. Repairs are debt (P3): the count is to reach 0. A patch may also be compat: it works around the game's own defect, which no host work
# retires (evidence that does not depend on the host: an instruction replay, an unlocked write in the game's code, the game's own core masks); its 'why' gives that evidence, and it has no 'retire'. Kept here, not in the rows: patches.py and patches.tsv are part of a pack's rewrite key
# (scripts/pack_android.py rewrite_keys), so a note there would rewrite that game's packs. ledger_errors() fails on a row without an entry and on an entry without its row; game_levels.py
# prints the counts and peanuts/tests/test_game_ids.py fails on either.
OPTION_SETTINGS = {'pso_async': 'DM_VK_PSO_ASYNC'}   # `recommend` settings that are one DM_ switch of the host: their recommend rows are ledgered as option rows
OPTION_CLASSES, PATCH_CLASSES = ('choice', 'repair'), ('enhance', 'compat', 'repair')
_PSO_ASYNC = "Background pipelines trade first-run stalls for draws skipped while their pipelines are made (vka_draw.c g_skip_warm); this game keeps what such draws would have made, so with them on its first run draws wrong until the pipeline cache is warm"
OPTION_LEDGER = [   # (title ID, row, entry)
    ('0100965017338000', 'DM_PAD_TABLETOP', {'class': 'repair', 'what': "DM_PAD_TABLETOP=1 for this game (hle_hid.c connected_id): in handheld mode with a second player connected, player 1 is on No1 and the Handheld npad is empty, as in a console's tabletop mode",
     'why': "3DECKER-NX, recommend any: with two controllers in handheld mode a match never began and the game did not open the controller applet (issue 26); player 1 on Handheld, player 2 on No2 and nobody on No1 is an arrangement no console shows; not proven to be the cause, untested",
     'retire': "the tabletop arrangement is the rule for every game with two controllers in handheld mode, once phone runs show it"}),
    ('0100C2500FC20000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': "3DECKER-NX, recommend any: with background pipelines on, the profile's author saw the tutorial's lighting and ground ink missing on a cold start (peanuts-kits #100); off, a new effect may pause the first time; untested here"}),
    ('0100307018934000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': "3DECKER-NX, recommend any: with background pipelines on, the profile's author saw a puzzle's screen stay blank static on a cold cache, its draw skipped (peanuts-kits 3e1fa0f1); off, a new effect may pause the first time; untested here"}),
    ('010091B022A8A000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': "3DECKER-NX, recommend any: with background pipelines on, the profile's author saw the first canyon nearly white on an empty cache, 8,252 draws skipped (peanuts-kits d84391fe); off, a new effect may pause the first time; untested here"}),
    ('01009FB0172F4000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': "3DECKER-NX, recommend any: with background pipelines on, the profile's author saw black silhouettes on the title screen and in the movie on a cold start, 18,020 draws skipped (peanuts-kits d7ade7b5); off, a new effect may pause the first time; untested here"}),
    ('0100C2500FC20000', 'DM_VK_PSO_DRAW_ONLY', {'class': 'repair', 'what': "DM_VK_PSO_DRAW_ONLY=1 for this game (vka_pso.c prep_full): before the start only programs learned from draws are prepared, not every shader pair",
     'why': "3DECKER-NX, recommend any: with its 27,707 pairs Android killed the game for memory while it prepared them on the profile's author's 12 GB phone (peanuts-kits #100); untested here",
     'retire': "the preparing step bounds its own memory, so a list of any length can be prepared"}),
    ('01006560184E6000', 'DM_VK_PSO_DRAW_ONLY', {'class': 'repair', 'what': "DM_VK_PSO_DRAW_ONLY=1 for this game (vka_pso.c prep_full): before the start only programs learned from draws are prepared, not every shader pair",
     'why': "3DECKER-NX, recommend any: the driver keeps the parts of the whole list in memory beside the game; Peanuts Native 5b1e60bfd (pull request #2799) measured 6.55 to 4.63 GB on an AYN Thor with a list six times as long; no change under 10000 MiB of RAM; untested here",
     'retire': "the preparing step bounds its own memory, so a list of any length can be prepared"}),
    ('01006560184E6000', 'DM_VK_VIDEO_SETTLE', {'class': 'repair', 'what': "DM_VK_VIDEO_SETTLE=1 for this game (vka_vidhold.h; vka_worker.c replay_hold, vka_tex.c upload_rows_settled): near a copied video plane a submission is replayed up to 8 ms after the game made it, and a plane written while it was copied is copied again",
     'why': "3DECKER-NX, recommend any: the game shows a Bink frame before its decoder threads finish it; Peanuts Native 6880b478d (pull request #2797) counted 20-80 bad frames a minute on an AYN Thor and about 4 with the change, on version 1.29.0; untested here",
     'retire': "the replay knows when a game's decoder threads are done with a plane, instead of waiting a fixed time"}),
    ('010044700DEB0000', 'DM_VK_TBUF_ALIGN', {'class': 'repair', 'what': "DM_VK_TBUF_ALIGN=1 for this game (vka_tbuf_align.h): texel buffer views at the offsets Vulkan 1.3's own limits allow, not only multiples of 64 bytes",
     'why': "3DECKER-NX, recommend any: the profile's author ran it with peanuts-native #2062, which measured on Assassin's Creed II that the game writes its visibility flags at offsets of 16, 40 or 56 bytes; unbound, every character counts as hidden; untested here",
     'retire': "the Vulkan 1.3 limits are the rule for every game, once phone runs show the same pictures"}),
    ('010044700DEB0000', 'DM_VK_CUBE_ALIAS', {'class': 'repair', 'what': "DM_VK_CUBE_ALIAS=1 for this game (vka_tex.c same_target): a 2D array and a cube map over the same memory share one image",
     'why': "3DECKER-NX, recommend any: the profile's author ran it with that part of peanuts-native #2266; without it reflections drawn into the array are not in the cube the game samples; untested here",
     'retire': "the sharing is the rule for every game, once phone runs show the same pictures"}),
    ('010044700DEB0001', 'DM_VK_TBUF_ALIGN', {'class': 'repair', 'what': "DM_VK_TBUF_ALIGN=1 for this game (vka_tbuf_align.h): texel buffer views at the offsets Vulkan 1.3's own limits allow, not only multiples of 64 bytes",
     'why': "3DECKER-NX, recommend any: the profile's author ran it with peanuts-native #2062, which measured on Assassin's Creed II that the game writes its visibility flags at offsets of 16, 40 or 56 bytes; unbound, every character counts as hidden; untested here",
     'retire': "the Vulkan 1.3 limits are the rule for every game, once phone runs show the same pictures"}),
    ('010044700DEB0001', 'DM_VK_CUBE_ALIAS', {'class': 'repair', 'what': "DM_VK_CUBE_ALIAS=1 for this game (vka_tex.c same_target): a 2D array and a cube map over the same memory share one image",
     'why': "3DECKER-NX, recommend any: the profile's author ran it with that part of peanuts-native #2266; without it reflections drawn into the array are not in the cube the game samples; untested here",
     'retire': "the sharing is the rule for every game, once phone runs show the same pictures"}),
    ('0100BDE00862A000', 'DM_VK_DEPTH_FOLLOW', {'class': 'repair', 'what': "DM_VK_DEPTH_FOLLOW=1 for this game (vka_tex.c vka_tex_depth_follow, vka_linger.h vkln_max): a small depth target that is not the image last drawn into over its storage starts at the far value, and up to 512 images outlive their texture objects instead of 32",
     'why': "3DECKER-NX, recommend any: each crowd sprite's 88 and 96 sized depth buffers share one storage and are not cleared every frame, and about 150 small targets are finalized at once, so spectators vanish; measured by peanuts-native #3755 on an Adreno 740 (257 of 296 frames wrong without it, 0 of 260 with it); untested here",
     'retire': "depth content carried between images of different sizes over one storage, for every game"}),
    ('0100521017B2A000', 'DM_ALIAS_WRITABLE', {'class': 'repair', 'what': "DM_ALIAS_WRITABLE=1 for this game (hle_svc.c): the alias region stays writable whole, so the kernel keeps one memory map instead of one per protection boundary",
     'why': "3DECKER-NX, recommend any: Unreal Engine 4 maps and gives back its virtual ranges in 64 KB steps until the process reached vm.max_map_count and MapPhysicalMemory stopped with ENOMEM on nx2android's host (52607c811); untested here",
     'retire': "the alias region is writable whole for every game, once phone runs show no cost"}),
    ('0100E2D00FE90000', 'DM_ALIAS_WRITABLE', {'class': 'repair', 'what': "DM_ALIAS_WRITABLE=1 for this game (hle_svc.c): the alias region stays writable whole, so the kernel keeps one memory map instead of one per protection boundary",
     'why': "3DECKER-NX, recommend any: Unreal Engine 4 maps and gives back its virtual ranges in 64 KB steps until the process reached vm.max_map_count and MapPhysicalMemory stopped with ENOMEM on nx2android's host (52607c811); untested here",
     'retire': "the alias region is writable whole for every game, once phone runs show no cost"}),
    ('0100ACD0163D0000', 'DM_VK_ONE_LANE', {'class': 'choice', 'what': "the profile's subgroup_one_lane shaders run with one-invocation subgroups on any driver (vka_shader.c one_lane_env; by default only on Qualcomm's driver)",
     'why': "a player option since 2026-12-08, no longer recommended on Turnip: on Turnip 27.0.0-R2 with the default shuffle module the tile pass (752e5bf8b7496d94) and its helper (da62b52f4641ad83) run and the picture matches the option's (AYN Thor runs crow/cC; the earlier grey road squares were measured on an older Turnip build)"}),
    ('0100ACD0163D0000', 'DM_VK_TU_FLUSHALL', {'class': 'choice', 'what': "TU_DEBUG=flushall for Turnip: its caches flushed after every draw (GameActivity.settingsEnv; vka_dev.c logs it)",
     'why': "a player option since 2026-12-09, no longer recommended on Turnip: the road decals that read the depth the G-buffer pass wrote are split from that pass for every game since #2082 (vka_dfeed_split). Not rerun on the roads (owner decision 2026-12-09); the game note says to turn the option on if the dark blocks come back"}),
    ('0100A6301214E000', 'DM_VK_BAR_SPLIT', {'class': 'repair', 'what': "DM_VK_BAR_KEEP=0: the replay ends the draw pass at every game barrier (GameActivity.settingsEnv)",
     'why': "on the Adreno 840 with Turnip the Somniel's fountain water loses its shore gradient for one frame in 4 to 8 % of frames while game barriers are taken inside the pass, and in none while they end it",
     'retire': 'replay: the draw that needs the pass ended at a kept game barrier, found by bar_hazard itself, for every game'}),
    ('0100A6301214E000', 'DM_VK_TU_FLUSHALL', {'class': 'choice', 'what': "TU_DEBUG=flushall for Turnip: its caches flushed after every draw (GameActivity.settingsEnv; vka_dev.c logs it)",
     'why': "a player option since 2026-12-09, no longer recommended on Turnip: the water and effect draws that read the depth their own pass wrote are split from that pass for every game since #2082 (vka_dfeed_split), the cause the option's full flush stood in for; the runs that showed the bloom orbs predate it. Not rerun on a phone (owner decision 2026-12-09); the game note says to turn the option on if the orbs come back"}),
    ('0100EA80032EA000', 'DM_VK_TU_LATE_PREAMBLE', {'class': 'repair', 'what': "IR3_SHADER_DEBUG=noearlypreamble for Turnip: no early shader preambles (GameActivity.settingsEnv; vka_dev.c logs it)",
     'why': "on the Adreno 722 with Turnip Duo v5.1 the corners of cards, buttons and dialogs and the coins are cut off or mangled with early preambles, and whole without; Qualcomm's driver draws them whole either way. The cause in the driver is not found",
     'retire': "a Turnip build that draws the main menu's cards whole with the option off"}),
    ('0100F4C009322000', 'DM_P3_NO_DOF', {'class': 'choice', 'what': "an option_patch word that lets agl's depth of field draw return at once (main+0x103f678): no blur before or behind the captain",
     'why': "a look some players want; the game draws its blur without it"}),
    ('0100F4C009322000', 'DM_VK_TU_LATE_PREAMBLE', {'class': 'repair', 'what': "IR3_SHADER_DEBUG=noearlypreamble for Turnip: no early shader preambles (GameActivity.settingsEnv; vka_dev.c logs it)",
     'why': "on the Adreno 722 with Turnip Duo v5.1 the interface's four-part boxes are torn at their corners, another way each frame, with early preambles, and whole without; the constant buffers are right and steady. The cause in the driver is not found",
     'retire': "a Turnip build that draws the title menu's boxes whole with the option off"}),
    ('0100FF500E34A000', 'DM_VK_TU_FLUSHALL', {'class': 'repair', 'what': "TU_DEBUG=flushall for Turnip: its caches flushed after every draw (GameActivity.settingsEnv; vka_dev.c logs it)",
     'why': "recommended on the Adreno 840 with Turnip Gen8 V39-patched (driverVersion 0x06863063) only: there the GPU stops in a late part of a normal field frame and the device is lost after 2 to 36 min, at 30 and at 60 fps (a player's phone and a Galaxy Z Fold 8); with the option the Fold played the same save for 44 min without it. The cause in the driver is not found",
     'retire': "the recommend row goes once a run of 45 min in the Colony 9 field on that GPU and driver build (or the driver build that replaces it) has no GPU hang with the option off"}),
    ('010076F0049A2000', 'DM_VK_PSO_CRASH_MEMO', {'class': 'choice', 'what': "a pipeline the driver's compiler crashed on is made without optimization at the next start, and left out after a second crash (vka_pso.c full_pipeline, vka_psocrash.h)",
     'why': "a player option, off: Arm's r44p1 driver on a Mali-G615 crashes compiling one model shader pair before the first picture (report 551). Not run on a phone"}),
    ('0100ACD0163D0000', 'DM_VK_NO_OCCLUSION', {'class': 'choice', 'what': 'occlusion queries off: every samples-passed report writes 1 (vka_exec.c oq_on, DM_VK_OCCLUSION=0)',
     'why': "a player option since 2026-12-08, no longer recommended on Turnip: #1738 made SAMPLES_PASSED cumulative from the first report for games that never reset the counter, as UE3 does (the End minus Start = 0 reads); on Turnip 27.0.0-R2 with the option off the game runs as with it (AYN Thor, opening scene, same [RED] lines, occlusion reports live, p50 33.44 ms both)"}),
    ('01004BC0166CC000', 'DM_VK_NO_OCCLUSION', {'class': 'choice', 'what': 'occlusion queries off: every samples-passed report writes 1 (vka_exec.c oq_on, DM_VK_OCCLUSION=0)',
     'why': "a player option since 2026-12-09, no longer recommended on Turnip: #1738 made SAMPLES_PASSED cumulative from the first report, which retired the same recommend for Batman: Arkham Knight (#2316). Not rerun on a phone (owner decision 2026-12-09); the game note says to turn the option on if characters vanish"}),
    ('0100B1A00D8CE000', 'DM_NVN_REPORT_VALUE_TS', {'class': 'repair', 'what': "value reports (nvnCommandBufferReportValue) also carry the GPU time at +8, as a timestamp counter report lays it out (hle_nvn.c, nvn_gpu_ts.h)",
     'why': "the game times its GPU work as [end+8] - [start+8] of two value reports and its dynamic resolution reads 0 ms without it, so it never lowers its resolution (README.md, Dynamic resolution and game clock); recommended on every phone",
     'retire': "value reports carry the GPU time at +8 for every game (DM_NVN_REPORT_VALUE_TS on by default once no profile packs value reports 4 bytes apart); the option and recommend rows go then"}),
    ('0100B1A00D8CE000', 'DM_VK_NO_OCCLUSION', {'class': 'choice', 'what': 'occlusion queries off: every samples-passed report writes 1 (vka_exec.c oq_on, DM_VK_OCCLUSION=0)',
     'why': "a speed trade-off: on the Adreno 740 with Turnip 27.0.0-R2 16.0 to 17.7 fps at the level's first hall against DM_VK_OQ_SYSMEM=1 (not yet measured against the default 0), and every Adreno 740 run used it; recommended there only (README.md, Adreno 740)"}),
    ('0100B1A00D8CE000', 'DM_VK_IR3_NOPREAMBLE', {'class': 'choice', 'what': "IR3_SHADER_DEBUG=nopreamble for Turnip: shaders built without preambles (GameActivity.settingsEnv; vka_dev.c logs it)",
     'why': "a speed trade-off for this game's many short draws: on the Adreno 740 with Turnip 27.0.0-R2, 17.7 to 21.8 fps at the level's first hall with occlusion queries off; recommended there only (README.md, Adreno 740)"}),
    ('010035F022078000', 'DM_VK_TEX_FOLLOW_OFF', {'class': 'repair', 'what': "DM_VK_TEX_FOLLOW=0 for this game (vka_tex.c nvn_tex_follow): texture follow off, so its registered list stays empty",
     'why': "3DECKER-NX, recommend any: with texture follow on, the registered list grew past 35,000 within minutes (a TextureInitialize on a live object registers it again without ft_del) and the game's frame work with it, into 40 to 48 fps and slow motion; three players' runs with DM_VK_TEX_FOLLOW=0 held 59 to 60 fps for 7 to 10 minutes (upstream issue #2585). The rule took nothing in this game (flushes marked 0.00)",
     'retire': "ft_del for the old serial when nvnTextureInitialize re-initializes a live texture object (hle_nvn.c), checked with a 10-minute Sparking! ZERO run whose registered count stays flat"}),
    ('01004A600EC0A000', 'DM_VK_TBUF_RUNS', {'class': 'repair', 'what': "a buffer texture read as an image whose sparse virtual pool range lies in several physical runs is copied run by run (vka_tbuf.c copy_runs); without it the image is not bound",
     'why': "3DECKER-NX, after Polar (hidayat077/Polar): Anvil streams its 144 MiB mesh index and 32 MiB skinning buffers into virtual pool chunks mapped wherever there is room (README.md, a giant grey stretched triangle in Polar's engine). Off by default, untested in this replay",
     'retire': "the run-by-run copy on for every game, once a phone run of a game with fragmented virtual-pool buffer textures shows them bound and no game slower"}),
    ('01004A600EC0A000', 'DM_VK_WORKER_OFF', {'class': 'repair', 'what': "DM_VK_WORKER=0 for this game (vka_worker.c vka_worker_on): submissions and presents replayed inline on the game's thread",
     'why': "3DECKER-NX, recommend any, after Polar (hidayat077/Polar): Anvil submits from several task threads and reuses indirect and guest buffers while an asynchronous replay still reads them (a VK_ERROR_DEVICE_LOST hang on Qualcomm's driver). Polar set it as a game_env row, which here only answers the game's own getenv; untested in this replay",
     'retire': "the replay tells a buffer the game reuses from one it is done with, checked with a Fenyx Rising run on Qualcomm's driver without a device loss and the option off; the option and recommend rows go then"}),
    ('0100623017A58000', 'DM_AUDREN_NOBLOCK', {'class': 'repair', 'what': "audio renderer updates rate-limited instead of waiting for a rendered frame (hle_audren.c h_ars_Update)",
     'why': "3DECKER-NX, recommend any: Alan Wake Remastered (from Polar) calls AudioRenderSystem::Update from its frame path, so the 15 ms wait for a rendered frame and the full-queue wait held its cutscenes at about 20 fps. Polar set it as a game_env row, which here only answers the game's own getenv; 30 fps cutscenes with sound measured in Polar's engine, untested in this replay",
     'retire': "the host tells a frame-path update from a sound thread's and rate-limits only the former, checked with an Alan Wake cutscene at full rate and the option off; the option and recommend rows go then"}),
    ('010099C022B96000', 'DM_HAGI_DSP_WATCHDOG_OFF', {'class': 'repair', 'what': "option_patch: JASDriver::updateDSP()'s b.mi to JASDsp::killChannel() at main+0x37574 (1.3.1) made a nop, so a collapsed first subframe no longer kills sound effects and voices",
     'why': "3DECKER-NX, recommend any, from Polar (hidayat077/Polar ec3177dce, MIT): when the 3-slot AI ring is not full at a block's end DSP-MAIN chains the next block at once, subframe_ticks[0] falls under 0.66 ms and the 1.1 ratio check kills live channels (Peach's opening letter cut off; Polar's SD870 runs). Untested in this app",
     'retire': "the host's audio output keeps the AI ring full at block ends (no chained block), checked with Peach's letter heard whole and the option off; the option and recommend rows go then"}),
    ('010099C022B96000', 'DM_QOS_MAP', {'class': 'choice', 'what': "DM_QOS_MAP=1 for this game with the profile's qos_edges 18,44 (hle_thread.c qos_map_init): Hagi's audio and DSP threads at nice -4, the game's at 0, the rest at +10",
     'why': "3DECKER-NX, from Polar (hidayat077/Polar 17eb912c6): fewer audio underruns on an SD870. Off by default here: the 60 fps runs and the core lock (core_preempt lock_always) were checked without it; untested in this app",
     'retire': "a phone A/B with Galaxy 2 (where it is recommended) shows no frame-rate cost; then it becomes this profile's qos_map on and the option goes"}),
    ('0100FD8022DAA000', 'DM_HAGI_DSP_WATCHDOG_OFF', {'class': 'repair', 'what': "option_patch: JASDriver::updateDSP()'s b.pl at main+0x53d734 (1.4.0) made an unconditional b past the report and the bl JASDsp::killChannel()",
     'why': "3DECKER-NX, recommend any, from Polar (hidayat077/Polar 553e04007, MIT): the same false kill as Super Mario Galaxy's, with the branch's sense inverted. Untested in this app",
     'retire': "as Super Mario Galaxy's row"}),
    ('0100FD8022DAA000', 'DM_QOS_MAP', {'class': 'repair', 'what': "DM_QOS_MAP=1 for this game with the profile's qos_edges 18,44 (hle_thread.c qos_map_init)",
     'why': "3DECKER-NX, recommend any, from Polar (hidayat077/Polar 553e04007, whose profile has qos_map on): Hagi's audio and DSP threads ahead of main and subsdk0 against JASDriver and AAudio underruns (SD870). Untested in this app",
     'retire': "a phone A/B shows it helps and costs no frames: then the profile's qos_map on replaces the option"}),
    ('010099C022B96000', 'DM_VK_TU_SYSMEM', {'class': 'repair', 'what': "TU_DEBUG=sysmem for Turnip: render passes drawn straight to memory, not in the GPU's tile memory (GameActivity.settingsEnv; the guest Vulkan path logs TU_DEBUG at its vkCreateDevice)",
     'why': "3DECKER-NX, recommended on the Adreno 830 with Turnip only: there the results of the game's EFB copies (the surfing penguin's water, dialog text and boxes, the Comet Observatory's floor) are missing or black with DM_VK_GUEST_PASS_COPY on and no [RED] line (reports #25, #76, #164, #165), while Adreno 650 to 750 with Turnip draw them; the 830's Turnip builders say its GMEM rendering is broken and TU_DEBUG=sysmem is the workaround. Untested on a phone",
     'retire': "a Turnip build whose Adreno 830 GMEM draws the penguin's water, the dialog boxes and the Observatory floor with the option off; the option and recommend rows go then"}),
    ('0100FD8022DAA000', 'DM_SPIN_EARLY', {'class': 'choice', 'what': "DM_SPIN_EARLY=1 for this game: the yield back-off starts after 0.5 ms of repeated yields instead of 2 ms (hle_thread.c spin_env, as DM_SPIN=backoff=250:500)",
     'why': "3DECKER-NX, recommend any: Galaxy Z Fold6 (Adreno 750) A/B 2026-12-21: 60 % fewer yields, CPU 136 → 128 %, 60 fps unchanged"}),
    ('0100EA80032EA000', 'DM_A32_HEAP_FIT', {'class': 'repair', 'what': "DM_A32_HEAP_FIT=1 for this game (a32_host_app.c heap_cap): while the 32-bit heap region is below 1,696 MB, sead's SoundHeap (224 MB at the least) and then CourseCacheMgr (24 MB at the least) are made smaller by what it lacks of 1,760 MB, and failed allocations are logged",
     'why': "3DECKER-NX, recommend any (reports 260, 286, 313, 321, 322): Android 13 on the AYN Thor and the MANGMI Pocket Max leaves 1,536-1,580 MB below 4 GB (the runtime's JIT caches right below the free range) and the game needs more than 1,632 MB; Galaxy Z Fold6 2026-12-22 with a 1,568 MB region and SoundHeap at 224 MB: no crash, 60 fps, 3 min",
     'retire': "a game process with 2 GB free below 4 GB (one not forked from the zygote), or the game's fixed heaps sized from what it is given"}),
    ('0100EA80032EA000', 'DM_VK_GIVEBACK_ATOMIC', {'class': 'repair', 'what': "DM_VK_GIVEBACK_ATOMIC=1 for this game (vka_mem.c unplace, vka_gbmove.h): a finalized pool's pages move into place with their bytes (mremap) instead of zero pages mapped over the range and the bytes copied back",
     'why': "3DECKER-NX, recommend any: the suspect of rare crashes when a level ends, as in Mario Kart 8 Deluxe: another thread could read the range as zeros between the zero map and the copy. The crash itself was not reproduced here",
     'retire': "the atomic give-back becomes every game's default (no measurable cost elsewhere); then the switch's default turns on and the option and recommend rows go"}),
    ('010048701995E000', 'DM_A32_HEAP_FIT', {'class': 'repair', 'what': "DM_A32_HEAP_FIT=1 for this game (a32_host_app.c fixed_pools_install): while the 32-bit heap region is short, the 450 MB texture pool is made with 386 MB, and the Guide's clip player gets a smaller block when malloc refuses its 96 MB (lm2_clip_hook); below 1,546 MB the 342 MB transient pool goes to another free range (lm2_second_range)",
     'why': "3DECKER-NX, recommend any (reports 244, 266, 422, 446, 462, 467): Android 13 on the AYN Thor and the Retroid Pocket 6 leaves 1,546-1,578 MB below 4 GB and the last of the game's pools gets no memory; it uses 384 MB of textures (14 min of play, Galaxy Z Fold6, 2026-12-23), and with the region held to 1,546 MB the title crashed without it and ran at 60 fps with it; not tried on those phones",
     'retire': "a game process with 2 GB free below 4 GB (one not forked from the zygote)"}),
    ('0100F4C009322000', 'DM_A32_HEAP_FIT', {'class': 'repair', 'what': "DM_A32_HEAP_FIT=1 for this game (a32_host_app.c p3_init_hook): while the 32-bit heap region cannot hold the 52 MB block and the 1,545 MB root heap of the game's start, the root heap is what the region leaves",
     'why': "3DECKER-NX, recommend any (reports 320, 358): Android 13 on the AYN Thor and the Retroid Pocket 6 leaves 1,546-1,578 MB below 4 GB and the game's start asks for 1,597 MB; with the region held to 1,546 MB on a Galaxy Z Fold6 the title crashed without it and ran at 30 fps with it (2026-12-23); not tried on those phones",
     'retire': "a game process with 2 GB free below 4 GB (one not forked from the zygote)"}),
    ('0100152000022000', 'DM_VK_GIVEBACK_ATOMIC', {'class': 'repair', 'what': "DM_VK_GIVEBACK_ATOMIC=1 for this game (vka_mem.c unplace, vka_gbmove.h): a finalized pool's pages move into place with their bytes (mremap) instead of zero pages mapped over the range and the bytes copied back",
     'why': "3DECKER-NX, recommend any: the suspect of the rare crash while a course loads (reports #133): another thread could read the range as zeros between the zero map and the copy. Fold6 (Adreno 750) 2026-12-21: 20 min, 12,384 give-backs all moved, 60 fps, no crash; the crash itself was never reproduced",
     'retire': "the atomic give-back becomes every game's default (no measurable cost elsewhere); then the switch's default turns on and the option and recommend rows go"}),
    ('01001C8016B4E000', 'DM_VK_IMG_REG_CPU', {'class': 'repair', 'what': 'DM_VK_IMG_REG_CPU=1 for this game (vka_tex.c write_tex, vka_wbfollow.h wbf_reg_writes): registering a linear texture as an image does not mark it GPU-written',
     'why': '3DECKER-NX, recommend any: the glyph cache was copied back over letters the CPU had just drawn; measured by Peanuts Native 260d122f (pull request #3635) on an Adreno 650 with Turnip, letters missing with the mark and complete without it; untested here',
     'retire': 'a registration marks no linear texture for every game, once phone runs of other games with such textures show the same pictures'}),
    ('01006560184E6000', 'DM_VK_BC1_ALPHA', {'class': 'repair', 'what': "DM_VK_BC1_ALPHA=1 for this game (vka_bc1alpha.h): NVN's RGB_DXT1 textures are made BC1 with one-bit alpha",
     'why': "3DECKER-NX, recommend any: the meter bars' textures have transparent texels that BC1_RGB reads opaque black; an earlier build of Peanuts Native pull request #2798 showed them right on an AYN Thor (Turnip, version 1.29.0); untested here",
     'retire': 'RGB_DXT1 is read with its one-bit alpha for every game, once a test on a console or several games shows that the console does'}),
    ('0100C2500FC20000', 'DM_VK_UPLOAD_FINITE', {'class': 'repair', 'what': 'DM_VK_UPLOAD_FINITE=1 for this game (vka_finite.h, vka_tex.c upload_): NaN and infinity in float textures uploaded from guest storage go in as 0',
     'why': "3DECKER-NX, recommend any: Side Order's reflection cube array comes in with NaN texels from storage a render target used before; measured by Peanuts Native pull request #3609 on an AYN Thor (Turnip, version 12.0.0), 3,541 texels set to 0 and the blotches gone; untested here",
     'retire': "the storage under a render target holds what the GPU drew, or every game's float uploads are cleaned once phone runs show the same pictures"}),
    ('01004A600EC0A000', 'DM_VK_IB_VWIN', {'class': 'repair', 'what': 'DM_VK_IB_VWIN=1 for this game (vka_mem.c vka_vwin_index, vka_vwidx.h): an index buffer in several pieces of a virtual pool is drawn through a sparse buffer instead of being skipped or cut',
     'why': "3DECKER-NX, recommend any: Polar (hidayat077/Polar, MIT) needed index buffers gathered from several pieces for this game's objects; this replay left such draws out. Untested here; how many draws it is about is not known (the log now counts them)",
     'retire': 'index buffers in several pieces go through a window for every game, once phone runs show it safe'}),
    ('0100F2200C984000', 'DM_VK_IMG_UPGRADE_HELD', {'class': 'repair', 'what': "a window texture bound as a shader image without the image flag is remade with storage use also while recorded presents hold it (vka_tex.c img_storage_upgrade, vka_imgholds.h)",
     'why': "3DECKER-NX, recommend any (report 561): the log shows a 1920x1080 display texture without a storage view, so what the game's compute shader wrote into it was lost. Not run on a phone; that it is the flicker's cause is not proven",
     'retire': "recorded holds stop counting for every game, once phone runs of this game and of others with window textures as shader images show the picture right"}),
    ('0100F2200C984000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': "3DECKER-NX, recommend any: one player (Adreno 732, reports 809 and 822) saw stages flicker with background pipelines on and right with them off; an earlier log counts 22,963 draws left out by frame 2700. Off, a new stage may pause the first time"}),
    ('0100F2200C984000', 'DM_NET_CLOCK', {'class': 'repair', 'what': "nn::time::StandardNetworkSystemClock::GetCurrentTime answers with the user clock instead of a failure (hle_time.c h_time_NetNow)",
     'why': "3DECKER-NX, recommend any (reports 561, 688): the game can stay on Updating Game Data at the title; nx2android, where it plays, answers this call that way. A guess: no log shows that the game asks. Not run on a phone",
     'retire': "a log's [asked] lines show that the game never asks for the network clock, or phone runs show that every game takes the answer"}),
    ('0100853015E86000', 'DM_VK_BC_ALIAS_LEVELS', {'class': 'repair', 'what': "an uncompressed alias with fewer levels than its BC texture counts as its block alias (vka_tex.c bc_alias_match); its levels are copied into the BC texture's first ones",
     'why': "3DECKER-NX, after Polar (hidayat077/Polar): genmipmap_comp_compressbc* write BCn blocks into uint storage images over the BC textures' memory (README.md); the replay already syncs aliases of the same levels in both creation orders. Off by default, untested in this replay",
     'retire': "the alias rule takes fewer-level aliases for every game, once a phone run shows the No Man's Sky terrain textures right and no other game's BC sync count changes"}),
    ('01008D4007A1E000', 'DM_VK_T2T_MIRROR_ANY', {'class': 'repair', 'what': "a same-format texture copy into a destination the GPU has not written is mirrored into its storage, which then follows the CPU's writes (vka_tex.c vka_tex_mirror_mip)",
     'why': "3DECKER-NX, after Polar (hidayat077/Polar): UE3's AsyncReallocateTexture2D copies the coarse mips on the GPU and streams the fine ones from the CPU into a texture neither registered nor tracked (README.md, streamed textures pitch black). Off by default, untested in this replay",
     'retire': "the mirror for every untracked destination, once a phone run of Outlast and of a UE4 game shows streamed textures right"}),
    ('0100DCA0064A6000', 'DM_LM3_FIXED_RES', {'class': 'repair', 'what': "option_patch words that pin the game's render scale and its docked cap to 1.0 (theboy181's Disable Dynamic Resolution, and the live scale pinned, #398)",
     'why': "the option itself is a real trade-off (more GPU time, a steady size), but the profile turns it on for every player (recommend any): without it the Vulkan replay keeps a GPU-written image for each live render size. A player choice from 2026-12-08 (#2177) to 0.2.0, when players' images grew from 436 to 4,710 MiB in about two minutes and Android closed the game (#2573, Adreno 660, no image family made)",
     'retire': "the old sizes' images freed: image families (DM_VK_IMG_FAMILY) for every image of a render size, depth targets too, on every phone, or the superseded-image sweep (DM_VK_IMG_DEAD, #1992) taken by this game's baseline; the recommend row goes once a phone run at the game's own changing resolution keeps its images under 1,000 MiB for 20 minutes"}),
    ('01007A2027548000', 'DM_VK_PRESENT_TL_NO_PREWAIT', {'class': 'choice', 'what': "the present thread hands each frame on without its CPU wait when the host signals the timelines (vka_present.c prewait)",
     'why': 'a measured speed-up on one Turnip build for the Adreno 650 (PR #164, Retroid Pocket Flip 2), which the recommend row turns on for that driver; the submission still waits on the timeline, and the player may turn it off'}),
    ('0100149019460000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': _PSO_ASYNC + ': the opening scene lit green; the player may still turn them on for fewer first-run stalls'}),
    ('01007C600EB42000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': _PSO_ASYNC + ': a scene lit green; the player may still turn them on'}),
    ('0100CC80140F8000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': _PSO_ASYNC + ': the opening map drawn white; the player may still turn them on'}),
    ('01003DC0144B6000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': _PSO_ASYNC + ': the colour grading LUT, drawn once at scene load, stayed all zeros and the whole picture black on a cold cache'}),
    ('0100C8E01DD16000', 'pso_async=off', {'class': 'choice', 'what': 'Background pipelines off by default for this game (DM_VK_PSO_ASYNC=0): a pipeline the cache lacks is made on the frame',
     'why': _PSO_ASYNC + ': the whole first level lit green and white; off it stalls up to 3.4 s on the first run instead'}),
    ('0100CBF022E18000', 'DM_VK_EAGER_TEX', {'class': 'repair', 'what': "a texture pool slot makes and uploads its texture when the slot is written (vka_tex.c write_tex), offered as an option and recommended on every driver",
     'why': "the arena's one-time light-probe bake samples bindless texture pool slots on their first frame; without the uploads they read empty black and the players and crowd stay unlit",
     'retire': "replay: an image made and uploaded for a pool slot before the first draw or dispatch that samples it, for every game, so no profile needs every registered texture made"}),
    ('0100CBF022E18000', 'DM_NBA_MYCAREER_OFFLINE', {'class': 'choice', 'what': "option_patch words that keep MyCAREER on the game's own offline code: the menu, save, build editor and save-load stops go through, and the chapter that would enter the online City plays the career's next scheduled game instead (MyCareer_PlayNextGame)",
     'why': "a player option, off by default: without a network the game refuses MyCAREER and a loaded career waits for the City's world server for good; the option trades the City, its story scenes and online rewards for an offline season"}),  # PEANUTS
    ('0100801011C3E000', 'DM_P5S_30HZ', {'class': 'choice', 'what': "an opt-in option_patch set that restores Persona 5 Strikers' original 30 Hz gameplay timing for devices that cannot sustain 60 FPS",
     'why': "player-selectable timing choice, off by default; restart required. The existing native 60 Hz behavior remains the default"}),
]
_TSB_CHECK = ("a check, not a fix and no repair: the rewriter's Unity 2018 ThreadedStreamBuffer rule makes the load-acquires for every Unity 2018 module (patch_nso.py unity_tsb_sites), "
              "and the profile's `rule unity_tsb <count>` row only makes a rewrite where it changes fewer loads than the cut rows it listed until 2026-12-07 a [RED] line")
_NIER = {'class': 'enhance', 'why': '60 fps and its dynamic-resolution floor: the console runs it at 30'}
PATCH_LEDGER = [   # (title ID, the BINDING entry's 'what', entry {'class', 'why'[, 'retire': a repair's only]})
    ('0100B6400CA56000', 'the start-up command "t.MaxFPS 30" read as 60', {'class': 'enhance', 'why': '60 fps: the game caps itself at 30 with its own start-up command (profile from peanuts-native #1602; untested here)'}),
    ('0100183010F12000', 'online client made although its components report an error', {'class': 'repair', 'why': "the host refuses the game's certificate imports without a network and the game then uses a client it never made (profile from peanuts-native #890; untested here)", 'retire': "certificate imports that answer as a console's without a network (hle_offline.c)"}),
    ('010019401051C000', 'movie event thread: an output-ready event of a player already gone is not read', {'class': 'compat', 'why': "the game's own code: the event thread does not check the movie player its main thread may have just freed (from Diego's profile, nxnative #459; untested here)"}),
    ('0100111004460000', 'SONIC FORCES 60 fps render cadence', {'class': 'enhance', 'why': '60 fps: the game renders one of every two updates (from nxnative; untested here)'}),
    ('01001270012B6000', 'SONIC FORCES 60 fps render cadence', {'class': 'enhance', 'why': '60 fps, as the other release (from nxnative; untested here)'}),
    ('0100AA80194B0000', 'Hagi audio timer recovery', {'class': 'repair', 'why': "Hagi mutes 100 cycles of queued sound when its audio timer wakes late, and Android's timers wake later than the console's (peanuts-kits #94, seen on an AYN Thor; untested here)", 'retire': "guest timer wakes within one audio period on a phone under load, checked by listening with the cuts off"}),
    ('0100D680194B2000', 'Hagi audio buffer and queue locks', {'class': 'repair', 'why': "the game's audio and loading threads are pinned to core 0 and count on never running at once, and the host runs them together (peanuts-kits #95: crashes at main+0x3dbfe4 and main+0x3f03bc on an AYN Thor; untested here)", 'retire': "a per-core scheduler that never runs two threads of one core at once; the obs rows go then"}),
    ('0100D680194B2000', 'Hagi audio timer recovery', {'class': 'repair', 'why': "as Pikmin 1: a late wake of the audio timer mutes 273 ms of queued sound (peanuts-kits #95, seen on an AYN Thor; untested here)", 'retire': "guest timer wakes within one audio period on a phone under load, checked by listening with the cuts off"}),
    ('01006F600FFC8000', 'first-run auto-load selects gameplay slots only', {'class': 'compat', 'why': "the game's own first-run callback loads its settings slot as gameplay and clears the slot the player chose; the next scan of the saves writes over its buffer's pointer (from nxnative; reports 411 and 862, not run here)"}),
    ('0100CAC01C2E4000', 'sprite sheet loader: three empty ticks after each sheet file', {'class': 'compat', 'why': "the game's own loader: two large sheet files loaded in one frame do not fit in its heap, and whether they share a frame depends on how long the loading steps before them take, which no host can make the console's"}),
    ('01003FD01F22E000', 'Unity 2022 render queue: 127 wait-flag loads become load-acquires', {'class': 'repair', 'why': "Unity 2022.3's threaded command stream misses a wake on the phone's cores (profile from nx2android; untested here)", 'retire': "the rewriter's unity_tsb rule extended to Unity 2022 modules, once its fingerprint is checked on them"}),
    ('0100B6F01DAF6000', 'frame limiter and resource loader sleep instead of yielding', {'class': 'compat', 'why': "the game's own busy waits, cheap on the console and a whole big core on a phone (profile from nx2android, untested here)"}),
    ('0100000000010000', 'save thread start: its done flag is cleared before its message is sent', {'class': 'compat', 'why': "the game's own order in al::AsyncFunctorThread::start, right on the console, where threads of one core never run at once (row from kalasyan's nx2android; untested here)"}),
    ('01007EF00011E000', 'model command pool rounded to its pool size', {'class': 'repair', 'why': "the host's command records are smaller than the console's and the game's allocator then adds bookkeeping its exactly sized model heap has no room for (from nxnative; not run here)", 'retire': "command records sized as the console's where the game reads their size back"}),
    ('0100000000010000', 'new game: InitSystem finishes before the first scene is made', {'class': 'compat', 'why': "the game's own two threads, of one priority and core, take turns on the console and here write its unlocked resource tables at once (from nxnative; not run on a phone here yet)"}),
    ('01001F5010DFA000', 'two lock loops: the stack store leaves the exclusive loop', {'class': 'compat', 'why': "the game's own machine code: a store between an exclusive load and its store, which the Arm rules do not promise ends (words confirmed by two players in Peanuts Native's issue #363; not run here)"}),
    ('0100E95004038000', 'Monolith memory regions keep their lock', {'class': 'compat', 'why': "the engine's own regions made without a lock and filled by four loader threads that share one core on the console (from nxnative; not run here)"}),
    ('0100FF500E34A000', 'Monolith memory regions keep their lock', {'class': 'compat', 'why': "the engine's own regions made without a lock and filled by four loader threads that share one core on the console (from nxnative; not run here)"}),
    ('0100F2C0115B6000', 'screen-pick model finalization lifetime', {'class': 'compat', 'why': "the game frees a model while its own screen picker still reads it back, by its own frame counts (from nxnative; not run here)"}),
    ('01003D100E9C6000', 'REDengine 3 luminance histogram clear barrier', {'class': 'compat', 'why': "the engine's own missing barrier between the clear of its exposure histogram and its fill (from nxnative; not run here)"}),
    ('0100317013770000', 'Snowdrop luminance histogram clear barrier', {'class': 'compat', 'why': "the engine's own missing barrier between the clear of its exposure histogram and its fill (from nxnative; not run here)"}),
    ('01004A600EC0A000', 'Anvil indirect culling count barrier', {'class': 'compat', 'why': "the engine's own missing barrier between the clear of its culling counts and the culling that adds to them (from nxnative; not run here)"}),
    ('01004D300C5AE000', 'HAL Basil BaseSystem initialization precedes Info setup', {'class': 'compat', 'why': "the game's own setup race: two jobs of one parallel batch, each reading something the other makes (from nxnative, run there on a Mac; not run here)"}),
    ('01006B601380E000', 'HAL Basil BaseSystem initialization precedes Info setup', {'class': 'compat', 'why': "the game's own setup race: two jobs of one parallel batch, each reading something the other makes (from nxnative, its place only read there; not run here)"}),
    ('0100E7A019246000', 'start-up order: the option data is stored without waiting for the splash screen', {'class': 'compat', 'why': "the game's own start-up order (a null option model when its callback comes before the splash screen's end; profile from nx2android, untested here)"}),
    ('01008E0019388000', 'offline start: nn::ssl::Context::Create answers success', {'class': 'compat', 'why': "the game's own start-up needs an SSL context although it is offline (profile from nx2android, untested here)"}),
    ('010045301B86C000', 'texture streamer: a mip kept without adding size does not end the loop', {'class': 'compat', 'why': "the engine's own loop over sparse tile sizes, the same storage sizes as on the console (profile from nx2android, untested here)"}),
    ('0100F2200C984000', '1280x1080 preview textures take the uncompressed path', {'class': 'repair', 'why': "1280x1080 textures drew corrupted through the game's compressed path in nx2android's replay (profile from there; not checked in this replay)", 'retire': 'the picture checked on a phone without the cut: when the compressed path draws right here, the cut goes'}),
    ('0100C2801F22C000', 'Unity 2022 render queue: 127 wait-flag loads become load-acquires', {'class': 'repair', 'why': "Unity 2022.3's threaded command stream misses a wake on the phone's cores (profile from nx2android; untested here)", 'retire': "the rewriter's unity_tsb rule extended to Unity 2022 modules, once its fingerprint is checked on them"}),
    ('0100726014352000', 'offline play without a Battle.net login in the last 30 days', {'class': 'compat', 'why': "the game's own offline policy (a saved last-online time) that no offline console can meet; the host offers no online service (profile from Polar, a Banana Native fork; untested here)"}),
    ('0100801011C3E000', '60 Hz gameplay timing and presentation', {'class': 'enhance', 'why': "60 fps through the game's own update-rate writers: the console runs it at 30 (profile from Polar, a Banana Native fork; untested here)"}),
    ('01008CB0156BC000', 'render and camera scheduler at 60 Hz with elapsed animation deltas', {'class': 'enhance', 'why': "60 fps through the game's own scheduler constants: the console runs it at 30 (profile from Polar, a Banana Native fork; untested here)"}),
    ('01008D4007A1E000', "UE3's GMalloc setup cut and the host allocator in (hle_uemalloc.c)", {'class': 'repair', 'why': "the game's UE3 allocator returns NULL on the host at the first frame (profile from Polar, a Banana Native fork; untested here)", 'retire': "the host's allocator found engine-wide for UE3 without a Binned3 name (ue_malloc.py)"}),
    ('0100AB401F136000', 'offline recv packet construction: skip the online-subsystem calls on a null argument', {'class': 'compat', 'why': "the game's own online code calls through a null online-subsystem object when EOS is refused, which an offline console also refuses (profile from Polar, a Banana Native fork; untested here)"}),
    ('0100BAC01E57E000', 'frame config and presenter target 30 → 60 at the four Falcom frame-config blocks (+0x2227d0/+0x2227d8, +0x22a88c, +0x22b6a8/+0x22b6ac, +0x22bc74/+0x22bc7c)', {'class': 'enhance', 'why': "60 fps through the game's own frame-config blocks: the console runs it at 30 (profile from Polar, a Banana Native fork; untested here)"}),
    ('0100BAC01E57E000', 'camera aspect: the perspective cameras follow a picture wider than 16:9 (Game settings > Aspect ratio / Screen shape)', {'class': 'enhance', 'why': 'a wider picture for wider phones (Game settings > Aspect ratio / Screen shape) (profile from Polar, a Banana Native fork; untested here)'}),
    ('0100DE70085E8000', "UE3's GMalloc setup cut and the host allocator in (hle_uemalloc.c)", {'class': 'repair', 'why': "the game's UE3 allocator returns NULL on the host at the first frame (profile from Polar, a Banana Native fork; untested here)", 'retire': "the host's allocator found engine-wide for UE3 without a Binned3 name (ue_malloc.py)"}),
    ('0100DE70085E8000', '60 fps: UGameEngine::GetMaxTickRate returns 60 when the frame limit is on, and the present interval computed in PresentBackBuffer and EndDrawingViewport is 1', {'class': 'enhance', 'why': "60 fps through UE3's own tick-rate limit and present interval: the console runs it at 30 (profile from Polar, a Banana Native fork; untested here)"}),
    ('0100DE70085E8000', 'view aspect: the view follows a picture wider than 16:9 (Game settings > Aspect ratio / Screen shape)', {'class': 'enhance', 'why': 'a wider picture for wider phones (profile from Polar, a Banana Native fork; untested here)'}),
    ('0100E5D00CC0C000', 'guard particle GPU readback count (+0x41a90) and zero uninitialized particle state (+0xec40, +0x37760)', {'class': 'repair', 'why': 'the particle compute shaders are missing from the shader library on Vulkan, so the readback count is garbage (profile from Polar, a Banana Native fork; untested here)', 'retire': 'the runtime compute shaders added to the shader library'}),
    ('0100E5D00CC0C000', 'present interval 2 → 1 at window creation (+0x71ed08, +0x71f100) and in the operation-mode handler (+0x6edf4)', {'class': 'enhance', 'why': "60 fps through PhyreEngine's own present interval: the console runs it at 30 (profile from Polar, a Banana Native fork; untested here)"}),
    ('0100E5D00CC0C000', 'camera aspect: the cameras follow a picture wider than 16:9 (Game settings > Aspect ratio / Screen shape)', {'class': 'enhance', 'why': 'a wider picture for wider phones (profile from Polar, a Banana Native fork; untested here)'}),
    ('010095300B6A4000', 'South Park 60 fps target', {'class': 'enhance', 'why': '60 fps through the game\'s own frame-rate setter: the console runs it at 30 (profile from Banana Native via Cherry Native, untested here)'}),
    ('0100A8E016236000', 'BaseSystem initialization before dependent Info setup', {'class': 'compat', 'why': "the game's own setup race: RewardGet.OnSetup caches the GamePauseManager BaseSystem creates, and on the host Info setup can run first (profile from Banana Native via Cherry Native, untested here)"}),
    ('0100AE00096EA000', 'Hyrule Warriors: Definitive Edition menu timing',
     {'class': 'enhance', 'why': 'optional lower FPS caps with normal menu timing; the game keeps its own pacing otherwise'}),
    ('0100152000022000', 'extra cups: cup table, track maps, names, pictures, pass check, cup select page 2, track records',
     {'class': 'enhance', 'why': "a mod's content (extra cups and tracks), not a repair, although its purpose says runtime; it is to move to a mod library (P5)"}),
    ('0100B1A00D8CE000', 'RenderSubmit handoff: clear job handle and (fn, arg) before signaling/calling', {'class': 'compat', 'why': "the game's own handoff race: RenderSubmit (main+0x3298ff4) wakes the producer with blr x8 and only then clears the job handle ([x19+0x5b0]) and (fn, arg) ([x20]) that the woken producer may already have rewritten (unlocked stores in the game's code, main+0x3299044 and main+0x32b6c90); the producer runs on another core on Horizon too, so no host scheduling retires it"}),
    ('010029B0118E8000', 'frame limiter spin: its branch back cut', {'class': 'enhance', 'why': "the engine's 30 fps spin cut so the host's pacing and its 60 fps frame time hold"}),
    ('01002B00111A2000', '60 fps frame step: the KIDS frame task and frame-rate block', {'class': 'enhance', 'why': '60 fps: the console runs it at 30'}),
    ('0100346017304000', 'KTGL frame limiter threshold: 0 at one vsync a frame', {'class': 'enhance', 'why': 'the frame limiter let through at one vsync a frame: a higher frame rate than the console'}),
    ('010035F022078000', '60 fps: bypass UEngine::bUseFixedFrameRate (bit 6 of [GEngine+0x9c4]) in engine tick and battle step', {'class': 'enhance', 'why': "60 fps: the game's fixed 30"}),
    ('010038B015560000', 'job pool wake-up', {'class': 'compat', 'why': "the game's job pool puts a job in one worker's own queue and signals one shared auto-clear event, assuming the worker that slept first is that worker; Horizon's condition wake (priority, then FIFO) has no target worker and the host's matches Mesosphere's (peanuts-docs/reference/threads.md, 'One auto-clear event shared by a pool's workers'; dm/tools/check_thread_cuts.py): a lost wake-up and a boot hang in 4 of 6 Mac runs, the game's own bug"}),
    ('01003D200BAA2000', 'ThreadedStreamBuffer rule check: 131 loads', {'class': 'enhance', 'why': _TSB_CHECK + ' (131 in main 1.0.0)'}),
    ('01004AB00A260000', 'frame limiter 30 / 60 fps and its 1/30 or 1/60 update step', {'class': 'enhance', 'why': '60 fps: the console runs it at 30'}),
    ('010049900F546002', 'Hagi coroutine stack region 1 GB \u2192 64 MB', {'class': 'repair', 'why': "Hagi reserves 1 GB for its coroutine stacks beside a 4 GB + 2 MB GameCube region; with it the regions overrun the profile's alias region (BananaNative measured under 2 MB of stacks in play; profile from BananaNative, untested here)",
     'retire': "a host alias region that holds Hagi's full reservations"}),
    ('010055D009F78000', 'render intervals, the forced-interval flag and the render-wait timeout', {'class': 'enhance', 'why': 'every update shown: 60 fps where the console presents 30'}),
    ('010056B015FE8000', '60 fps intervals and dynamic-resolution constants', _NIER),
    ('010057D006492000', 'party-follower 30 Hz history/Blueprint throttle fix (2 cuts + 4 stubs)',
     {'class': 'enhance', 'why': 'smooth party-follower motion above 30 fps: the console runs it at 30'}),
    ('010062E01FE0C000', 'animation job pool: the wait no longer tidies the job vectors it may empty under running workers (crash at main+0xb7f958 / +0xb7f980, the picture stopping)',
     {'class': 'compat', 'why': "the game's pool wait tidies its job vectors holding neither mutex while PoseWorker threads on other cores take and move jobs: the waiting main thread is pinned to core 0 (mask 0x1, with PoseWorker01), PoseWorker00 to core 2 (mask 0x4) and PoseWorker02 runs on any core (mask 0x7), so the tidy and the workers legally overlap on Horizon and no scheduling retires it. AYN Thor A/B, 2026-12-08: with the cut 3/3 boots clean; without it 3/4 stopped (the main thread in the wait at main+0xb7f16c); without it and with the core lock held for good (DM_CORE_PREEMPT=lock, DM_CORE_LOCK_SECS=0) 4/8 stopped the same way (peanuts-docs/reference/threads.md, 'Job vectors emptied by a tidy while workers take from them')"}),
    ('01006BB00C6F0000', 'PhysX completion task release', {'class': 'compat', 'why': "a lifetime race in the game's PhysX completion task: the worker's release destroys the task after the unlock that lets the main thread rebuild it; the workers (cores 1 / 2) and the main thread (mask 0x7) legally overlap on Horizon, so no scheduling retires it (peanuts-docs/reference/threads.md, 'Late PhysX task destructor after the unlock'; dm/tools/check_thread_cuts.py replays the late release to the same null load)"}),
    ('01006F8002326000', "Animal Crossing: New Horizons' 60 fps variant (VARIANT_CUTS['60']: tmouh's ACNH 60 FPS + SpeedFix v1.4.5, speedfix60/main.tsv)",
     {'class': 'enhance', 'why': "a 60 fps mod the player picks (a variant)"}),
    ('01007300020FA000', '60 fps frame step (112 sites)', {'class': 'enhance', 'why': '60 fps: the console runs it at 30'}),
    ('010075101EF84000', 'rename bUseFixedFrameRate INI lookup key to xUseFixedFrameRate', {'class': 'enhance', 'why': "60 fps: the game's fixed 30"}),
    ('01007EF00011E000', 'interval controller: the lower bound and the GPU-time path', {'class': 'enhance', 'why': "sead's interval controller let to 60 fps: the console runs it at 30"}),
    ('01007EF00011E000', '60 fps frame step and render scale (ksys::VFR)', {'class': 'enhance', 'why': '60 fps and a render scale choice'}),
    ('01008DB008C2C000', 'dress-up slots: an empty slot skips the call that reads its handle', {'class': 'compat', 'why': "the game's dress-up function reads an outfit part's handle without checking that the part has loaded: a null read 1.5 s into the title screen, 2 of 12 cold boots measured by nx2android on Pokémon Sword on another handheld; no load pace is a Horizon guarantee; not seen on the AYN Thor here: kept as a guard"}),
    ('01008DD013200000', 'NVN device registry lock', {'class': 'compat', 'why': "a race in the game's Unity NVN graphics device: the main thread (core 0) and UnityGfxDeviceWorker (core 1) "
     "insert into one sorted registry with no lock; the two cores legally overlap on Horizon, so no scheduling retires it (peanuts-docs/reference/threads.md, 'Two threads of a Unity NVN device'): "
     "a SIGSEGV in std::set's copy in 4 of 40 phone runs without the lock, 0 of 40 with it"}),
    ('010093801237C000', 'cutscene frame time from the game clock at a 60 fps target', {'class': 'enhance', 'why': 'cutscenes at the 60 fps target'}),
    ('010082400BCC6000', 'texture binding: a binding that takes its sampler from an empty slot is skipped', {'class': 'compat', 'why': "Unity 2018.4's own texture binding reads a slot of a local array that its first pass never filled and nothing clears: stack leftovers, null here, 2 crashes in 10 launches without the cuts and 0 in 47 with them, measured by nx2android on a Legion Y700; not tried in 3decker-NX"}),
    ('01007F200B0C0000', 'job queue: a worker that finds the queue empty gives the lock back and waits again', {'class': 'compat', 'why': "the game's own race, which a phone's slower thread wake-ups widen: a worker signals the queue's event again for a job another worker has already been woken for, and none checks that the queue holds a job; the cuts add the check and nothing else"}),
    ('010019A01E2F2000', 'GPU frame timer start: no slot is taken from an empty free pool', {'class': 'compat', 'why': "the game's own unchecked index: its graphics thread takes free_pool[count - 1] of three GPU timer slots with no test for a count of 0 between the load and the store, which overwrites the count itself; it gets there whenever the GPU is more frames behind than it has slots"}),
    ('01009CC00C97C000', 'render thread state set before its done event', {'class': 'compat', 'why': "the game's render thread signals its done event, then stores the state its frame request checks: a request that reads the earlier state is dropped for good, and the window lies between two guest instructions, which no host scheduling can keep closed (a Unicorn replay of the game's own loop and request leaves state 2 and the flag set, as both reporters' DM_STALL_DUMP dumps of GitHub issue #1547 show; peanuts-docs/reference/threads.md, 'A frame request dropped while the render thread is between its two state stores')"}),
    ('0100A250097F0000', "r.SetRes sink: the window's width follows the picture's shape", {'class': 'enhance', 'why': "another picture shape than the console's 16:9, the player's Aspect ratio choice"}),
    ('0100A250097F0000', "camera projection: no letterbox at the picture's shape", {'class': 'enhance', 'why': "another picture shape than the console's 16:9, the player's Aspect ratio choice"}),
    ('0100A3900C3E2000', 'the base clock uses the host frame step', {'class': 'enhance', 'why': 'optional 60 fps with a real-time clock: the console runs at 30'}),
    ('0100A6301214E000', 'Unity QualitySettings.vSyncCount held at 1', {'class': 'enhance', 'why': '60 fps: the game asks for a vsync count of 2'}),
    ('0100ABF008968000', 'dress-up slots: an empty slot skips the call that reads its handle', {'class': 'compat', 'why': "the game's dress-up function reads an outfit part's handle without checking that the part has loaded: a null read 1.5 s into the title screen, 2 of 12 cold boots without the cuts and 0 of 12 with them, measured by nx2android on an AYN Odin 2; no load pace is a Horizon guarantee; not tried in 3decker-NX"}),
    ('0100ABF008968000', 'step four opening stadium crowd texture tracks', {'class': 'enhance', 'why': 'holds discrete crowd texture rows at the optional 60 fps cap'}),
    ('0100ABF008968000', 'scale the Pokémon appearance timeout at 60 fps', {'class': 'enhance', 'why': 'gives Dynamax the same time to finish at 60 fps as at 30'}),
    ('0100ACD0163D0000', 'task ring rule check: 3 sites', {'class': 'enhance', 'why': "a check, not a fix and no repair: the rewriter's ue3_task_ring rule makes the task ring's barriers in every module where both halves of the ring are proven (patch_nso.py ue3_ring_sites), and the profile's `rule ue3_task_ring 3` row only makes a rewrite where it changes fewer sites than main 1.0.5 has (the push and pop the cut rows listed until 2026-12-09, and a second copy's push) a [RED] line"}),
    ('0100ACD0163D0000', 'GMalloc rule check: 1 setup', {'class': 'enhance', 'why': "a check, not a fix and no repair: the rewriter's ue3_gmalloc rule cuts Unreal Engine 3's GMalloc setup in every main where it is proven (patch_nso.py ue3_gmalloc_sites) and the host's allocator runs in its object, and the profile's `rule ue3_gmalloc 1` row only makes a rewrite where it cuts none (the cut row listed until 2026-12-09) a [RED] line"}),
    ('0100B8E016F76000', '60 fps intervals and dynamic-resolution constants', _NIER),
    ('0100C9801FEE6000', "Yakuza Kiwami's interval hook: 1 but for the cutscenes' requests",   # 3DECKER-NX: peanuts-native #3524
     {'class': 'enhance', 'why': "higher frame rate in play than the console's 30: the hook asks interval 1 in play and keeps interval 2 for the sequence manager's cutscenes"}),
    ('0100CE4010AAC000', 'ThreadedStreamBuffer rule check: 8 loads', {'class': 'enhance', 'why': _TSB_CHECK + ' (8 in main 1.0.3, as in 1.0.0)'}),
    ('0100D7000C2C6000', 'ThreadedStreamBuffer rule check: 94 loads', {'class': 'enhance', 'why': _TSB_CHECK + ' (94 in main 1.2)'}),
    ('0100ECD018EBE000', 'frame step floor 2 → 1 vsync, and its frame step', {'class': 'enhance', 'why': '60 fps: the console runs it at 30'}),
    ('0100F2C0115B6000', '60 fps frame step and render scale', {'class': 'enhance', 'why': '60 fps and a render scale choice'}),
    ('0100FF500E34A000', 'party follow above 30 fps: arrive speed-cut cap', {'class': 'enhance', 'why': 'party members follow at 60 fps as they do at 30: the console runs it at 30'}),
    ('0100801011C3E000', 'DM_P5S_30HZ', {'class': 'enhance', 'why': "the player may opt into Persona 5 Strikers' original 30 Hz gameplay timing when a device cannot sustain 60 FPS; this changes only the selected profile's timing behavior"}),
]


def profile_option_rows(d):   # the ledgered rows of a profile folder's game.tsv, in order: `option` rows of a DM_ switch, and `recommend` rows of an OPTION_SETTINGS setting
    out = []
    for line in (pathlib.Path(d) / 'game.tsv').read_text(encoding='utf-8', errors='replace').splitlines():
        c = [v.strip() for v in line.split('\t')]
        if c[0] == 'option' and len(c) > 1 and c[1].startswith('DM_'): out.append(c[1])
        elif c[0] == 'recommend': out += [s for s in c[2:] if s.split('=', 1)[0] in OPTION_SETTINGS]
    return out


def binding_whats(d):   # the 'what' of each BINDING entry of a profile folder's code: patches.py read without running it, and patches.tsv's binding rows
    import ast
    d = pathlib.Path(d); out = []
    if (d / 'patches.py').is_file():
        for n in ast.parse((d / 'patches.py').read_text(encoding='utf-8', errors='replace')).body:
            if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'BINDING' for t in n.targets):
                try: out += [e.get('what') for e in ast.literal_eval(n.value)]
                except ValueError: out.append(None)   # not literal: no entry can match it
    if (d / 'patches.tsv').is_file():
        for line in (d / 'patches.tsv').read_text(encoding='utf-8', errors='replace').splitlines():
            if line.startswith('binding\t'): out += [f[5:] for f in line.split('\t')[1:] if f.startswith('what=')][:1] or [None]
    return out


def ledger_rows(root=REPO):   # ([(title ID, row, OPTION_LEDGER entry or None)], [(title ID, what, PATCH_LEDGER entry or None)]) over every profile
    opt = {(t, r): e for t, r, e in OPTION_LEDGER}; pat = {(t, w): e for t, w, e in PATCH_LEDGER}
    os_, ps = [], []
    for d in sorted(pathlib.Path(root, 'dm/games').iterdir()):
        if not (d / 'game.tsv').is_file(): continue
        os_ += [(d.name, r, opt.get((d.name, r))) for r in profile_option_rows(d)]
        ps += [(d.name, w, pat.get((d.name, w))) for w in binding_whats(d)]
    return os_, ps


def ledger_errors(root=REPO):   # what is wrong with the two ledgers: a row without an entry, an entry without its row, an entry that is not well formed
    os_, ps = ledger_rows(root); errs = []
    for table, rows, classes, kind in ((OPTION_LEDGER, os_, OPTION_CLASSES, 'option row'), (PATCH_LEDGER, ps, PATCH_CLASSES, 'BINDING entry')):
        name = 'OPTION_LEDGER' if table is OPTION_LEDGER else 'PATCH_LEDGER'
        one_of = ', '.join(classes[:-1]) + ' or ' + classes[-1]
        errs += [f'dm/games/{t}: {kind} {r!r} has no docs_patches.py {name} entry ({one_of})' for t, r, e in rows if e is None]
        have = {(t, r) for t, r, _ in rows}
        for t, r, e in table:
            if (t, r) not in have: errs.append(f'docs_patches.py {name}: dm/games/{t} has no {kind} {r!r}')
            need = {'class', 'why'} | ({'what'} if table is OPTION_LEDGER else set()) | ({'retire'} if isinstance(e, dict) and e.get('class') == 'repair' else set())
            if not isinstance(e, dict) or e.get('class') not in classes or set(e) - need - {'retire'} or not all(isinstance(e.get(k), str) and e[k] for k in need):
                errs.append(f'docs_patches.py {name}: {t} {r!r}: not {{class ({one_of}), {"what, " if table is OPTION_LEDGER else ""}why[, retire: the core work, for a repair]}} strings')
            elif e['class'] == 'compat' and 'retire' in e:
                errs.append(f"docs_patches.py {name}: {t} {r!r}: compat (the game's own defect) has no retire: no core work retires it; if some does, it is a repair")
        seen = [(t, r) for t, r, _ in table]
        errs += [f'docs_patches.py {name}: {t} {r!r} listed twice' for t, r in sorted(set(x for x in seen if seen.count(x) > 1))]
    return errs


def classify(table, *keys):   # the entry of the first row whose keys each match (equal, or a prefix of the value, or '' for any)
    for r in table:
        if all(k == '' or (v or '').startswith(k) for k, v in zip(r[:-1], keys)): return r[-1]
    return None


def rel(p): return p.relative_to(REPO).as_posix()
def link(p, line=None): return f'[{p.name}{f":{line}" if line else ""}](../../{rel(p)}{f"#L{line}" if line else ""})'
def short(bid): return f'`{bid[:8]}…`'
def lineno(text, needle): i = text.find(needle); return text.count('\n', 0, i) + 1 if i >= 0 else None


def load(path, n):
    spec = importlib.util.spec_from_file_location(f'patches_doc_{n}', path)
    if spec is None or spec.loader is None: raise ImportError(f'cannot load {path}')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def merged(paths):   # one game's patch files as one: their tables (a build is in one file per table, patch_nso.py checks it) and their BINDING, the data file's first
    import nso_match
    out = {}
    for p in paths:
        for k, v in nso_match.load_patch_file(str(p)).items():
            if k == 'BINDING': out[k] = out.get(k, []) + list(v)
            else: out[k] = {**out.get(k, {}), **v}
    return types.SimpleNamespace(**out)


def games():
    return [game.Game(d) for d in sorted((REPO / 'dm/games').iterdir()) if (d / 'game.tsv').is_file()]


def build_rows(gs):   # {build ID: [(game, display version, module)]}
    out = {}
    for g in gs:
        for b in g.builds().values():
            for mod, bid in b.items():
                if mod != 'display': out.setdefault(bid, []).append((g, b['display'], mod))
        for ver, *mods in g.values('nro_build'):   # a version's NROs (game.tsv nro_build rows), shown with that version's display version
            for mod, bid in (x.split('=', 1) for x in mods): out.setdefault(bid, []).append((g, g.builds().get(ver, {}).get('display', ver), mod))
    return out


def frame_step_sites(fn):   # (offset, reason) of each site a FRAME_STEP function writes, and whether it marks a render-scale stub
    pos, puts = [0x8000000], []
    def emit(w): pos[0] += 4
    ctx = types.SimpleNamespace(here=lambda: pos[0], emit=emit, site=lambda off, orig: None, put=lambda off, words, why: puts.append((off, why)),
                                state=0x9000000, render_scale=0, build_id=None, counter=lambda reg, off: None)
    fn(ctx)
    return sorted(puts), ctx.render_scale


def host_rows(builds):   # {build ID: [(file, line, what)]}: rows and checks of the host keyed by a main build ID
    out = {}
    tracked = subprocess.run(['git', 'ls-files', *HOST], cwd=REPO, capture_output=True, text=True, encoding='utf-8', check=True).stdout.split('\n')
    for p in sorted(REPO / f for f in set(tracked) if f):   # a set: ls-files lists a file in a merge conflict once per stage
        if p.suffix not in HOST_EXT or 'tests' in p.relative_to(REPO).parts[2:]: continue
        table = None
        for n, line in enumerate(p.read_text(encoding='utf-8', errors='replace').split('\n'), 1):
            m = re.search(r'\b(k_\w+)\s*\[\]\s*=', line)
            if m: table = m.group(1)
            if line.lstrip().startswith('}'): table = None
            for m in re.finditer(r'"([0-9a-f]{32})"', line):
                strings = re.findall(r'"([^"]*)"', line)
                what = TABLES.get(table, table) if table else 'build check'
                label = strings[1] if table == 'k_locks' and len(strings) > 1 else ''
                if label: what = f'{what}: {label}'
                e = classify(HOST_BINDING, table or '', label, m.group(1))
                if e is None: raise SystemExit(f'{rel(p)}:{n}: a build-keyed host row docs_patches.py HOST_BINDING does not classify')
                out.setdefault(m.group(1), []).append((p, n, what if m.group(1) in builds else f'{what} (a build no profile registers)', e))
    for p in sorted((REPO / 'dm/games').glob('*/game.tsv')):   # the profiles' engine frame-limit and dynamic-resolution floor rows: build-keyed data the host applies (hle_fpslock.c)
        for n, line in enumerate(p.read_text(encoding='utf-8', errors='replace').split('\n'), 1):
            c = line.split('\t')
            key = c[0]
            if not ((key == 'fps_lock' and len(c) >= 7) or (key == 'drs_floor' and len(c) >= 6)): continue
            label = c[6 if key == 'fps_lock' else 5].strip()
            what = f"{TABLES[key]}: {label}"
            e = classify(HOST_BINDING, key, label, c[1])
            if e is None: raise SystemExit(f'{rel(p)}:{n}: an {key} row docs_patches.py HOST_BINDING does not classify')
            out.setdefault(c[1], []).append((p, n, what if c[1] in builds else f'{what} (a build no profile registers)', e))
    return out


def shader_rules():   # (file, line, comment) of translator rules keyed by a shader's code hash (64-hex literals in the C# tools)
    out = []
    for p in sorted((REPO / 'dm/gfx/tools').rglob('*.cs')):
        lines = p.read_text(encoding='utf-8', errors='replace').split('\n')
        for n, line in enumerate(lines, 1):
            if not re.search(r'"[0-9A-Fa-f]{64}"', line): continue
            k = n - 1
            while k > 0 and not lines[k - 1].lstrip().startswith('//'): k -= 1
            j = k
            while j > 1 and lines[j - 2].lstrip().startswith('//'): j -= 1
            comment = ' '.join(l.strip().lstrip('/').strip() for l in lines[j - 1:k])
            c = re.split(r'(?<=[^.]\.) |: ', comment)[0] if comment else ''
            e = classify(SHADER_BINDING, c)
            if e is None: raise SystemExit(f'{rel(p)}:{n}: a translator rule docs_patches.py SHADER_BINDING does not classify')
            out.append((p, n, c, e))
    return out


def switches(gs):   # [(key, value, [games])] of every profile key set away from its default in game.py
    src = (REPO / 'dm/games/game.py').read_text(encoding='utf-8'); src = src[src.find('def header('):]; src = re.split(r'\n(?=\S)', src)[0]   # the keys the host's header takes (to the next top-level line)
    defaults = {}
    for k, d in re.findall(r'g\.(?:get|words)\(\s*[\'"](\w+)[\'"]\s*,\s*[\'"]([^\'"]*)[\'"]\s*\)', src): defaults.setdefault(k, d)
    out = {}
    for g in gs:
        for k, d in defaults.items():
            if k in NOT_SWITCHES or not g.values(k): continue
            v = ' '.join(g.values(k)[0])
            if v == d: continue
            if k == 'screen_mode' and v.split()[0] == 'default': continue   # `screen_mode default <note>`: only the sentence under the Console mode row, no change to a mode
            out.setdefault((k, v), []).append(g)
    return sorted(((k, v, gl) for (k, v), gl in out.items()), key=lambda r: (len(r[2]), r[0], r[1]))


DUP = set()
def name(g): return g.get('name', g.id) + (f' ({g.id})' if g.id in DUP else '')
def note(g): return f'[{name(g)}](../../dm/games/{g.id}/README.md)'


def version(builds, bid, owner=None):   # "1.4.3 main" from the build rows (of the owning profile first)
    rows = [r for r in builds.get(bid, []) if owner is None or r[0].id == owner.id] or builds.get(bid, [])
    return f'{rows[0][1]} `{rows[0][2]}`' if rows else 'unregistered build'


def page():
    gs = games(); names = [g.get('name', g.id) for g in gs]; DUP.update(g.id for g in gs if names.count(g.get('name', g.id)) > 1)
    gs.sort(key=lambda g: name(g).casefold()); builds = build_rows(gs); host = host_rows(builds)
    files = {}   # a game's patch files: its tables as data (patches.tsv), its code (patches.py)
    for p in sorted((REPO / 'dm/games').glob('*/patches.tsv')) + sorted((REPO / 'dm/games').glob('*/patches.py')): files.setdefault(p.parent.name, []).append(p)
    mods = {gid: merged(fs) for gid, fs in files.items()}
    sdk = load(SDK, 'sdk'); sdk_text = SDK.read_text(encoding='utf-8'); sdk_rows = SDK_DATA.read_text(encoding='utf-8')
    host_games = {}
    for bid, rows in host.items():
        for g, _, _ in builds.get(bid, []): host_games.setdefault(g.id, set()).add(bid)
    gaps = []   # (entry, where, the IDs of the games it reaches)
    def gap(e):
        x = next((t for t in gaps if same(t[0]) == same(e)), None)
        if x is None: x = (e, [], set()); gaps.append(x)
        return x
    def bound(m, where, own=False):
        es = getattr(m, 'BINDING', None)
        if not es: raise SystemExit(f'{where}: no BINDING')
        for e in es:
            err = binding_error(e, own)
            if err: raise SystemExit(f'{where}: BINDING {err}')
        return es

    summary, sections = [], []
    for g in gs:
        m = mods.get(g.id)
        if not m and g.id not in host_games: continue
        texts = [(f, f.read_text(encoding='utf-8'), repr) if f.suffix == '.py' else (f, f.read_text(encoding='utf-8'), str) for f in files[g.id]] if m else []
        cuts, obs, fs, mc, caps = (getattr(m, k, {}) for k in ('CUTS', 'OBS', 'FRAME_STEP', 'MATCH_CUTS', 'CAPABILITIES'))
        bids = list(dict.fromkeys([*cuts, *obs, *fs, *caps, *sorted(host_games.get(g.id, ()))]))
        n_fs = 0; lines = [f'### {name(g)}', '', f'{note(g)}, `{g.id}`' + ''.join(f', {link(f)}' for f in files.get(g.id, []) if m) + '.', '']
        es = list(bound(m, ' and '.join(rel(f) for f in files[g.id]), own=True)) if m else []
        for b in sorted(host_games.get(g.id, ())):
            for _, _, _, e in host.get(b, []):
                if not any(same(x) == same(e) for x in es): es.append(e)
        for e in es:
            lines.append(f'- **{arrow(e)}**, {e["purpose"]}, {status(e)}, {checked(e)}: {e["what"]}. {reason(e)}')
            if e['now'] != e['goal']:
                _, where, ids = gap(e); ids.add(g.id)
                if note(g) not in where: where.append(note(g))
        if es: lines.append('')
        for bid in bids:
            at = next(((f, lineno(text, q(bid))) for f, text, q in texts if q(bid) in text), None)   # the first row or line that names the build
            lines.append(f'- **{version(builds, bid, g)}** {short(bid)}' + (f' ({link(*at)})' if at else ''))
            for off, ob, nb, why in cuts.get(bid, []): lines.append(f'  - cut `+{off:#x}`: {why}')
            for off, gate, word, why in obs.get(bid, []): lines.append(f'  - gate {gate} at `+{off:#x}`: {why}')
            if bid in fs:
                sites, scale = frame_step_sites(fs[bid]); n_fs += len(sites)
                kind = 'frame step' if getattr(fs[bid], 'reads_state', True) else 'stub'   # step rows that never read the state page: stubs without a frame clock
                fold = len(sites) > 12   # a long list (ASTRAL CHAIN's) folds
                if fold: lines += [f'  <details><summary>{len(sites)} {kind.replace(" ", "-")} sites</summary>', '']
                for off, why in sites: lines.append(f'  - {kind} `+{off:#x}`: {why}')
                if fold: lines += ['', '  </details>', '']
                if scale: lines.append('  - render scale stub (the launcher offers DM_RENDER_SCALE)')
            if caps.get(bid): lines.append(f'  - launcher capabilities: {", ".join(caps[bid])}')
            for p, n, what, _ in host.get(bid, []): lines.append(f'  - {"profile" if p.name == "game.tsv" else "host"} {link(p, n)}: {what}')
        for module, rules in mc.items():
            for r in rules:
                fns = r.get('functions', [r]); ncut = sum(len(f['cuts']) for f in fns)
                lines.append(f'- **function-matched** (`{module}` of builds without CUTS): {r["name"]}: {len(fns)} function{"s" * (len(fns) > 1)}, {ncut} cut{"s" * (ncut > 1)}')
        sections += lines + ['']
        n_host = sum(len(host.get(b, [])) for b in bids)
        kinds = {}
        for e in es: kinds[arrow(e)] = kinds.get(arrow(e), 0) + 1
        summary.append(f'| [{name(g)}](#{slug(name(g))}) | {sum(map(len, cuts.values()))} | {sum(map(len, obs.values()))} | {n_fs} | '
                       f'{sum(len(v) for v in mc.values())} | {n_host} | {", ".join(k + (f" ×{n}" if n > 1 else "") for k, n in kinds.items())} |')

    orphans = [f'- {short(bid)}: {link(p, n)}: {what}' for bid, rows in host.items() if bid not in builds for p, n, what, _ in rows]
    sdk_bind = bound(sdk, rel(SDK_DATA))
    for e in sdk_bind:   # the games that ship the builds an entry names (by their first 8 hex digits)
        if e['now'] == e['goal']: continue
        _, where, ids = gap(e); where.append(link(SDK_DATA))
        for b in re.findall(r'\b[0-9a-f]{8}\b', e['what']): ids.update(g.id for bid, rows in builds.items() if bid.startswith(b) for g, _, mod in rows if mod == 'sdk')
    shaders = shader_rules()
    for p, n, c, e in shaders:
        if e['now'] != e['goal']: gap(e)[1].append(link(p, n))
    sw = []
    for k, v, gl in switches(gs):
        e = classify(SWITCH_BINDING, k, v)
        if e is None: raise SystemExit(f'profile key {k} {v}: a switch docs_patches.py SWITCH_BINDING does not classify')
        sw.append((k, v, gl, e))
        if e['now'] != e['goal']:
            _, where, ids = gap(e); ids.update(g.id for g in gl)
            where.append(f'`{k}`: ' + ', '.join(note(g) for g in gl))
    gaps.sort(key=payoff)
    errs = ledger_errors()
    if errs: raise SystemExit('\n'.join(errs))
    lopt, lpat = ledger_rows(); gname = {g.id: name(g) for g in gs}
    n_unreviewed = sum(e['goal'] == UNREVIEWED for e, _, _ in gaps)

    sdk_lines = []
    for bid, cuts in getattr(sdk, 'CUTS', {}).items():
        shipped = sorted({f'{name(g)} {disp}' for g, disp, mod in builds.get(bid, []) if mod == 'sdk'})
        sdk_lines.append(f'- **sdk** {short(bid)} ({link(SDK_DATA, lineno(sdk_rows, chr(9) + bid + chr(9)))}): ' + (', '.join(shipped) if shipped else 'no profile registers this build: see the comment above it'))
        for off, ob, nb, why in cuts: sdk_lines.append(f'  - cut `+{off:#x}`: {why}')
    rule_lines, comment = [], ''
    block = sdk_text[sdk_text.find("MATCH_CUTS = {'sdk'"):]
    for line in block.split('\n')[1:]:
        s = line.strip()
        if s.startswith('#'): comment = (comment + ' ' if comment else '') + s.lstrip('# ')
        elif s.startswith(('node(', 'align(')):
            rule_lines.append(f'- {"node area 1 GB → 62 MB" if s.startswith("node(") else "regions of 4 MB and more aligned to 2 MB, as SDK 20"}: {comment}'); comment = ''
        elif s.startswith(']}'): break
    n_rules = sum(len(v) for v in getattr(sdk, 'MATCH_CUTS', {}).values())
    assert len(rule_lines) == n_rules, f'sdk_patches.py MATCH_CUTS: {len(rule_lines)} commented rules of {n_rules}'

    L = ['# Game-specific patches', '',
         'Every piece of code that runs for one game and not the others: the rewriter\'s patches of a game\'s builds (`dm/games/<id>/patches.tsv` and `patches.py`, keyed by NSO build ID: '
         '[rewriter](../reference/rewriter.md)), the host\'s rows keyed by a game\'s build ID, the SDK cuts of the Nintendo SDK builds the games ship, translator rules keyed by one '
         'shader\'s code, and the profile keys that switch host behaviour. Each patch\'s reason is the one in its source; why it is needed, and what was measured, is in the game\'s note. '
         'Each patch states its binding: what it depends on now, the loosest it could depend on (its goal), its purpose and why ([Binding](#binding)); the [gaps](#gaps) are the work list. '
         'Offsets are from the module\'s start. Generated by `dm/tools/docs_patches.py` from those sources (a patch file\'s `BINDING`; the host rows\', translator rules\' and profile '
         'switches\' entries in `docs_patches.py`): change the source, then run it.', '',
         '## Binding', '',
         'A patch\'s binding is what its correctness is anchored to, from the loosest. A patch is good design when its binding is the loosest that is correct (AGENTS.md prefers general '
         'fixes); the rules are in GitHub issue #635.', '',
         '| Binding | Anchored to | Found by | Survives |', '|---|---|---|---|',
         *[f'| `{b}` | {a} | {f} | {s} |' for b, (a, f, s) in BINDINGS.items()], '',
         '- Status: **at goal** (the binding now is the goal), **gap** (it could be looser: the work list), **blocked** (a gap with the reason it cannot close yet), **kept** (a gap left '
         'open on purpose, with the decision) or **unreviewed** (a game\'s own build-bound patch whose goal nobody has judged yet, which a bring-up may leave rather than guess).',
         '- Locators fail closed: a patch that finds its place in the binary (a function fingerprint, a registered name, a string) applies only where it finds exactly one match with '
         'its assumptions checked, and changes nothing otherwise, with a red line where it was expected to match (a profile\'s own `MATCH_CUTS`, a host search) and a plain one where a '
         'module may not need it (an SDK-wide rule). That is what makes a looser binding safe on builds nobody has seen ([function-matched cuts](../reference/rewriter.md#function-matched-cuts-for-unregistered-builds)).',
         '- Evidence: **checked** (what was checked on game files, and when) or **judgement** (the goal is reasoned from the code and notes, not checked on game files).',
         f'- Purposes: {", ".join(PURPOSES)}.', '',
         '## Gaps', '',
         'Every patch bound tighter than it could be: the open gaps, then the blocked, kept and unreviewed ones; in each, those reaching the most games first (the games whose profiles '
         'register the builds it touches), then those farthest from their goal.' + (f' {n_unreviewed} patch{"es have" if n_unreviewed > 1 else " has"} no reviewed goal yet.' if n_unreviewed else ''), '',
         '| Now → goal | Patch | Purpose | Status | Evidence | Games | Where | Why |', '|---|---|---|---|---|---|---|---|',
         *[f'| {arrow(e)} | {e["what"]} | {e["purpose"]} | {status(e)} | {checked(e)} | {len(ids) or "—"} | {"; ".join(w)} | {e["why"]} |' for e, w, ids in gaps], '',
         '## Summary', '',
         '| Game | Cuts | Gates | Frame-step sites | Function-matched rules | Host rows | Binding |', '|---|---|---|---|---|---|---|',
         *summary, '',
         '## Games', '', *sections,
         '## SDK cuts', '',
         f'Cuts of Nintendo SDK `sdk` builds ({link(SDK_DATA)}, read by {link(SDK)}), applied to every game that ships the build. They fit the SDK\'s address-space layout into an iPhone\'s guest block. The '
         'games listed are those whose profile registers the build.', '',
         *[f'- **{arrow(e)}**, {e["purpose"]}, {status(e)}, {checked(e)}: {e["what"]}. {reason(e)}' for e in sdk_bind], '',
         *sdk_lines, '',
         '### SDK-wide function-matched rules', '',
         'Applied to the `sdk` of any build without CUTS, found by function fingerprint ([function-matched cuts](../reference/rewriter.md#function-matched-cuts-for-unregistered-builds)):', '',
         *rule_lines, '',
         *(['## Host rows of builds no profile registers', '', 'Dead code unless such a build is run; a candidate for removal, or for a build row in its profile.', '', *orphans, ''] if orphans else []),
         '## Translator rules keyed by a shader\'s code', '',
         *[f'- {link(p, n)}: {c} (**{arrow(e)}**, {status(e)}: {e["why"]})' for p, n, c, e in shaders], '',
         '## Profile switches', '',
         'Profile keys (`game.tsv`) whose value changes what the host does, set away from their default ([keys](../../dm/games/README.md)); the rarest first. Sizes, layouts and the '
         'controller layout are left out.', '',
         '| Key and value | Games | Binding | Why |', '|---|---|---|---|',
         *[f'| `{k} {v}` | {", ".join(note(g) for g in gl)} | {arrow(e)}, {status(e)} | {e["why"]} |' for k, v, gl, e in sw], '',
         '## Choice or repair', '',
         'Each profile row that sets a host switch for its game, and each patch of a profile\'s code, is the player\'s choice or an enhancement, or a **repair**: it works around a problem of '
         'the host, the graphics replay, the translator or the rewriter, and is debt until the core work in its last column lands (peanuts-docs/project/ARCHITECTURE.md, P2 and P3). A patch may '
         'also be **compat**: it works around the game\'s own defect, which no host work retires; its evidence does not depend on the host, and it is listed apart. From '
         '`OPTION_LEDGER` and `PATCH_LEDGER` in `docs_patches.py`; `peanuts/scripts/game_levels.py` counts them.', '',
         f'### Option rows: {sum(e["class"] == "choice" for _, _, e in lopt)} choice, {sum(e["class"] == "repair" for _, _, e in lopt)} repair', '',
         '`option` rows of a `DM_` switch, and `recommend` rows of a setting that is one (`pso_async`).', '',
         '| Game | Row | Class | What it does | Why | Retired by |', '|---|---|---|---|---|---|',
         *[f'| [{gname.get(t, t)}](../../dm/games/{t}/README.md) | `{r}` | {e["class"]} | {e["what"]} | {e["why"]} | {e.get("retire", chr(0x2014))} |' for t, r, e in lopt], '',
         f'### Profile code: {sum(e["class"] == "enhance" for _, _, e in lpat)} enhance, {sum(e["class"] == "repair" for _, _, e in lpat)} repair', '',
         '| Game | Patch | Class | Why | Retired by |', '|---|---|---|---|---|',
         *[f'| [{gname.get(t, t)}](../../dm/games/{t}/README.md) | {w} | {e["class"]} | {e["why"]} | {e.get("retire", chr(0x2014))} |' for t, w, e in lpat if e["class"] != 'compat'], '',
         f'### Profile code, the game\'s own defects: {sum(e["class"] == "compat" for _, _, e in lpat)} compat', '',
         'Patches of a defect in the game\'s own code that the console\'s scheduling or load timing makes rare and another device can lose. No host, translator or rewriter work '
         'retires them; their only open work is their binding (a build\'s offsets to a fingerprint of the game\'s function). Not repairs: they are not counted toward the repair target.', '',
         '| Game | Patch | Why (the evidence) |', '|---|---|---|',
         *[f'| [{gname.get(t, t)}](../../dm/games/{t}/README.md) | {w} | {e["why"]} |' for t, w, e in lpat if e["class"] == 'compat'], '']
    return '\n'.join(L).rstrip() + '\n'


def slug(h):
    from docs_symptoms import slug as s
    return s(h)


if __name__ == '__main__':
    text = page()
    if '--check' in sys.argv[1:]:
        if OUT.read_text(encoding='utf-8') != text: sys.exit(f'{rel(OUT)} is out of date: run dm/tools/docs_patches.py')
        print(f'{rel(OUT)} is current')
    else:
        OUT.write_text(text, encoding='utf-8', newline='\n')   # PEANUTS(upstream-candidate): LF on every host (Windows' default translation wrote CR LF, a diff of every line)
        print(f'{rel(OUT)}: {text.count("### ")} games')
