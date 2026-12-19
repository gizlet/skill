# Project decision tree

Use this tree for a new or substantially redesigned Gizlet. Treat each answer as an optional input. Skip any node already answered and apply the user's constraints before suggesting defaults. Ask one short round of up to three questions at a time. Keep choices playful when the user wants inspiration and accept free-form answers. If the user asks you to decide, select a coherent direction and state the assumptions.

A request may name no idea at all, such as "help me develop an app and publish it to the Gizlet Store". Treat that as the start of an interview, not as a missing input: open with your first round of questions. Do not create a repository, write code, or publish until the user has confirmed the goal described in [The goal for review](#the-goal-for-review).

```mermaid
flowchart TD
    Start["Identify the requested outcome"] --> Route{"What does the user need?"}
    Route -->|Upgrade an existing repo| Upgrade["Inspect repo and follow migration guide"]
    Route -->|Port a game or migrate from PortMaster| Port["Follow the porting guide (native launcher or direct engine runner)"]
    Route -->|Publish an existing project| Publish["Find or ask the release route, then check the package"]
    Route -->|New idea or design change| Audience["Who will use it, when, and for how long?"]
    Audience --> Kind{"What should they be able to do?"}
    Kind -->|Unsure| Ideas["Pitch 3 feasible game or app ideas"]
    Ideas -->|User picks or delegates| Kind
    Kind -->|Game| Game["Ask about feeling, interests and favorite decisions"]
    Game --> Loop["Choose the core action, variation and one playable slice"]
    Kind -->|App| App["Ask about top task, content source and offline needs"]
    App --> Flow["Choose a short controller flow and data source"]
    Loop --> Goal["Write the goal: what, for whom, scope, target, acceptance checks, publication"]
    Flow --> Goal
    Goal --> Review{"Does the user confirm?"}
    Review -->|Changes requested| Goal
    Review -->|Design only| Draft["Deliver the design or scene"]
    Review -->|Build confirmed| Project["Reuse the matching project repo or initialize a new one with its initial commit"]
    Project --> Build["Refine in focused commits: implement, run, test and package"]
    Build -->|Publish requested| Publish
    Publish --> Verify["Verify the exact release and return the install link"]
```

When porting an existing game or migrating a PortMaster package, skip the new-idea interview and follow the [porting guide](porting.md) (do not use the frozen legacy `io.gizlet.runtime-pm` runtime or `platform = "portmaster"` for new ports).

## Shared questions

Find out who it is for, what they enjoy or need, and the situation where they will use it. A child, a partner, a friend, the requester, and a broad audience are all useful answers. Ask for an approximate age range only if it changes reading level, controls, or content. Ask for favorite themes or routines when they would change the experience. Apply preferences the user actually describes.

Use the target device the user provides. When the user wants a Gizlet handheld release and leaves the device open, target every Gizlet OS handheld ([gizlet.io/install](https://gizlet.io/install)) with one package. Record useful answers in the brief using non-identifying details and avoid asking for personal details unrelated to design.

## The goal for review

After the questions, and before any work, write the goal as one short message the user can read in a minute, and ask them to confirm it. Cover:

- **What:** the game or app in one or two sentences, with its one signature mechanic or top task.
- **For whom and when:** the audience and the situation where it is used, with a session length for games.
- **Scope:** the smallest playable or usable slice to build first, and what is left out.
- **Target:** the device, stack and input, such as Gizlet OS handhelds with the D-pad, A and B (the layout adapts to every screen size and shape), and the stack the [development guide](development.md) recommends for it.
- **Acceptance checks:** how you will know it works, split into what you can check on the desktop, in CI and in the Store, and what needs a real handheld.
- **Publication:** Gizlet OS handheld package (required) and [browser play](distribution.md#play-in-the-gizletio-player) in the gizlet.io player (recommended by default for apps, so people can try it on desktop or browser before installing); native macOS and Windows packages ([platform guide](desktop-packages.md)) are optional, as are GitHub Pages and standalone desktop installers. First ask the release route with the two one-sentence options and the recommendation in [Ask the user](release.md#ask-the-user): from this computer with only a Gizlet account, or with GitHub. Then identify the Store languages, whether the user wants any optional macOS or Windows packages, and for the GitHub route the GitHub owner, repository name and visibility (plus GitHub Pages or standalone installers if requested); for the local route, the hosted gizlet's slug.
- **Assumptions:** every choice you made for the user because they said "you decide".

Wait for an answer. Treat only a clear approval as confirmation. When the user asks for changes, revise the goal and show it again. Once they confirm, work to the goal without asking again, and ask only when a new fact would change it: tell the user what changed and get a new confirmation before going on. Keep the confirmed goal in the repository's `README.md` or `AGENTS.md`, so later sessions know what was agreed.

## Game route

Use a small taste quiz when the brief leaves the experience open. Sample questions include “Should this feel cozy, frantic, mysterious, or funny?”, “What would the player rather get good at, planning routes, timing moves, or exploring?”, and “What hobby or setting would make them smile?”. Ask about challenge, reading load, or play-session length if the answers would affect the design.

Translate at least two meaningful answers into named design choices. For an underspecified request, offer two or three concepts with different core decisions and recommend one. For an explicit genre, keep the recognizable core and propose one signature mechanic, one form of variation, and one progression goal. Carry the chosen game to the [design guide](design.md).

For example, someone asks for Snake for their partner, who likes gardening and calm, short games. Keep steering a growing trail. Try a garden courier that chooses which seed to deliver, seasonal rules that change safe routes, and a seeded daily layout. For a child who likes space and enjoys quick retries, the same genre could use short rescue rooms, large direction cues, and rotating entry patterns. Build original characters, art, and levels.

## App route

Ask what the recipient opens the app to do most often, where the data comes from, and whether offline use matters. Pick a single first flow and decide how to handle empty data and connection failure.

- **Music player** — distinguish local library playback from an account or streaming integration. A gift for someone who listens on the train could open directly to downloaded favorites and remember playback position. Test the first useful playback flow with authorized content.
- **Feishu companion** — ask which action matters first, such as reading upcoming meetings or checking tasks. Use documented APIs and permissions and start with test data or the narrow access the flow requires. Keep account tokens out of the repository.

For other apps, use the same audience → top task → data source questions. If the user only wants ideas, stop after offering feasible directions. For a build, take the chosen scope into [development](development.md).
