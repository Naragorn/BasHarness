# BasHarness - state-change audit

## State-change audit (2026-11-28)

Audit against the rule set "State changes without glitches or side effects": every state change happens exactly as specified; an explicit state machine instead of scattered flags; prepare, then show; clean starts and ends; robust against repeats and interruptions; every side effect (global state, time, cameras, audio, physics, event listeners, components added to game objects) set and fully given back; checked by a per-frame log or a frame-wise test. The rule file `D:\Modding\claude-md-state-changes.md` was not found on disk, so the audit used the rule summary given with the task. Code read only: nothing built, run or changed. `README.md`, `ScenarioParser.cs` and `HarnessRunner.cs` had uncommitted changes, so this file is new instead of a README section; line numbers of `HarnessRunner.cs` are from that working copy.

The harness is a test tool that quits the game at the end, so most side effects end with the process. The findings are about what goes wrong inside a run, and about evidence the mods rely on.

Labels: **read** = seen in the code; **derived** = follows from code that was read; **guessed** = not backed by code or a run.

1. **A failed step while filming loses the film.**
   Transition: step fails (or `quit`) between `record-start` and `record-stop` -> result line -> `Quit()`. Rule: every started effect gets a clean end on every path.
   What happens: `Run` breaks out of the loop and quits without stopping the recorder. `Recorder.Stop` never runs: no `AsyncGPUReadback.WaitAllRequests`, the `.rgba` files are not flushed or closed, and no `<name>.film.json` is written. The runner only turns films with a sidecar into MP4 (`make_films`), so the run that failed, often the one the film was for, has no film.
   Evidence: `src/BasHarness.Mod/HarnessRunner.cs:98-119` (read); `src/BasHarness.Mod/Recorder.cs:119-150` (read); `runner/bas_harness.py:205-219` (read); the lost film (derived).
   Fix: before the result line, stop an open recorder (`_recorder?.Stop()`) on every exit path of `Run`.

2. **An exception in a step leaves the run hanging until the runner's timeout.**
   Transition: any step throws inside its coroutine. Rule: interrupts end in a defined state.
   What happens: `Run` and `Execute` have no try/catch around a step; an exception inside a nested coroutine ends `Run` in Unity, so no step line, no result line, no `Quit()`. The game runs on until `--timeout` (300 s by default) and a film in progress is lost as in 1.
   Evidence: `src/BasHarness.Mod/HarnessRunner.cs:98-115`, `:128` ff. (read); `runner/bas_harness.py:185`, `:230` (read); how Unity reports it (guessed: logged, coroutine stopped).
   Fix: drive the step's enumerator by hand inside try/catch (a coroutine cannot `yield` inside try/catch), fail the step with the exception text, then stop the recorder and quit.

3. **`player-slam` leaves its contact loggers on the NPC when it fails half-way.**
   Transition: `player-slam` adds `ContactLog` components to the NPC hand, forearm and weapon, then removes them at the end. Rule: listeners/components added are always removed.
   What happens: removal is only on the normal path after the hold; an exception in the move loop (for example a null hand in `HeldY`) leaves them on and appending to a dead `StringBuilder` for the rest of the run. Same for the `OnUnGrabEvent` handler in `player-grab-npc` across its two frames.
   Evidence: `src/BasHarness.Mod/HarnessRunner.Grab.cs:157`, `:165-190`, `:467-492`; `:100-105` (read).
   Fix: remove them in the same place that catches step exceptions (see 2).

4. **Filming changes the run it films.**
   Rule: verification must not change the behaviour it shows; say so where it does.
   What happens: each film view is an extra enabled `Camera` that renders every frame into its texture, not only on the frames that are written (`fps` only decides which are read back). With two views the game renders up to three times a frame, so frame times, and with them anything frame-paced (hand catch-up, slam speeds, AI timing), differ between a filmed and an unfilmed run of the same scenario.
   Evidence: `src/BasHarness.Mod/Recorder.cs:64-79`, `:91-115` (read: cameras created enabled, never disabled between captures); the size of the effect (guessed, not measured).
   Fix: keep the cameras disabled and call `Camera.Render()` only for a due slot; and log the frame rate with and without filming once so the difference is a number.

What holds up (read): `record-start` refuses a second film and `record-stop` refuses when none runs (`HarnessRunner.cs`, `RecordStart`/`RecordStop`); the frame limiter is one static coroutine started once and switched by its cap; the screenshot camera is destroyed in a `finally` (`HarnessRunner.cs:1743-1775`).

### Not verified

- Nothing was built, run, or checked in the game. All findings come from reading the code.
- Not checked: how much the film cameras cost per frame (finding 4); whether any current scenario has failed while filming; how Unity ends `Run` when a nested coroutine throws (finding 2).
- The harness has unit tests for its pure parts (`tests/BasHarness.Tests`, `runner/test_harness_logic.py`), none for the failure paths of `Run` (stop the film, quit) because that loop sits in the game-side class. Moving the step loop's exit decisions into a pure unit would make them testable.
