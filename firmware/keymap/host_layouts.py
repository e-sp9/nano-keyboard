# SPDX-License-Identifier: MIT
"""What a host types for each HID keyboard usage, per host layout.

usage -> (character without Shift, character with Shift); None is no
character. Only the usages the keymap sends are listed. The tables are
transcribed from the sources below; the tests read the compiled keymap,
turn every key into HID reports and look the characters up here, so they
do not depend on the JIS table in gen_keymap.py.

US (ANSI): USB HID Usage Tables 1.12, keyboard page (usage names), and
macOS 27.2.1 UCKeyTranslate with the ABC layout and an ANSI keyboard type.

Windows, Japanese keyboard (106/109, kbd106):
  HID -> scan code   Microsoft, USB HID to PS/2 Scan Code Translation Table
                     (translate.pdf, 2004): 0x31 and 0x32 -> 2B, 0x87 (Ro) -> 73,
                     0x89 (Yen) -> 7D, 0x35 -> 29
  scan code -> VK    WDK kbd.h, KBD_TYPE 8: T0D OEM_7, T1A OEM_3, T1B OEM_4,
                     T27 OEM_PLUS, T28 OEM_1, T29 DBE_SBCSCHAR, T2B OEM_6,
                     T73 OEM_102, T7D OEM_5
  VK -> character    Windows-driver-samples input/layout/fe_kbds/jpn/106/kbd106.c

macOS, JIS keyboard:
  HID -> key code    IOHIDFamily Cosmo_USB2ADB.c: 0x31 and 0x32 -> 0x2A,
                     0x87 -> 0x5E (kVK_JIS_Underscore), 0x89 -> 0x5D (kVK_JIS_Yen)
  key code -> char   macOS 27.2.1 UCKeyTranslate, ABC layout, keyboard type 18
                     (KBGetLayoutType = JIS)
  Yen key            the Japanese input source setting “¥”キーで入力する文字
                     chooses ¥ or a backslash (Apple, Macの日本語入力ソース設定を変更する)
"""

LETTERS = {0x04 + i: (c, c.upper()) for i, c in enumerate("abcdefghijklmnopqrstuvwxyz")}
SPACE = {0x2C: (" ", " ")}

US = {
    **LETTERS,
    **SPACE,
    0x1E: ("1", "!"),
    0x1F: ("2", "@"),
    0x20: ("3", "#"),
    0x21: ("4", "$"),
    0x22: ("5", "%"),
    0x23: ("6", "^"),
    0x24: ("7", "&"),
    0x25: ("8", "*"),
    0x26: ("9", "("),
    0x27: ("0", ")"),
    0x2D: ("-", "_"),
    0x2E: ("=", "+"),
    0x2F: ("[", "{"),
    0x30: ("]", "}"),
    0x31: ("\\", "|"),
    0x32: ("\\", "|"),
    0x33: (";", ":"),
    0x34: ("'", '"'),
    0x35: ("`", "~"),
    0x36: (",", "<"),
    0x37: (".", ">"),
    0x38: ("/", "?"),
}

WINDOWS_JIS = {
    **LETTERS,
    **SPACE,
    0x1E: ("1", "!"),
    0x1F: ("2", '"'),
    0x20: ("3", "#"),
    0x21: ("4", "$"),
    0x22: ("5", "%"),
    0x23: ("6", "&"),
    0x24: ("7", "'"),
    0x25: ("8", "("),
    0x26: ("9", ")"),
    0x27: ("0", None),
    0x2D: ("-", "="),
    0x2E: ("^", "~"),
    0x2F: ("@", "`"),
    0x30: ("[", "{"),
    0x31: ("]", "}"),
    0x32: ("]", "}"),
    0x33: (";", "+"),
    0x34: (":", "*"),
    0x35: (None, None),  # 半角/全角
    0x36: (",", "<"),
    0x37: (".", ">"),
    0x38: ("/", "?"),
    0x87: ("\\", "_"),
    0x89: ("\\", "|"),
}

MACOS_JIS = {
    **WINDOWS_JIS,
    0x27: ("0", "0"),
    0x35: ("`", "~"),
    0x87: ("_", "_"),
    0x89: ("¥", "|"),
}

# “¥”キーで入力する文字 set to the backslash
MACOS_JIS_BACKSLASH = {**MACOS_JIS, 0x89: ("\\", "|")}

JIS_HOSTS = {
    "Windows JIS": WINDOWS_JIS,
    "macOS JIS": MACOS_JIS,
    "macOS JIS（¥ キーを \\ に設定）": MACOS_JIS_BACKSLASH,
}
