# Diagnose and optimize performance

Start with the action the user wants to improve, the target device, and what must stay the same. Use existing playtest notes, profiler output, and project switches to recommend **one likely cause**. Tell the user what points to it, the cheapest test that could rule it out, and which result would justify a change.

## Establish the baseline

Pick a short sequence someone can replay, such as rotating the same model at the same zoom or opening the same menu from a fresh launch. Use the same device, release build settings, inputs, quality, and frame cap for comparisons. Repeat the baseline to estimate normal variation. For a cold-start hitch, reset to the same cold state for each trial. For sustained gameplay, use a warmed-up run of fixed duration.

Choose a metric that captures the complaint. For sustained low FPS, use frame time and translate the target to milliseconds (`1000 / target FPS`). For a hitch, record the duration of the affected frame or action. Check the configured cap and presentation waits before interpreting FPS. If the baseline already meets the target, report it and stop.

## Choose one test

| Clue in the baseline | Controlled test | Decision |
| --- | --- | --- |
| Dense models slow down while turning | Hold the camera, shader, and render scale fixed. Replay the rotation with fewer triangles. | If frame time falls beyond normal variation, try simplifying dense meshes and compare silhouettes. A flat result closes this direction. [Models Viewer measurements](https://github.com/gizlet/models-viewer/blob/17767b14695585c075f125cc479a8906ccdfee74/README.md#performance-on-the-r36s) |
| Frames are long, main-thread CPU time is short, and submission stalls at batch flushes | Hold geometry and effects fixed and vary render-batch buffer reuse. Compare whole-frame timing with detailed GPU waits disabled. | A repeatable reduction in stalls supports rotating buffers. Choose the count on this project. [Little Prince measurements](https://github.com/li3g/little-prince/blob/a3b444d1ec2d374f5f1f21eaa9cee551d36c1ec2/README.md#performance-on-the-r36s) |
| A repeatable scene slows down when a particular layer appears | Replay the same input with just the suspected layer skipped. Measure the change in whole-frame time. | Use the saving to judge whether that layer can plausibly close the gap. At 28 ms, reaching 60 FPS needs about 11.3 ms. Skipping a HUD that saves 2 ms rules it out as the sole fix. [Overeaten device test](https://github.com/gizlet/overeaten/blob/bea8ce1319792ea2590da6e0cdba0520f25b1e22/scripts/device-profile.sh) |
| Opening a screen hitches once, then runs smoothly | Time the first and second opening and count work during the spike, such as glyph rasterizations or texture uploads. | If that work coincides with the hitch, try caching it and remeasure the first opening. A lower operation count warrants a timing check on the target. [Overeaten glyph-cache results](https://github.com/gizlet/overeaten/commit/bea8ce1319792ea2590da6e0cdba0520f25b1e22) |

Select the row that fits the evidence, or design an equivalent test for the app's stack. Change one variable. For a promising result, implement the smallest relevant change and replay the original workload with diagnostic skips and intrusive timing disabled. Check the actual interaction and any visual or functional trade-off before keeping it.

## Decide when to stop

- Stop on success once the original scenario meets its target and preserves the required behavior.
- Close a hypothesis when the measured difference is within baseline variation or too small for the goal. Try another only when a specific observation points to it. Default to at most **three distinct hypotheses per request**. At the limit, report what was learned and what new evidence or changed constraint would justify more work.
- If the device, reproduction, or decisive measurement is missing, report **insufficient evidence** and give the single measurement needed to proceed. Identify the device and build behind each result.
- Report **unreachable under the stated constraints** only when a verified limit explains why, such as a required 30 FPS cap with a 60 FPS target. If progress requires a quality or behavior trade-off outside the brief, describe that choice and stop.

Finish with the scenario, target, comparable before/after numbers where available, and the decision to keep a change, discard an experiment, or stop. A diagnosis that rules out a costly change is a complete outcome.
