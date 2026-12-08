# Changelog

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
