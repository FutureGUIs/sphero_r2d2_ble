# Changelog

## 0.5.0

Features:

- Driving. New `drive` (heading, speed, duration), `drive_path` (a list of
  points in cm) and `stop` services, a Stop Driving button and a Driving
  binary sensor. Routes put the droid in the tripod stance, take its current
  facing as heading 0, turn in place at corners and run in the background.
  They are open loop: leg times come from an adjustable speed calibration.
- Route card (`custom:sphero-r2d2-route-card`). Draw a path from the droid on
  a grid and press Drive. The card ships with the integration and is loaded
  on every dashboard automatically, with no separate resource needed. It
  shows the route length, an estimated time and an estimated position while
  driving.

- Curved routes drive as arcs: hand-drawing wobble is filtered out and the
  droid only stops to turn in place at sharp corners (60 degrees or more).
- The card's droid option is a device picker, only needed with more than one
  droid.

Drive command IDs (drive with heading, reset yaw) are documented in
`const.py` with their spherov2.py source.

## 0.4.0

Licensing:

- Rewrite the BLE layer from Sphero's published API v2 specification and the
  MIT-licensed spherov2.py. Packet framing moves to a new `protocol.py`;
  `api.py` and `const.py` are new, and `const.py` names the source of every
  protocol value. Code derived from `r2d2_ha_tiny.ino` is no longer used.
  `THIRD_PARTY_NOTICES.md` and the README are updated to match.

Fixes:

- `play_animation` and `set_stance` targeted with `entity_id` now work: the
  config entry is looked up in the entity registry instead of a state
  attribute that no entity sets.
- Service and entity actions report failures as Home Assistant errors with
  translated messages instead of unexpected exceptions.
- Bluetooth discovery now asks for confirmation instead of adding the droid
  immediately, and no longer matches other Sphero toys by service UUID.
- Manual setup validates the Bluetooth address.
- Command sequence numbers now use the full 0-254 range from the specification.
- The `play_animation` range is now 0-55 everywhere (the service schema
  allowed 56).

Changes:

- Animation select options use the spherov2.py names. Some names changed (for
  example ID 9 is now "Emote Attention"), and IDs without a documented name
  (20, 23, 28-30) are no longer listed in the select. They can still be played
  with the `play_animation` service. Automations that call `select.select_option`
  on the Animation entity with an old name need updating.
- Entities use translation keys; entity IDs are unchanged.
- Services have names and descriptions; Head Rotation uses the `°` unit.
- Runtime data lives only in `entry.runtime_data`; the coordinator is bound to
  its config entry.

## 0.3.2

- Prepare for the Home Assistant Marketplace catalog: declare the
  `media_entertainment` integration category, document Marketplace installation,
  and update the submission checklist.

## 0.3.1

- Front and Back LEDs now honour brightness: the colour and brightness are
  controlled separately in Home Assistant. Thanks @fickledestiny (#2).
- Turning on an LED with no colour set now uses white instead of staying dark.
- The chosen colour no longer drifts after dimming, and the lowest brightness
  stays visible. Setting the colour to black turns the LED off.
- Add hardware-free tests for the RGB LED lights.

## 0.3.0

- Load entities while the droid is powered off or unreachable. Attempt the initial
  connection/wake in the background and retry with bounded backoff.
- Publish BLE disconnects immediately and ignore callbacks from old connections.
- Respect intentional sleep by suspending polling and automatic reconnection.
- Detect automatic sleep from validated Sphero power notifications.
- Reconnect and wake before Play Animation, with a short wake delay.
- Add a Nearby diagnostic sensor, communication/battery timestamps, connection
  errors, and the source of the Asleep state.
- Report required handshake failures and bound GATT operations with timeouts.
- Prevent queued actions or polls from reconnecting after unload.
- Add hardware-free regression tests, HACS/Hassfest CI, and submission metadata.
- Remove tracked Python bytecode and ignore generated caches.

## 0.2.0

- Existing integration baseline with Bluetooth discovery, animations, wake/sleep,
  stance, LEDs, head positioning, and battery diagnostics.
