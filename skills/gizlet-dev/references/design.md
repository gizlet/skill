# Design and narrative

Make a brief short enough to use while building. Capture the audience, play or use context, constraints, what the first version includes, and the question the prototype should answer.

For games, describe the turn or action loop, input, feedback, consequence, end conditions, and restart. Connect theme and progression to what the player does. Plan the first playable slice around one complete loop and a meaningful choice. On a short playtest, check that the player understands the goal, sees why they succeeded or failed, and can try again.

## Variation and feel

Choose variation that creates decisions. Examples include changing room layouts, hazards scheduled in different orders, a seed-controlled draft, or a rotating challenge modifier. Keep state rules stable enough to learn. Ensure generated content remains playable using constructively valid generation or explicit reachability and placement checks. Separate cosmetic randomness from gameplay randomness where it helps replay or testing. Expose a fixed seed for reproducing game situations when randomness affects outcomes.

Give important actions visible or audible feedback and make failure readable. Use timings, screen shake, and sound to match the desired feeling and include controls appropriate to the audience. Short sessions can still offer depth through optional objectives, risk–reward decisions, or room modifiers.

## Narrative

Write one playable scene before expanding a story bible. For each scene, record the player goal, what the player sees, the character's intent and voice, available choices and prerequisites, immediate feedback, state changes, and a later consequence. For each branch, give it an ending or a meaningful point of rejoin. Check reachability and continuity against the state rules.

Use structured scene data in the game's own stack for simple dialogue. Consider [Ink](https://github.com/inkle/ink) for more branching after checking integration on the chosen target. Borrow phase structure from [BMad Game Dev Studio](https://github.com/bmad-code-org/bmad-module-game-dev-studio) and scene and voice workflows from [Knot](https://github.com/dawson-design/knot).

## Apps

Write one path from launch to the top task. Describe initial focus, how directional input and confirm/back traverse the screen, the empty and error states, and what persists. State the data source, what permissions it needs, and whether there is an offline path. Test that the intended user can finish the top task using the input available on their target device.

## Store card art

Treat a Gizlet Store card as separate layers: `color` sets the cartridge shell, `pattern` adds an optional repeating motif over it, and `icon` fills the square label window. For a new or redesigned card, consider a subtle motif drawn from the gizlet's theme. Use a plain shell if it suits the design or the user requests one. Keep the icon full-bleed without pre-rounded transparent corners because the Store clips the label window.

For a patterned card, save a seamless square PNG or WebP tile with transparency (64×64 to 1024×1024, 512×512 recommended, ≤ 1 MiB). Set it at the top level of `gizlet.toml` next to the chosen color and icon, and generate `[device].icon` (128×128 PNG) with [prepare-art.py](../scripts/prepare-art.py).

```toml
color = "#6C8CFF"
pattern = "store/pattern.png"
icon = "store/icon.png"

[device]
icon = "store/device/icon-128.png"
```

The Store repeats the same tile every 128 CSS pixels on the shell and every 256 CSS pixels in the listing header. Keep it faint and lightweight. Preview both surfaces over the chosen color and check the tile seams, title readability, and separation from the icon. See the [Store metadata specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md#fields).
