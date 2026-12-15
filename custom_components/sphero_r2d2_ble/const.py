"""Constants for the Sphero R2-D2 BLE integration.

Protocol values below are interoperability data (UUIDs, device IDs, command
IDs and enum values) needed to talk to the droid. Each group names where the
value is documented:

* [spec]   Sphero API v2 "General API" specification (sdk.sphero.com, archived:
           https://web.archive.org/web/20231001145625/https://sdk.sphero.com/docs/api_spec/general_api/)
* [sv2]    spherov2.py, MIT License, Copyright (c) 2020 University of
           Pennsylvania (https://github.com/artificial-intelligence-class/spherov2.py)
* [bt-sig] Bluetooth SIG assigned numbers (standard Battery Service)
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "sphero_r2d2_ble"
PLATFORMS: Final = ["binary_sensor", "button", "light", "number", "select", "sensor"]

CONF_ADDRESS: Final = "address"
CONF_NAME: Final = "name"
DEFAULT_NAME: Final = "Sphero R2-D2"

# Advertised name prefixes: R2-D2 ("D2-") per [sv2] ToyType; R2-Q5 ("Q5-").
R2_NAME_PREFIXES: Final[tuple[str, ...]] = ("D2-", "Q5-")

UPDATE_INTERVAL: Final = timedelta(seconds=60)

SERVICE_PLAY_ANIMATION: Final = "play_animation"
SERVICE_SET_STANCE: Final = "set_stance"
SERVICE_DRIVE: Final = "drive"
SERVICE_DRIVE_PATH: Final = "drive_path"
SERVICE_STOP: Final = "stop"
ATTR_ANIMATION_ID: Final = "animation_id"
ATTR_STANCE: Final = "stance"
ATTR_HEADING: Final = "heading"
ATTR_SPEED: Final = "speed"
ATTR_DURATION: Final = "duration"
ATTR_POINTS: Final = "points"
ATTR_FULL_SPEED_CM_S: Final = "full_speed_cm_s"

# Route driving (open loop). Calibrate full_speed_cm_s per floor surface.
DEFAULT_DRIVE_SPEED: Final = 80
DEFAULT_FULL_SPEED_CM_S: Final = 100.0
MAX_ROUTE_POINTS: Final = 200
MAX_ROUTE_SECONDS: Final = 120.0
MAX_DRIVE_SECONDS: Final = 10.0

# --- GATT layout [sv2] -------------------------------------------------------

UUID_SUFFIX: Final = "574f-4f20-5370-6865726f2121"
API_SERVICE_UUID: Final = f"00010001-{UUID_SUFFIX}"
API_CHAR_UUID: Final = f"00010002-{UUID_SUFFIX}"  # write commands, notify responses
DFU_SERVICE_UUID: Final = f"00020001-{UUID_SUFFIX}"
DFU_CHAR_UUID: Final = f"00020002-{UUID_SUFFIX}"  # secondary notify channel
ANTI_DOS_CHAR_UUID: Final = f"00020005-{UUID_SUFFIX}"
# Unlock string written to the anti-DoS characteristic before API use.
ANTI_DOS_UNLOCK: Final = b"usetheforce...band"

BATTERY_LEVEL_CHAR_UUID: Final = "00002a19-0000-1000-8000-00805f9b34fb"  # [bt-sig]

# --- Device IDs [spec] ---------------------------------------------------------

POWER_DEVICE_ID: Final = 0x13
DRIVE_DEVICE_ID: Final = 0x16
ANIMATRONIC_DEVICE_ID: Final = 0x17
IO_DEVICE_ID: Final = 0x1A

# --- Power commands [sv2 commands/power.py] -------------------------------------

POWER_SLEEP: Final = 0x01
POWER_WAKE: Final = 0x0D
POWER_WILL_SLEEP_NOTIFY: Final = 0x19
POWER_DID_SLEEP_NOTIFY: Final = 0x1A

# --- Drive commands [sv2 commands/drive.py, controls/v2.py DriveControl] -------

DRIVE_RESET_YAW: Final = 0x06
DRIVE_WITH_HEADING: Final = 0x07
# drive_with_heading payload: speed (0-255), heading (uint16 BE, 0-359), flags.
DRIVE_FLAG_FORWARD: Final = 0x00
DRIVE_FLAG_BACKWARD: Final = 0x01

# --- Animatronic commands [sv2 commands/animatronic.py] ------------------------

ANIMATRONIC_PLAY_ANIMATION: Final = 0x05
ANIMATRONIC_PERFORM_LEG_ACTION: Final = 0x0D
ANIMATRONIC_SET_HEAD_POSITION: Final = 0x0F

# [sv2] reports the head-angle sensor range as -162..182 degrees; commands are
# clamped slightly inside that range.
HEAD_POSITION_MIN: Final = -160
HEAD_POSITION_MAX: Final = 180

# --- IO commands [sv2 commands/io.py] -------------------------------------------

IO_SET_ALL_LEDS_WITH_16_BIT_MASK: Final = 0x0E

# R2-D2 LED indices [sv2 toy/r2d2.py R2D2.LEDs]
R2_LED_FRONT_RED: Final = 0
R2_LED_FRONT_GREEN: Final = 1
R2_LED_FRONT_BLUE: Final = 2
R2_LED_LOGIC_DISPLAYS: Final = 3
R2_LED_BACK_RED: Final = 4
R2_LED_BACK_GREEN: Final = 5
R2_LED_BACK_BLUE: Final = 6
R2_LED_HOLO_PROJECTOR: Final = 7

# --- Leg actions / stances [sv2 commands/animatronic.py R2LegActions] -----------

STANCE_STOP: Final = "Stop"
STANCE_TRIPOD: Final = "Tripod"
STANCE_BIPOD: Final = "Bipod"
STANCE_WADDLE: Final = "Waddle"
STANCE_TO_VALUE: Final = {
    STANCE_STOP: 0,  # STOP
    STANCE_TRIPOD: 1,  # THREE_LEGS
    STANCE_BIPOD: 2,  # TWO_LEGS
    STANCE_WADDLE: 3,  # WADDLE
}

# --- Animations [sv2 toy/r2d2.py R2D2.Animations] -------------------------------

ANIMATION_ID_MIN: Final = 0
ANIMATION_ID_MAX: Final = 55

_ANIMATIONS: Final[tuple[tuple[int, str], ...]] = (
    (0, "Charger 1"),
    (1, "Charger 2"),
    (2, "Charger 3"),
    (3, "Charger 4"),
    (4, "Charger 5"),
    (5, "Charger 6"),
    (6, "Charger 7"),
    (7, "Emote Alarm"),
    (8, "Emote Angry"),
    (9, "Emote Attention"),
    (10, "Emote Frustrated"),
    (11, "Emote Drive"),
    (12, "Emote Excited"),
    (13, "Emote Search"),
    (14, "Emote Short Circuit"),
    (15, "Emote Laugh"),
    (16, "Emote No"),
    (17, "Emote Retreat"),
    (18, "Emote Fiery"),
    (19, "Emote Understood"),
    (21, "Emote Yes"),
    (22, "Emote Scan"),
    (24, "Emote Surprised"),
    (25, "Idle 1"),
    (26, "Idle 2"),
    (27, "Idle 3"),
    (31, "WWM Angry"),
    (32, "WWM Anxious"),
    (33, "WWM Bow"),
    (34, "WWM Concern"),
    (35, "WWM Curious"),
    (36, "WWM Double Take"),
    (37, "WWM Excited"),
    (38, "WWM Fiery"),
    (39, "WWM Frustrated"),
    (40, "WWM Happy"),
    (41, "WWM Jittery"),
    (42, "WWM Laugh"),
    (43, "WWM Long Shake"),
    (44, "WWM No"),
    (45, "WWM Ominous"),
    (46, "WWM Relieved"),
    (47, "WWM Sad"),
    (48, "WWM Scared"),
    (49, "WWM Shake"),
    (50, "WWM Surprised"),
    (51, "WWM Taunting"),
    (52, "WWM Whisper"),
    (53, "WWM Yelling"),
    (54, "WWM Yoohoo"),
    (55, "Motor"),
)

ANIMATION_CHOICES: Final = {f"{name} ({anim_id})": anim_id for anim_id, name in _ANIMATIONS}
ANIMATION_OPTIONS: Final = list(ANIMATION_CHOICES)
ANIMATION_ID_TO_OPTION: Final = {value: key for key, value in ANIMATION_CHOICES.items()}
