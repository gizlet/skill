# Project decision tree

Use this tree for a new or substantially redesigned Gizlet. Treat each answer as an optional input. Skip any node already answered and apply the user's constraints before suggesting defaults. Ask one short round of up to three questions at a time. Keep choices playful when the user wants inspiration and accept free-form answers. If the user asks you to decide, select a coherent direction and state the assumptions.

```mermaid
flowchart TD
    Start["Identify the requested outcome"] --> Route{"What does the user need?"}
    Route -->|Upgrade an existing repo| Upgrade["Inspect repo and follow migration guide"]
    Route -->|Publish an existing project| Publish["Check package and GitHub access"]
    Route -->|New idea or design change| Audience["Who will use it, when, and for how long?"]
    Audience --> Kind{"What should they be able to do?"}
    Kind -->|Unsure| Ideas["Pitch 3 feasible game or app ideas"]
    Ideas -->|User picks or delegates| Kind
    Kind -->|Game| Game["Ask about feeling, interests and favorite decisions"]
    Game --> Loop["Choose the core action, variation and one playable slice"]
    Kind -->|App| App["Ask about top task, content source and offline needs"]
    App --> Flow["Choose a short controller flow and data source"]
    Loop --> Scope["Agree on scope, target and acceptance checks"]
    Flow --> Scope
    Scope -->|Design only| Draft["Deliver the design or scene"]
    Scope -->|Build| Project["Reuse the matching project repo or initialize a new one with its initial commit"]
    Project --> Build["Refine in focused commits: implement, run, test and package"]
    Build -->|Publish requested| Publish
    Publish --> Verify["Verify the exact release and return the install link"]
```

## Shared questions

Find out who it is for, what they enjoy or need, and the situation where they will use it. A child, a partner, a friend, the requester, and a broad audience are all useful answers. Ask for an approximate age range only if it changes reading level, controls, or content. Ask for favorite themes or routines when they would change the experience. Apply preferences the user actually describes.

Use the target device the user provides. Default to the R36S when the user wants a Gizlet handheld release and leaves the device open. Record useful answers in the brief using non-identifying details and avoid asking for personal details unrelated to design.

## Game route

Use a small taste quiz when the brief leaves the experience open. Sample questions include “Should this feel cozy, frantic, mysterious, or funny?”, “What would the player rather get good at, planning routes, timing moves, or exploring?”, and “What hobby or setting would make them smile?”. Ask about challenge, reading load, or play-session length if the answers would affect the design.

Translate at least two meaningful answers into named design choices. For an underspecified request, offer two or three concepts with different core decisions and recommend one. For an explicit genre, keep the recognizable core and propose one signature mechanic, one form of variation, and one progression goal. Carry the chosen game to the [design guide](design.md).

For example, someone asks for Snake for their partner, who likes gardening and calm, short games. Keep steering a growing trail. Try a garden courier that chooses which seed to deliver, seasonal rules that change safe routes, and a seeded daily layout. For a child who likes space and enjoys quick retries, the same genre could use short rescue rooms, large direction cues, and rotating entry patterns. Build original characters, art, and levels.

## App route

Ask what the recipient opens the app to do most often, where the data comes from, and whether offline use matters. Pick a single first flow and decide how to handle empty data and connection failure.

- **Music player** — distinguish local library playback from an account or streaming integration. A gift for someone who listens on the train could open directly to downloaded favorites and remember playback position. Test the first useful playback flow with authorized content.
- **Feishu companion** — ask which action matters first, such as reading upcoming meetings or checking tasks. Use documented APIs and permissions and start with test data or the narrow access the flow requires. Keep account tokens out of the repository.

For other apps, use the same audience → top task → data source questions. If the user only wants ideas, stop after offering feasible directions. For a build, take the chosen scope into [development](development.md).
