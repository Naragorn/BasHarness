# BasHarness

Runs Blade & Sorcery **headless in the background** with only the mods under test, plays a
scenario inside the game and reports PASS/FAIL — nobody in the headset, nothing on the desktop,
the player's own install, mods, saves and options untouched. Used by DMCS and Heel of Achilles;
any ThunderScript mod can use it.

Linux + Proton (CachyOS), and Windows (see [Windows](#windows)). Modelled on the OBVR hand-script harness.

## Run

```sh
python3 runner/bas_harness.py --mod /path/to/ModFolder [--mod ...] scenario.txt [more.txt ...]
```

- `--mod` — a mod folder with `manifest.json` (a build output like `bin/Release/net472` works; it is
  installed under its DLL's name, which is the folder name the game saves mod options under).
- Several scenarios run **in order in the same prefix**: that is how persistence across a restart
  is tested (part 1 sets and saves, part 2 starts a new game and checks).
  **Option changes carry over to the next scenario even without `save-options`:** `Options.SetModOption`
  marks the options dirty (`Options.isDirty = true`), and when the game quits the player menu's
  `UIPlayerMenu.ManagedOnDisable` saves dirty options. So a scenario must not assume defaults unless it
  sets them itself (or it is the first one after `--fresh-prefix`). Found by the Heel of Achilles scenarios.
  **With `--fresh-prefix` every scenario starts from the mods' default options** (since 2026-12-04: the saved
  `modOptions` are taken out of `Options.opt` before each start; before that one scenario's `set-option` carried into
  the next, e.g. Throat Balls ran three scenarios without sound). A scenario that checks what the one before it saved
  (a persistence pair) says `# harness: keep-options` and keeps them.
- A log check (`expect-log`, `expect-no-log`, `await-log`) never matches the harness's own `[BasHarness] STEP` lines,
  which quote the searched text (since 2026-12-04).
- Results: `artifacts/harness/<time>/<scenario>/` — `summary.md`, the run's `Player.log`,
  screenshots, `launch.txt`, `proton.log`. Exit code 0 = all PASS, 1 = FAIL, 2 = could not run.
- `--window` shows the game in a normal window (debugging), `--fresh-prefix` starts with a new
  character, `--level`/`--level-mode` pick the level (default `Arena`/`Sandbox`).

Needs: Steam running (the game's entitlement check), `gamescope`, the Steam Linux Runtime 4 and
`proton-cachyos-slr` (override with `--slr`/`--proton`), .NET SDK 8 (`~/.dotnet` is found).
The player's game must not be running.

## How it works (each point read in the game's code, ThunderRoad 1.3.2)

| What | How | Evidence |
|---|---|---|
| No headset | `-vrmode mockhmd` — Unity's MockHMD loader ships in the game | `PlayerControl.LoadXR`; log `XR Active Loader : Mock HMD Loader` |
| No main menu | `-level Arena -levelmode Sandbox -skipintro -skipmodswarning` | `GameManager.ProcessCommandLineArgs`; log `Startup level MainMenu overriden with Arena` |
| Only the mods under test | a **mirror** of the install in `~/.local/share/bas-harness/game`: symlinks, copied executables, own `Mods` and `Logs` | The game's own `-mod` filter does not work: `ModManager.IsEnabledFolder` returns *enabled* for folders **not** in the list (and so even loads `_`-disabled mods) — seen in a run with all 33 of the player's mods loaded |
| Player's saves/options untouched | own Proton prefix `~/.local/share/bas-harness/compatdata` | Options are saved per prefix; `Options.CleanModOptions` deletes saved options of mods that are not loaded, so a run in the player's prefix would wipe their mod settings |
| Nothing on the desktop | `gamescope --backend headless` | as in OBVR |
| New character blocks on "Calibration" | the harness mod sets `calibration.calibrated = true` | `PlayerSpawner.CalibratePlayer` waits for both triggers, polling that flag |

The harness mod (`src/BasHarness.Mod`) is inert unless the runner sets `BAS_HARNESS_SCENARIO`, and it is
only ever installed into the mirror.

## Windows

```sh
python runner/bas_harness.py --mod C:\path\to\ModFolder scenario.txt
```

The same runner, the same scenarios, the same results folder. Needs Windows 10 or 11, Python 3.12+, Steam running,
the .NET SDK 8 on the PATH; the harness folder (`--home`, default `%LOCALAPPDATA%\bas-harness`) on the game's drive.
`ffmpeg` on the PATH for films (without it a film stays as raw pictures and the run says so). `--slr`, `--proton`
do nothing here. Built and first run 2026-12-02 against game 1.4.0: DMCS `step1-a-menu` PASS, 46 steps, 15 s (see the last table rows).

What Proton and gamescope do on Linux is done like this:

| What | How | Evidence |
|---|---|---|
| Only the mods under test | the mirror is made of **junctions** (folders) and **hard links** (files); executables are copied; own `Mods` and `Logs` | Creating symbolic links needs a right a normal user does not have (`WinError 1314`, measured). A hard link keeps the old content when Steam replaces the game's file, so every run compares each one (`samefile`) and links again. `install_mods` refuses to touch a `Mods` folder that leads out of the mirror. Mirror built for real: 23 folders in the player's `Mods` before and after |
| Player's saves/options untouched | the game runs with `USERPROFILE` = `<home>\profile` | `PlatformWindows.Init` (1.4.0) takes `Environment.GetFolderPath(MyDocuments)` + `My Games\BladeAndSorcery\Saves\Default`; Windows builds Documents from the process's `USERPROFILE` (registry `Personal` = `%USERPROFILE%\Documents`; measured with `SHGetFolderPath`, test `ProfileTests`). The profile needs `AppData\Local` to exist, or the LocalAppData lookup fails (0x80070003, measured) |
| Player's `Player.log` untouched | `-logFile <run folder>\Player.log` | `LocalLow` does **not** follow `USERPROFILE` (measured), so Unity's default log would be the player's. The harness mod reads `Application.consoleLogPath`, which follows `-logFile` |
| Player's window settings untouched | `HKCU\Software\Warpfrog\BladeAndSorcery` is read before the run and put back after it | Unity keeps the window's size and mode there; the run sets its own (`-screen-fullscreen 0 -screen-width -screen-height`). ThunderRoad itself uses no `PlayerPrefs` (1.4.0) |
| Nothing on the desktop | the game is started on a **desktop of its own** (`CreateDesktop`, `STARTUPINFO.lpDesktop`); `--window` starts it on yours | Test `HiddenDesktopTests`: a window of such a process is on the harness desktop and not on the user's |
| The game keeps running without focus | the harness mod sets `Application.runInBackground` when a scenario is given | Unity API; the game's own setting was not read |
| A check after every run | the player's saves, options, screenshots and `Player*.log` are compared (size, time) before and after; a change makes the run a **FAIL** | `windows_logic.with_player_files` |
| The game's texts in English | the profile's `Options.opt` is written with `"language": "English"` before every start (a seed with `"version": 10` in a new profile) | A new `Options` takes `Application.systemLanguage`; the first run failed at `display=Enabled` with "is 'Aktiviert'". A file with another version is thrown away (`Options.LoadCoroutine`); a failed run then names the language it ran in |
| The window's size (`--size`) | the harness mod sets it in `wait-level` from `BAS_HARNESS_SIZE` | Nothing given at startup lasts: `GameManager.SetResolution` sets the catalog's 1920x1080 after the command line was processed (so no `-screen-width`, no `-concommand "sr ..."`), and the quality preset overwrites the options' own size. Measured: screenshot 1920x1080 in runs 2 and 3, 1280x720 in run 4. A scenario without `wait-level` keeps 1920x1080 |
| **Measured in the first runs** | Unity renders on the desktop that is not shown (screenshot of the Arena); Steam accepts the game from the mirror; the player's `Player.log` and `Options.opt` have the same MD5 before and after four runs; the registry values are as before | DMCS `artifacts/harness/20261202-173950` |
| **Not verified yet** | films (`ffmpeg` is not installed on this machine), sound (it plays on the default device) | Scenarios with NPCs and fights ran the same day, while SteamVR was running: DMCS disarm, parry and critical, Achilles crawl (11 of 12 pass; DMCS `step3c-twist-disarm` fails 4 of 4: the player's blade touches the NPC's during the approach, not seen on Linux with game 1.3.2, cause not found) |

Tests: `python -m unittest discover -s runner` (the Windows host tests run on Windows only).

## Scenario language

One step per line, `#` comments, `"quotes"` for spaces. The game runs the steps in order and stops at
the first FAIL; the game quits by itself at the end.

| Step | Does |
|---|---|
| `wait-level [seconds]` | wait for the player's creature in the level (default 180 s) |
| `wait <seconds>` | wait |
| `mark` | later `expect-log`/`expect-no-log` only look at log lines after this point |
| `expect-log <text>` | text appears in Player.log since the mark (within 10 s) |
| `await-log <seconds> <text>` | as `expect-log`, waiting up to that many seconds (for events a real NPC brings at its own pace) |
| `expect-no-log <text>` | text did not appear since the mark |
| `option-exists <mod> <name> [category= display= type= save= interaction= tooltip=]` | a ModOption with these properties; `display` is the title the mods page shows (localised); `tooltip` matches a part |
| `set-option <mod> <name> <value>` | apply a value (by value or menu title), the same call the mods page makes |
| `press <mod> <name>` | press a button option (next value, wrapping, like the mods page) |
| `expect-option <mod> <name> <value>` | the menu value **and** the member it drives hold `<value>` (value text, number or menu title; an enum member is compared by its number, so enum values with own menu titles work) |
| `save-options` | save options the way closing the player menu does |
| `screenshot <name> [of=npc] [distance=2.5] [height=1.2] [angle=0]` | PNG of the game view into the run folder. With `of=npc`: a picture of the spawned NPC from a temporary camera `distance` m from its root part, `height` m above it, `angle` degrees clockwise around it from the player's side, looking at it (the game view follows the player's head and often misses an NPC lying at its feet) |
| `quit` | end here |
| `spawn-npc <creatureId> [distance=2] [angle=0] [facing=0] [brain=<id>] [container=<id>]` | spawn an NPC the way the book's spawner does (`container` replaces its loadout, e.g. `CivilianMeleeSword` = only a sword; the default `CivilianMelee` is random and may add a shield, mace or axe), `distance` m from the player, `angle` degrees clockwise from where the player faces, turned `facing` degrees clockwise away from looking at the player (180 = back to the player); waits until loaded; fails if a requested brain did not load. `brain=HumanDummy` stands still and still staggers (has `BrainModuleHitReaction`) |
| `run <0..1>` | keep the player moving forward through the game's own locomotion (`Locomotion.MoveWeighted`, the gamepad's call); the number is the run share, 0 = walk (2.8 m/s in the Arena), 1 = full sprint (6.0 m/s) |
| `stop-run` | stop moving |
| `player-grab <ItemId> [hand=right]` | spawn an item and put it into the player's hand (`RagdollHand.Grab`, teleported). `hand=both`: the right hand grabs it, then the left hand grabs it too at its own main handle (for a long grip the same handle); fails unless the game then counts it as held with both hands (`Item.IsTwoHanded`). A handle without length lets go of the first hand (`Handle.OnGrab`), so a one-handed weapon fails |
| `player-parry [offset=0] [swing=0] [on=blade]` | raise the game's block event (`EventManager.InvokeCreatureAttackParried`, as `BrainModuleMelee` does when an NPC swing hits a held weapon) for the NPC's attacking weapon (the hand of its running attack, else the right) against the player's right-hand item; contact at the middle between the NPC's grip and blade tip, `offset` m along the blade; no physics. The collision names the touching colliders as the game's would: the NPC's blade (a collider of a slash damager) and the player's blade, or with `on=handle` a collider of the player's weapon outside its blade (handle, guard, pommel). `swing` (m/s): first the right controller sweeps sideways, to the player's right, at that speed for 0.12 s, the event comes at the end of the sweep, then the controller glides back (for a mod that reads how fast the hand moved into the parry) |
| `player-push <metres> <seconds> [back=true]` | the player's right controller (the `PlayerHand` pose the hand follows, `SetTracking(false)`) moves `metres` towards the spawned NPC and stays for `seconds`, then goes back and tracks again (`back=false`: stays); reports how far the controller led the hand towards the NPC, min / mean / max: `PlayerHand.grip` vs the held handle (a physics body), or `RagdollHand.grip` when the hand is empty. Read from a coroutine, `RagdollHand.grip` sat up to 0.6 m off the held sword (2026-11-18), so the handle is used |
| `player-grab-npc <RagdollPart.Type> [section=Full] [hand=right]` | the player's hand grabs the first handle (`HandleRagdoll`) of that part of the spawned NPC (`RagdollHand.Grab(handle, true)`), as a real grab of a wrist or arm: the ragdoll counts as grabbed and, for an arm or hand, the NPC's arm IK follows the player's grip (`HandleRagdoll.OnGrab`). First the controller reaches for the handle (0.5 s) and waits 0.3 s, so the grab does not snap across the gap; it then stays there, tracking off. Fails when the handle is beyond the arm's reach from the shoulders (the game would drop the grab at once) |
| `player-slam <right,up,forward> [speed=6] [hold=0.4] [back=true] [hand=right]` | the player's controller (`PlayerHand`, tracking off) moves in a straight line by that many metres along the player's own right, up and forward at `speed` m/s, so what the hand holds is swung into what lies on that path; stays there `hold` s (the hand, a physics body pulled towards the controller, catches up), then glides back over 0.8 s (`back=false`: stays). Tracking comes back on unless the hand holds an NPC (`player-grab-npc` parks it; `player-release` lets go and tracks again). Real physics: the game's own collision events fire if the held body meets something. Logs a trace per frame (`player-slam (s: ...)` in Player.log): heights of controller, hand and held body, how far the held body has come along the move (an NPC's arm follows the controller only partly), its speed along the move, and the grip's distance from the shoulders (what `PlayerHand` compares with the arm's reach). Also logs, before and after, how the game ties the held body to the controller (`player-slam grip`: grip type, grounded, both grip joints' drives, the held body's mass) and, when the hand holds an NPC's arm, whether that NPC's hand and forearm raise the game's collision events (`CollisionHandler.active`; a standing NPC's hand does not) and every raw physics contact of its hand, forearm and held weapon during the slam (`player-slam contacts`, Unity's `OnCollisionEnter` before any game filter). Reports how far the hand came down; fails when the hand let go of a held NPC during the move. The game raises no collision event for a ragdoll part that meets the world slower than `Ragdoll.collisionMinVelocity` (2 m/s) |
| `place-block <right,up,forward> [size=0.3] [from=held\|npc-hand]` | a static box (a `BoxCollider`, no `Rigidbody`, no `ColliderGroup`: the world to the game's collision code) of that edge length, centred that many metres from what the player's right hand holds (else the right controller; `from=npc-hand`: from the point under the centre of the NPC hand whose arm the player holds, at that hand's lowest point) along the player's own right, up and forward, on the ground's layer and with its physics material (the first static collider a ray down from the player meets; the game raises no collision event for a collider whose physics material it does not know). Something solid to slam a held hand onto. Fails, and names each body with its place, when the box would sit inside a body that is not static world (a creature part, an item): the physics would fling it out at once, and a held NPC arm with it (2026-11-23, that is how the first slam runs lost the grab). Drawn magenta (no material) |
| `player-stab <RagdollPart.Type> [section=Full] [speed=2] [depth=0.15] [from=0.3] [step=true]` | a stab with what the player's right hand holds: `step=true` first moves the player (`Player.Teleport`) to 0.45 m beside that part of the spawned NPC, facing it, as a player walks up to an enemy on the ground; the right controller (`PlayerHand`, tracking off) then turns the held blade so it points from the player's chest (head minus 0.35 m) at the part, brings its tip `from` m short of it (0.6 s, then 0.6 s for the hand to catch up) and thrusts along the blade through the part to `depth` m past it at `speed` m/s; holds 0.3 s, back over 0.8 s. Real physics: the game's own collision, penetration and hit events decide what the thrust does. Reports the angle from straight down and how close the tip came to the part (2026-11-23: a `SwordShortCommon` into a downed `HumanMale` torso, tip 0.06 m from the part's centre, pierced it) |
| `player-eyes` | moves the mock headset to the player creature's own eye height, where a calibrated player's head is: the harness marks the calibration done without measuring anyone, and the mock headset sits 0.16 m above the creature's eyes (measured 2026-11-23: head 1.75 m, eyes 1.59 m above the feet). Shifts the game's own height offset (`Player.heightOffset`, the console's `setheightoffset`); the head glides there over about 0.5 s. Matters for what the game measures from the head, among it `PlayerHand`'s reach check: the game's shoulder centre is the head itself (`Morphology.armsToEyesHeight` stays 0) |
| `player-release [hand=right]` | the player's hand lets go of what it holds (`RagdollHand.TryRelease`); after `player-grab-npc` the controller tracks the headset again |
| `player-strike-weapon [twist=0] [seconds=0.2] [approach=0.6] [settle=0.7] [depth=0.15] [phase=all]` | the player's right controller brings the held blade's middle beside the spawned NPC's held blade (0.35 m out, away from its body; in `approach` s, then `settle` s for the hand to catch up), then strikes through it (to `depth` m past it, on the body's side) in `seconds`, rolling around the blade's long axis at `twist` °/s; then back over 0.5 s. `phase=ready` stops beside the blade and waits; a later `phase=strike` strikes from there, so a stagger can come in between. Real physics: the game's own collision events fire if the blades meet |
| `record-start <name> [fps=60] [width=640] [height=360] [views=side,first] [distance=2.5] [rise=1.2] [angle=0] [audio=false]` | films until `record-stop`, at a fixed frame rate in real time (a game frame that comes too late repeats the picture before it; the count is reported). Views: `side` (3 m beside the line between player and NPC, 1.2 m up, both in view; drawn with the URP renderer that also draws the player's head, which the game hides from the headset), `first` (from the player's eyes, looking at the right hand; the mock headset itself only looks straight ahead), `npc` (around the NPC's root part as `screenshot of=npc`: `distance`, `rise` m up, `angle` from the player's side), `hand` (close-up of the player's right hand and blade from above the side, for wrist gestures). The runner turns each film into `<name>-<view>.mp4`, `<name>.mp4` (views side by side), `<name>-slow.mp4` (4× slower) and both as GIF, then deletes the raw frames (640×360 is 0.9 MB per frame and view). GIFs: 12 fps, at most 640 px wide; the slow GIF only for films up to 6 s. `audio=true`: the game's sound comes along, the mix the active `AudioListener` hears (every source and mixer group; taken in `OnAudioFilterRead` on the listener's object, passed on untouched) from the film's first moment to `record-stop`, on the film's clock: when the game's mixer stalls and hands over less sound than the time that passed, the stretch is filled with silence and the `record-stop` step names those gaps; the runner writes `<name>.wav` and puts it into the real-pace MP4s (the slow MP4 and the GIFs stay silent). No active listener: the step says so and the film stays silent |
| `record-stop` | ends the film started by `record-start` |
| `frame-rate <fps>` | caps the game's frame rate for the rest of the run with the harness's own frame limiter (it waits at the end of each frame; `Application.targetFrameRate` did nothing, as with XR on the XR runtime paces the frames), then measures the frame rate over 1 s and fails when it is more than 15 % above the cap. Headless the game runs at 330–500 fps, and some game code is frame-rate dependent (measured by the Achilles session: an NPC turn of 172° → 22° takes 0.08 s uncapped and 0.17 s at 90 fps); `frame-rate 90` gives headset pace |
| `player-invincible <true\|false>` | the game's own `Player.invincibility` (console command `invincibility`): a long fight against a real NPC does not kill the player |
| `npc-tk-throw [speed=8]` | stands in for a telekinesis throw of the spawned NPC by the player's right hand: destabilizes it, flings every part at `speed` m/s away from the player and slightly up, then raises the game's own `SpellTelekinesis.onTelekinesisUngrabEvent` (thrown = true) through reflection; a real grab and swing need the headset |
| `player-cast <Fire\|Lightning\|Gravity> [speed=] [hand=left\|right]` | loads the spell on the player's hand (`SpellCaster.LoadSpell`) and casts it at the spawned NPC through the game's spell code: Fire throws an unguided fireball (`ThrowProjectile`, speed default 15 m/s), Lightning strikes the NPC's chest with one bolt (`SpellCastLightning.Hit` + `PlayBolt`), Gravity pushes towards it at full charge (`SpellCastGravity.Throw`, speed default 8) |
| `player-skill <id> <true\|false>` | gives the player a skill from the catalog or takes it away, as buying and refunding at the skill tree do (`Creature.TryAddSkill` / `TryRemoveSkill`; the game then loads or unloads it); fails when the id is not in the catalog |
| `turn-player <degrees>` | turn the player on the spot (`Player.Teleport`), e.g. 180 to run back instead of into a wall |
| `expect-player-speed <min> [max]` | `Locomotion.horizontalSpeed` (m/s) is in range within 5 s |
| `hit-npc <RagdollPart.Type> [section=Full] [at=0,0,0] [velocity=5] [damage=1] [push=-1] [type=Blunt] [by=hand] [item=DaggerCommon] [dead=false] [swing=3] [penetration=None]` | `section` (Full, Lower, Mid, Upper): which part of that type (`Ragdoll.GetPart(type, section)`, e.g. `Torso section=Lower`). `at=right,up,forward`: the contact point is the part's position moved that many metres along the NPC's own right, up and forward (e.g. `Neck at=0,0.05,0.05` for the front of the throat); the hit comes from the player's hand towards that point, taken after the swing (a moving NPC is hit where the part is then). `swing` (by=hand only): the right controller's pose (`PlayerHand`, tracking off via `SetTracking(false)`) moves forward at that m/s for 0.12 s before the hit and back after it, so a mod reading the real hand's speed sees a punch; `swing=0` = a hand that was only run into.  a hit on that part of the spawned NPC through `Creature.Damage` (raises `onCreatureHit` OnStart/OnEnd); no physics contact. `by`: `hand` = the player's right hand (punch), `held` = a spawned `item` grabbed by that hand (`RagdollHand.Grab`), `thrown` = a spawned `item` nobody holds with `Item.lastHandler` = the player's hand, `spell` = `CollisionInstance.casterHand` = the hand's caster, `foot` = the player's right foot ragdoll part with its own damager (a kick); `penetration` = `DamageStruct.Penetration` (None, Hit, Skewer, Pressure): how far the blade went in (the game gives a biting slash one too); `dead=true` also hits an NPC that is already killed (e.g. still in its dying animation); spawned items are despawned after the hit. `type` = `DamageType` (Unknown, Pierce, Slash, Blunt, Energy, Fire, Lightning, UnBlockable). `push` = `DamageStruct.pushLevel`: the default -1 makes the game's own hit reaction skip its push, so a stagger afterwards came from the mod under test |
| `npc-grab <ItemId> [hand=right]` | spawn an item and put it into the NPC's hand (`RagdollHand.Grab`, teleported to the hand). Passes if the grab happened, even when a mod releases it again by the next frame (the detail says so); check the result with `expect-npc holding` |
| `npc-attack <WindUp\|Attack\|FollowThrough\|End\|Cancel>` | raise the game's attack event (`EventManager.InvokeCreatureAttack`, melee) from the spawned NPC at the player, as `BrainModuleMelee` does at each stage. Only the event: the NPC does not swing, nothing hits |
| `player-grab-dropped [hand=right]` | the player's hand grabs the item the last `npc-grab` gave the NPC (`RagdollHand.Grab`, teleported to the hand); fails while the NPC still holds it |
| `expect-npc <stagger\|state\|staggered\|holding\|brain> <value> [within=2]` | the NPC's `Brain.currentStagger` (None/LightAndMedium/Full), `Creature.state` (Alive/Destabilized/Dead), staggered (True/False: stagger not None or destabilized), holding (True/False: a hand holds an item), brain (loaded brain id) or tree (True/False: the brain runs its behaviour tree, `updateTree`; `HumanDummy` runs none) reaches the value within the time |

`<mod>` is the mod's folder name or manifest name.

## What it does not cover (yet)

- **Looking at the menu itself**: the checks read the same data the mods page renders from, but nobody
  opens the book; whether it *looks* right is still a headset check.
- **Controller input / physical combat**: no hands are moved. The combat steps drive the game directly
  (locomotion call, `Creature.Damage`); a real arm-swing sprint, a real weapon contact and how it feels stay
  headset checks.

## Development

```sh
dotnet test                                   # scenario parser, value matching, report format
python3 -m unittest discover -s runner        # runner logic
dotnet format --verify-no-changes
```
