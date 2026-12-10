# Background audio

On Gizlet OS, an app that plays music, radio, podcasts or other audio can keep playing after the player goes home. Its FN system menu offers to go home and keep playing (「回主页，继续播放」): the app keeps running in its own process with its sound, the launcher takes the screen and shows a Now Playing button on its dock, and opening the app again from anywhere brings back the same process, where it was. The FN menu and the Now Playing page show what plays and send play, pause and the app's other commands back to it.

Use it for apps people listen to without watching. A game with background music does not need it; it should [give way](#games-and-other-audio) to the app playing in the background instead.

## Declare it

```toml
background = ["audio"]
```

- Only `kind = "app"` may have it, and `audio` is the only value. A service already runs in the background, so a service with `background`, or any other value, fails to index.
- Copy it into every package's `manifest.json` as `"background": ["audio"]`, the way the packing script copies `id` and `entry`. Gizlet OS reads the manifest, not `gizlet.toml`, and the Store fails a release whose `manifest.json` has a different `background` from `gizlet.toml`; left out counts as `[]` on either side.
- `flutter_gizlet build` writes `manifest.json` itself, and 0.3.1 and earlier leave `background` out. Package with a release that copies it, and confirm with `unzip -p dist/NAME.gzl manifest.json`.
- The gizlet's Store page shows a **Background audio** badge, and the API returns `"background": ["audio"]`. Gizlet OS releases from before background play ignore the field, and the app runs as before.
- The [project check](../scripts/check-project.py) checks the field in `gizlet.toml`, and the `manifest.json` of the packages in `dist/` against it.

## Report what plays

Declaring the field is not enough: the FN menu offers to keep playing only while the app's media session says it is playing. Create one session and keep it accurate:

1. **Actions**: the commands the app supports, from play, pause, next, previous, seek, skip-to and stop. The system offers only these.
2. **Info**: the title, optionally the artist and album, the absolute path of a PNG or JPEG cover of at most 2 MiB, and the duration in seconds: `0` for a live stream, which has no progress bar; leave it out when unknown. Text is cut to 200 bytes.
3. **List** (optional): a heading such as "Stations" or "Queue" and up to 200 items of a title and a subtitle, with the index of the one playing. The Now Playing page shows it beside the player, and skip-to plays an item.
4. **State**: playing, paused or stopped, with the position in seconds when there is one. Report every change, including after each command.
5. **Commands**: poll them every frame and act on them. Seek carries an absolute position in seconds, skip-to a list index.

End the session when the app stops playing for good. On desktops, in browsers and on Gizlet OS releases without background play, every call does nothing, so the same code runs everywhere.

### Rust · rayui

rayui 0.6.0 and later have `rayui::media`:

```rust
use rayui::media::{Action, Command, Info, Item, Session, State};

let mut media = Session::new(); // does nothing when not on Gizlet OS
media.set_actions(Action::PLAY | Action::PAUSE | Action::NEXT | Action::PREVIOUS | Action::SKIP_TO | Action::STOP);
media.set_info(&Info {
    title: "City Night Run Radio",
    artist: Some("Lofi · 24 hours"),
    art: Some(cover_path), // absolute, PNG or JPEG
    duration: Some(0.0),   // live: no progress bar; None when unknown
    ..Info::default()
});
media.set_list("Stations", stations.iter().map(|s| Item::new(&s.name, Some(s.genre.as_str()))));
media.set_current(Some(radio.index()));
media.set_state(State::Playing, None);

// Every frame (`App::tick` in a rayui app); the loop keeps running in the background.
while let Some(command) = media.poll() {
    match command {
        Command::Play => radio.play(),
        Command::Pause => radio.pause(),
        Command::Next => radio.next_station(),
        Command::Previous => radio.previous_station(),
        Command::SkipTo(index) => radio.tune(index),
        Command::Stop => radio.stop(),
        Command::Seek(_) => {}
    }
    media.set_current(Some(radio.index()));
    media.set_state(radio.state(), radio.position());
}
```

`rayui::media::available()` says whether the system is there, `other_audio_playing()` whether another app or service plays, and `music_volume()` the app's music volume, which raylib already applies.

### Flutter · flutter_gizlet

`package:flutter_gizlet/media.dart` talks to flutter-pi, which holds the connection to the system:

```dart
import 'package:flutter_gizlet/media.dart';

final media = GizletMediaSession();
await media.setActions({MediaAction.play, MediaAction.pause, MediaAction.next,
    MediaAction.previous, MediaAction.skipTo, MediaAction.stop});
await media.setInfo(const MediaInfo(
  title: 'City Night Run Radio',
  artist: 'Lofi · 24 hours',
  artPath: coverPath, // absolute, PNG or JPEG
));
await media.setList('Stations', [
  for (final s in stations) MediaItem(title: s.name, subtitle: s.genre),
]);
await media.setCurrent(radio.index);
await media.setState(MediaState.playing);

media.commands.listen((command) async {
  switch (command) {
    case MediaPlay(): await radio.play();
    case MediaPause(): await radio.pause();
    case MediaNext(): await radio.nextStation();
    case MediaPrevious(): await radio.previousStation();
    case MediaSkipTo(:final index): await radio.tune(index);
    case MediaStop(): await radio.stop();
    case MediaSeek(): break;
  }
  await media.setCurrent(radio.index);
  await media.setState(radio.state, position: radio.position);
});
```

`media.otherAudioPlaying` is a `Stream<bool>`. For the lifecycle, use Flutter's own `AppLifecycleState`.

### C, or raylib without rayui · `gizlet_app.h`

Runtime 1 ships `include/gizlet_app.h`, and its raylib exports the functions and opens the connection in `InitWindow`:

```c
#include <gizlet_app.h>

GizletMediaSetActions(GIZLET_ACTION_PLAY | GIZLET_ACTION_PAUSE | GIZLET_ACTION_NEXT |
                      GIZLET_ACTION_PREVIOUS | GIZLET_ACTION_SKIPTO | GIZLET_ACTION_STOP);
GizletMediaSetInfo(&(GizletMediaInfo){
    .title = "City Night Run Radio", .artist = "Lofi · 24 hours",
    .artPath = cover_path, .duration = 0 /* live; < 0 when unknown */ });
GizletMediaSetList("Stations", items, item_count); /* GizletMediaItem {title, subtitle} */
GizletMediaSetCurrent(station);
GizletMediaSetState(GIZLET_MEDIA_PLAYING, -1 /* no position */);

GizletMediaCommand c;
while (GizletMediaPollCommand(&c)) {
    switch (c.command) {
    case GIZLET_CMD_PLAY: radio_play(); break;
    case GIZLET_CMD_PAUSE: radio_pause(); break;
    case GIZLET_CMD_SKIPTO: radio_tune(c.index); break;
    case GIZLET_CMD_SEEK: radio_seek(c.seconds); break;
    /* ... */
    }
}
```

`GizletIsOtherAudioPlaying()` and `GizletGetMusicVolume()` complete it. A build that may also run with another raylib, on a desktop, in a browser or on an older runtime, looks each function up with `dlsym(RTLD_DEFAULT, name)` and treats a missing one as "not on Gizlet OS".

## What the framework does

Runtime 1's raylib and flutter-pi connect to the system as the window opens, whether or not the app creates a session, and handle the rest:

| Event | raylib (Runtime 1) | Flutter (flutter-pi) |
| --- | --- | --- |
| FN menu opens / closes | `IsWindowFocused()` turns false / true | `AppLifecycleState.inactive` / `resumed` |
| Goes to the background | Gives up the screen; `IsWindowHidden()` is true; `EndDrawing` presents nothing and holds the loop at about 30 Hz; no input | `hidden`: gives up the screen and stops vsync; Dart and GStreamer keep running |
| Comes back | Takes the screen back and draws the next frame | Takes the screen back; `resumed` |
| Music volume changes | Multiplies it into the app's own `SetMasterVolume` | Multiplies it into every GStreamer player (video and audioplayers) |
| Audio output changes (headphones, Bluetooth, cast) | Reopens the audio device, keeping loaded sounds and music streams | Sets each player's sink to READY and back |

So keep the main loop and its `UpdateMusicStream` calls running; nothing else is needed for the screen or the controls. An app that wants to use less memory in the background can free textures while `IsWindowHidden()` is true or the state is `hidden`, and load them again when it comes back. A player keeps playing while the FN menu is open; a game pauses its play when focus goes. Programs built on neither framework, such as RetroArch and PPSSPP, cannot go to the background.

## The rules

| What happens | Result |
| --- | --- |
| The session is not playing | The FN menu does not offer to keep playing |
| Another app goes to the background | This one gets stop and is ended: one app stays in the background at a time |
| Paused or stopped in the background for 10 minutes | Ended |
| The player closes it, or presses stop, on the Now Playing page or in the FN menu | It gets stop and is ended |
| The player opens it again, from favorites, Apps or `gizlet start` | The same process comes back; an app never runs twice |
| An app with `memory_tier = "heavy"` starts | This one is ended first |
| Another session starts playing | This one gets pause |
| Headphones are unplugged, or the Bluetooth speaker in use disconnects | The playing session gets pause, and every app gets the output change |
| The battery runs low | The playing session gets pause, then the device sleeps |
| The user changes | Ended with the user's services |
| The device is in kids mode | The FN menu never sends an app to the background |
| Memory runs out | The kernel kills the background app first |

Ended means SIGTERM, then SIGKILL after 3 seconds, as quitting with FN does, so save state on SIGTERM. While a session plays, the device does not sleep: idling, the power button and Sleep only turn the screen off, and the volume keys still work.

## Games and other audio

While another app or service plays, a game turns off its own background music and keeps its sound effects: check `rayui::media::other_audio_playing()`, `GizletIsOtherAudioPlaying()` or `media.otherAudioPlaying` before starting music, and again when it changes.

## Test it

1. Run the project check, then unzip each package's `manifest.json` and confirm `"background": ["audio"]`.
2. On the desktop, confirm the app still runs: the media calls do nothing there.
3. On a handheld with a Gizlet OS release that has background play: start playing, open the FN menu, go home and keep playing. Check that the sound continues, that Now Playing shows the title, cover and list, that pause, play, next, previous and the list work from the dock and the FN menu, and that opening the app returns to the screen it was on.
4. Pause, and confirm the FN menu no longer offers to keep playing; unplug headphones while playing, and confirm the app pauses.

Record which of these ran on the desktop and which on the device.
