# Visual preview handoff

Open the sprint preview at http://127.0.0.1:8877/ when the sprint launcher is running. The listening challenge is the starting view. Switch between clips with the clip buttons or seek in a spectrogram. The shared playhead follows the same offset across all three recordings. Reveal shows measured signed dB values on one common scale. Reset pauses playback and restores the blind state.

The **Wildlife evidence** tab opens the recorded case and the simulated camera drill. The drill controls request fresh evidence with a shifted clock, a missing camera record, or both. The recorded case remains independent of the simulation.

- [Preview markup](index.html), [styles](style.css), and [client behavior](preview.js) need the sprint server’s listening, evidence, and asset routes.
- [Browser tests](test_preview.py) launch installed Chrome or Edge with local fixtures. Run `uv run --no-sync pytest --last-failed sprint/visual`. The Windows AppContainer may block Chromium’s crash handler. The tests passed in Chrome outside AppContainer.
- Browser automation can use `#listen-tab`, `#evidence-tab`, `#play`, `#seek`, `#reveal`, `#reset`, `#clock-shift`, and `#hide-camera`. Use a clip button’s `data-clip` attribute to select a recording.

Suggested skills for follow-up work are $tdd for behavior changes and frontend-design for layout changes.
