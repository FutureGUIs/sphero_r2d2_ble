# Licensing and third-party notices

This integration is licensed under the MIT License (see `LICENSE`).

## Protocol sources

The BLE code in `custom_components/sphero_r2d2_ble/` (`protocol.py`, `api.py`
and `const.py`) was written for this project from the following sources.
`const.py` tags each group of values with the source it came from.

- **Sphero API v2 "General API" specification** (sdk.sphero.com, archived at
  https://web.archive.org/web/20231001145625/https://sdk.sphero.com/docs/api_spec/general_api/).
  Packet structure, flags, escaping, checksum, sequence numbers and error codes.
- **spherov2.py** (https://github.com/artificial-intelligence-class/spherov2.py),
  MIT License. Reference for R2-D2 GATT UUIDs, the anti-DoS unlock string,
  power/animatronic/IO device and command IDs, LED indices, leg-action values,
  and animation IDs and names. Only interoperability values were used; no
  source code was copied. Its license notice is reproduced below.
- **Bluetooth SIG assigned numbers** for the standard Battery Level
  characteristic.

## spherov2.py license

```
MIT License

Copyright (c) 2020 University of Pennsylvania

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## History

Releases up to and including 0.3.2 contained BLE command code derived from
`r2d2_ha_tiny.ino` in h311m4n000/HA-Control-Sphero-R2D2, which has no license.
Version 0.4.0 replaced `api.py` and `const.py` with new code written from the
sources above, and that material is no longer used.
