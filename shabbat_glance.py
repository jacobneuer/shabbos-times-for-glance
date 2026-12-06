#!/usr/bin/env python3
"""Serve a Glance Scroll PNG with weekly Shabbat times. Requires Python 3.9+."""

import argparse
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import struct
from textwrap import wrap
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen
import zlib
from zoneinfo import ZoneInfo


# Five columns per glyph, with the low bit at the top.
FONT = {
    " ": "0000000000", ":": "0036360000", "-": "0808080808", "'": "0005030000",
    "0": "3e5149453e", "1": "00427f4000", "2": "4261514946",
    "3": "2141454b31", "4": "1814127f10", "5": "2745454539",
    "6": "3c4a494930", "7": "0171090503", "8": "3649494936",
    "9": "064949291e", "A": "7e1111117e", "B": "7f49494936",
    "C": "3e41414122", "D": "7f4141221c", "E": "7f49494941",
    "F": "7f09090901", "G": "3e41495132", "H": "7f0808087f",
    "I": "00417f4100", "J": "2040413f01", "K": "7f08142241", "L": "7f40404040",
    "M": "7f020c027f", "N": "7f0408107f", "O": "3e4141413e",
    "P": "7f09090906", "Q": "3e4151215e", "R": "7f09192946", "S": "4649494931",
    "T": "01017f0101", "U": "3f4040403f", "V": "1f2040201f",
    "W": "3f4038403f", "X": "6314081463", "Y": "0708700807",
    "Z": "6151494543",
}

AMBER = (255, 177, 63)
BLUE = (95, 187, 255)
WHITE = (245, 245, 245)
HEIGHT = 32
REMINDERS_PER_PAGE = 2
DAY_ABBREVIATIONS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
OVERFLOW_INTERVAL_SECONDS = 600
SAMPLE_REMINDERS = (
    "selichos", "mizmor-lesodah", "shir-mimaamakim", "aseres-yemei-teshuva",
    "hamelech-hakadosh", "hamelech-hamishpat", "tachanun", "avinu-malkeinu",
    "lamnatzeach", "ledovid", "hataras-nedarim",
)


# Each character is one LED pixel. The Havdalah candle uses two wax colors
# to make the braid visible at the smallest supported display size.
CANDLES = (
    "....o......o...",
    "...oy.....oy...",
    "...yy.....yy...",
    "...yy.....yy...",
    "...oo.....oo...",
    "....w......w...",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "...www....www..",
    "..ggggg..ggggg.",
    "....g......g...",
    "....g......g...",
    "..ggggg..ggggg.",
    ".ggggggggggggg.",
)
HAVDALAH = (
    "........o......",
    ".......oy......",
    "......oyyo.....",
    ".....oyyyo.....",
    ".....oyyyyo....",
    ".....oywyyo....",
    "......oyyo.....",
    ".......ww......",
    ".....wwppww....",
    ".....wwwppp....",
    ".....pwwwpp....",
    ".....ppwwwp....",
    ".....pppwww....",
    ".....wpppww....",
    ".....wwpppw....",
    ".....wwwppp....",
    ".....pwwwpp....",
    ".....ppwwwp....",
    ".....pppwww....",
    ".....wpppww....",
    ".....wwpppw....",
    ".....wwwppp....",
    ".....pwwwpp....",
    ".....ppwwwp....",
)
# The moon marks Rosh Chodesh. Al Hanissim uses the icon for its occasion.
MOON = (
    ".....yyy...",
    "...yyyy....",
    "..yyyy.....",
    ".yyyy......",
    ".yyyy......",
    ".yyyy......",
    ".yyyy......",
    "..yyyy.....",
    "...yyyy....",
    ".....yyyyy.",
    ".......yy..",
)
CHANUKIAH = (
    "........y........",
    "y.y.y.y.w.y.y.y.y",
    "w.w.w.w.w.w.w.w.w",
    "g.g.g.g.g.g.g.g.g",
    "ggggggggggggggggg",
    "........g........",
    "........g........",
    "......ggggg......",
)
GRAGGER = (
    "..pppppppppp.",
    ".pwpwpwpwpwpg",
    ".pwpwpwpwpwpg",
    "..pppppppppp.",
    "......g......",
    "......g......",
    "......g......",
    "......g......",
    "......gg.....",
)
# Symbols are sized to fit the 17-pixel icon area on a 64-pixel panel.
MUSIC_NOTE = (
    ".....yy....",
    ".....yyyy..",
    ".....yy.yy.",
    ".....yy..y.",
    ".....yy....",
    ".....yy....",
    "..yyyyy....",
    ".yyyyyy....",
    ".yyyyy.....",
    "..yyy......",
)
PAUSE = (
    "...........", "..pp...pp..", "..pp...pp..", "..pp...pp..",
    "..pp...pp..", "..pp...pp..", "..pp...pp..", "...........",
)
SCROLL = (
    ".ggggggggg.", "ggyyyyyyygg", ".gyyyyyyyg.", ".gygggyyyg.",
    ".gyyyyyyyg.", ".gyggggyyg.", ".gyyyyyyyg.", "ggyyyyyyygg",
    ".ggggggggg.",
)
PLUS = (
    "...yyy...", "...yyy...", "...yyy...", "yyyyyyyyy",
    "yyyyyyyyy", "...yyy...", "...yyy...", "...yyy...",
)
TEARDROP = (
    ".....b.....", ".....b.....", "....bbb....", "....bbb....",
    "...bbbbw...", "..bbbbbbw..", "..bbbbbbb..", "...bbbbb...", "....bbb....",
)
CROWN = (
    ".y....y....y.", ".yy...y...yy.", ".ygy.gyg.ygy.", "..ygygygygy..",
    "..ygggggggy..", "..yyyyyyyyy..", "..ggggggggg..",
)
HANDS = (
    "..w.....w..", "..ww...ww..", ".wbw...wbw.", ".wbbw.wbbw.",
    ".wbbw.wbbw.", "..wbbwbbw..", "...wbbbw...", "....www....",
)
HEART = (
    "..rr...rr..", ".rrrr.rrrr.", "rrrrrrrrrrr", "rrrrrrrrrrr",
    ".rrrrrrrrr.", "..rrrrrrr..", "...rrrrr...", "....rrr....", ".....r.....",
)
LEAF = (
    ".......ll..", ".....llll..", "....lllll..", "...llwll...",
    "...lwll....", "...wll.....", "..wll......", ".w.........",
)
BOOK = (
    ".bbb...bbb.", ".bwwb.bwwb.", ".bwwbbbwwb.", ".bwbb.bbwb.",
    ".bwwb.bwwb.", ".bwbb.bwwb.", ".bbbb.bbbb.", "..bbb.bbb..",
)
FLAME = (
    ".....y.....", "....yy.....", "....yyo....", "...oyyoo...",
    "...oyyoo...", "....ooo....", ".....w.....", "....ggg....",
    "....ggg....", "....ggg....",
)
GATE = (
    "....ggg....", "...ggggg...", "..ggyyygg..", ".ggy...ygg.",
    ".gy.....yg.", ".gy..y..yg.", ".gy..y..yg.", ".gy..y..yg.",
    ".ggggggggg.",
)
TEFILLIN = (
    "...ppppp...", "...pwwwp...", "...pwpwp...", "...ppppp...",
    "..ppppppp..", "...p...p...", "....p..p...", ".....pp....",
)
SHOFAR = (
    ".........yyy.", "........yyy..", ".......yyy...",
    "......ygy....", ".....ygg.....", "....ygg......",
    "...ygg.......", "..ygg........", ".ygg.........",
    ".yg.....g....", ".yggggggg....", "..ggggggg....",
)
RAIN = (
    "......bbb....", "...bbbbbbbb..", "..bbbbbbbbbb.",
    ".bbbbbbbbbbb.", ".............", "...b...b...b.",
    "..bb..bb..bb.", "..bb..bb..bb.", ".bb..bb..bb..",
)
SCALES = (
    ".....y.....", ".yyyyyyyyy.", "..g..y..g..", ".g.g.y.g.g.",
    "yyyy.y.yyyy", ".gg..y..gg.", ".....y.....", "...yyyyy...",
)
UNBOUND = (
    ".gg.....gg.", "g..g...g..g", "g...ggg...g", ".gg.....gg.",
    "...g...g...", "..g.....g..", ".g.......g.",
)
WAVE = (
    "..bb...bb..", ".b..b.b..b.", "b....b....b", "...........",
    "..bb...bb..", ".b..b.b..b.", "b....b....b",
)
STAR = (
    ".....y.....", "....yyy....", "yyyyyyyyyyy", ".yyyyyyyyy.",
    "..yyyyyyy..", "...yyyyy...", "..yy...yy..", ".y.......y.",
)
WILLOW = (
    ".....l.....", "...l.l.l...", "....lll....", "..l..l..l..",
    "...l.l.l...", "....lll....", ".....l.....", ".....g.....",
)
DAVENING_PREVIEWS = {
    "rosh-chodesh": ("yaaleh", MOON, "YAALEH VEYAVO"),
    "chanukah": ("alhanisim", CHANUKIAH, "AL HANISSIM"),
    "purim": ("alhanisim", GRAGGER, "AL HANISSIM"),
    "al-hanissim": ("alhanisim", MUSIC_NOTE, "AL HANISSIM"),
    "hallel": ("hallel", MUSIC_NOTE, "HALLEL"),
    "tachanun": ("tachanun", PAUSE, "NO TACHANUN"),
    "lamnatzeach": ("lamnatzeach", SCROLL, "SKIP PSALM 20"),
    "mussaf": ("mussaf", PLUS, "MUSSAF"),
    "selichos": ("selichos", TEARDROP, "SELICHOS"),
    "avinu-malkeinu": ("avinu", CROWN, "AVINU MALKEINU"),
    "aneinu": ("aneinu", HANDS, "ANEINU MINCHA"),
    "tzidkascha": ("tzidkascha", PAUSE, "NO TZIDKASCHA"),
    "av-harachamim": ("avharachamim", HEART, "NO AV HARACHAMIM"),
    "barchi-nafshi": ("barchishabbos", LEAF, "BARCHI NAFSHI"),
    "pirkei-avos": ("avos", BOOK, "PIRKEI AVOS"),
    "aseres-yemei-teshuva": ("aytinserts", BOOK, "AMIDAH INSERTS"),
    "barchi-rosh-chodesh": ("barchirc", MOON, "BARCHI NAFSHI"),
    "hamelech-hakadosh": ("hamelechhakadosh", CROWN, "HAMELECH HAKADOSH"),
    "hamelech-hamishpat": ("hamelechhamishpat", SCALES, "HAMELECH HAMISHPAT"),
    "hataras-nedarim": ("hatarasnedarim", UNBOUND, "HATARAS NEDARIM"),
    "hoshana-rabba": ("hoshanarabba", WILLOW, "YOM TOV ZIMRA"),
    "hoshanos": ("hoshanos", WILLOW, "HOSHANOS"),
    "kinos": ("kinos", TEARDROP, "KINOS"),
    "korbanos-rosh-chodesh": ("korbanosrc", FLAME, "RC KORBANOS"),
    "ledovid": ("ldovid", FLAME, "LEDOVID ORI"),
    "mizmor-lesodah": ("mizmorlesodah", PAUSE, "NO MIZMOR TODAH"),
    "nachem": ("nachem", HEART, "NACHEM"),
    "shabbos-hagadol": ("shabboshagadol", BOOK, "HAGGADAH"),
    "shir-mimaamakim": ("shirmimaamakim", WAVE, "PSALM 130"),
    "shir-shel-yom": ("shirshelyom", MUSIC_NOTE, "SHIR SHEL YOM"),
    "shofar": ("shofar", SHOFAR, "SHOFAR"),
    "shofar-rosh-hashanah": ("shofarrh", SHOFAR, "SHOFAR NOTE"),
    "sim-shalom": ("simshalom", HANDS, "SIM SHALOM MINCHA"),
    "tal-umatar": ("talumatar", RAIN, "TAL UMATAR"),
    "tefilas-geshem": ("tefilasgeshem", RAIN, "TEFILAS GESHEM"),
    "tefilas-tal": ("tefilastal", TEARDROP, "TEFILAS TAL"),
    "tefillin-chol-hamoed": ("tefillinch", TEFILLIN, "TEFILLIN CHOL"),
    "tefillin-rosh-chodesh": ("tefillinrc", TEFILLIN, "TEFILLIN OFF BEFORE MUSSAF"),
    "tefillin-tisha-bav": ("tishabavtefillin", PAUSE, "NO AM TEFILLIN"),
    "ulchaparas-pesha": ("ulchaporas", MOON, "ULCHAPARAS PESHA"),
    "vatodieinu": ("vatodieinu", STAR, "VATODIEINU"),
    "yizkor": ("yizkor", FLAME, "YIZKOR"),
    "neilah": ("ykneilah", GATE, "NEILAH"),
    "yom-kippur-katan": ("yomkippurkatan", BOOK, "YOM KIPPUR KATAN"),
}
COMPACT_REMINDER_LABELS = {
    "HAMELECH HAKADOSH": "MELECH HAKADOSH",
    "HAMELECH HAMISHPAT": "MELECH MISHPAT",
    "ULCHAPARAS PESHA": "KAPARAS PESHA",
    "YOM KIPPUR KATAN": "YK KATAN",
    "MINHAG FULL HALLEL": "MINHAG HALLEL",
    "MINHAG NO TACHANUN": "MINHAG NO TACH",
    "MINHAG NO TACH AT MINCHA": "MINHAG MINCHA",
    "NO TACHANUN AT MINCHA": "NO TACH MINCHA",
    "SIM SHALOM MINCHA": "SHALOM MINCHA",
    "TEFILLIN OFF BEFORE MUSSAF": "OFF PRE MUSSAF",
}
YOM_TOV_PREVIEWS = {
    "rosh-hashanah": (
        (
            ".......lll...", "......lll....", "......g......",
            "....rrgrr....", "..rrrrrrrrr..", ".rrwrrrrrrrr.",
            ".rrwrrrrrrrr.", ".rrrrrrrrrrr.", ".rrrrrrrrrrr.",
            "..rrrrrrrrr..", "...rrrrrrr...", "....rr.rr....",
        ),
        "ROSH HASHANAH",
    ),
    "yom-kippur": (
        (
            "..bbbbbbbbb..", "..bwwwwwwwb..", "..bwbbbwwwb..",
            "..bwwwwwwwb..", "..bwwbbbwwb..", "..bwwwwwwwb..",
            "..bwwwwwwwb..", "..bbbbbbbbb..", "..bwwwwwwww..",
            "..bbbbbbbbb..",
        ),
        "YOM KIPPUR",
    ),
    "sukkos": (
        (
            "....l........", "...ll........", "...lll.......",
            "..lllll......", "...lll.......", "..lllll......",
            "...lll.....l.", "...lll....yy.", "....l....yyy.",
            "....l....yyy.", "....l.....yy.", "....l........",
        ),
        "SUKKOS",
    ),
    "shemini-atzeres": (
        (
            "......bbb....", "...bbbbbbbb..", "..bbbbbbbbbb.",
            ".bbbbbbbbbbb.", ".............", "...b...b...b.",
            "..bb..bb..bb.", "..bb..bb..bb.", ".bb..bb..bb..",
        ),
        "SHEMINI ATZERES",
    ),
    "simchas-torah": (
        (
            ".g.........g.", ".yg.......gy.", "..g.......g..",
            "..gwwwwwwwg..", "..gwwbbbwwg..", "..gwwwwwwwg..",
            "..gwbbbbwwg..", "..gwwwwwwwg..", "..g.......g..",
            ".yg.......gy.", ".g.........g.",
        ),
        "SIMCHAS TORAH",
    ),
    "pesach": (
        (
            ".ggggggggggg.", ".yyyyyyyyyyy.", ".ygygygygygy.",
            ".yyyyyyyyyyy.", ".yygygygygyy.", ".yyyyyyyyyyy.",
            ".ygygygygygy.", ".yyyyyyyyyyy.", ".yygygygygyy.",
            ".yyyyyyyyyyy.", ".ggggggggggg.",
        ),
        "PESACH",
    ),
    "shavuos": (
        (
            "..www...www..", ".wwwww.wwwww.", ".wwwww.wwwww.",
            ".wbbww.wwbbw.", ".wwwww.wwwww.", ".wbbww.wwbbw.",
            ".wwwww.wwwww.", ".wbbww.wwbbw.", ".wwwww.wwwww.",
            ".wwwww.wwwww.",
        ),
        "SHAVUOS",
    ),
}
YOM_TOV_PREVIEWS["pesach-sheni"] = (YOM_TOV_PREVIEWS["pesach"][0], "PESACH SHENI")

ICON_COLORS = {
    "o": (255, 116, 31),
    "y": (255, 213, 86),
    "w": (255, 246, 215),
    "g": (192, 119, 40),
    "p": (174, 111, 235),
    "b": BLUE,
    "r": (255, 89, 112),
    "l": (104, 219, 121),
}
SCREENS = {
    "candles": (CANDLES, "CANDLES", AMBER, 0),
    "havdalah": (HAVDALAH, "HAVDALAH", BLUE, 1),
}


HOLIDAY_NAMES = {
    "rosh hashana": "rosh-hashanah",
    "yom kippur": "yom-kippur",
    "sukkot": "sukkos",
    "shmini atzeret": "shemini-atzeres",
    "simchat torah": "simchas-torah",
    "pesach": "pesach",
    "shavuot": "shavuos",
}
DAVENING_BY_KEY = {
    key: name for name, (key, _, _) in DAVENING_PREVIEWS.items()
    if key != "alhanisim"
}
DAVENING_BY_KEY["hoshanosh"] = "hoshanos"
DAVENING_PREVIEWS.update({
    "full-hallel": ("hallel", MUSIC_NOTE, "FULL HALLEL"),
    "half-hallel": ("hallel", MUSIC_NOTE, "HALF HALLEL"),
    "tachanun-mincha": ("tachanun", PAUSE, "NO TACHANUN AT MINCHA"),
    "hallel-minhag": ("hallel", MUSIC_NOTE, "MINHAG FULL HALLEL"),
    "tachanun-minhag": ("tachanun", PAUSE, "MINHAG NO TACHANUN"),
    "tachanun-mincha-minhag": ("tachanun", PAUSE, "MINHAG NO TACH AT MINCHA"),
    "no-shofar-shabbos": ("shofarrh", PAUSE, "NO SHOFAR"),
})
ROUTES = {
    "/shabbat.png": "both",
    "/candles.png": "candles",
    "/havdalah.png": "havdalah",
    "/parsha.png": "parsha",
    "/yom-tov.png": "yom-tov",
    "/davening.png": "davening",
}


def png_chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data)))


def render(width, times, screen="both", *, parsha=None, davening=(), holiday=None, reminder_holiday=None, visible=True):
    pixels = [bytearray(width * 3) for _ in range(HEIGHT)]

    def draw(label, left, top, span, color, scale=1):
        text_width = (6 * len(label) - 1) * scale
        start = left + (span - text_width) // 2
        for index, char in enumerate(label):
            for column, bits in enumerate(bytes.fromhex(FONT[char])):
                for row in range(7):
                    if bits & (1 << row):
                        x = start + (index * 6 + column) * scale
                        for y in range(top + row * scale, top + (row + 1) * scale):
                            pixels[y][x * 3:(x + scale) * 3] = bytes(color) * scale

    def draw_icon(icon, left, top, span):
        icon_left = left + (span - len(icon[0])) // 2
        for row, line in enumerate(icon):
            for column, pixel in enumerate(line):
                if pixel != ".":
                    x = (icon_left + column) * 3
                    pixels[top + row][x:x + 3] = bytes(ICON_COLORS[pixel])

    if visible:
        if holiday or davening:
            icon_span = 17 if width == 64 else 32
            text_span = width - icon_span
            if holiday:
                icon, label = YOM_TOV_PREVIEWS[holiday]
                entries = [(icon, label)]
            else:
                entries = [(DAVENING_PREVIEWS[name][1], DAVENING_PREVIEWS[name][2])
                           for name in davening]
                if reminder_holiday and "rosh-chodesh" in davening:
                    index = davening.index("rosh-chodesh")
                    entries[index] = (YOM_TOV_PREVIEWS[reminder_holiday][0], entries[index][1])
            row_height = HEIGHT // len(entries)
            for index, (icon, label) in enumerate(entries):
                row_top = index * row_height
                draw_icon(icon, 0, row_top + (row_height - len(icon)) // 2, icon_span)
                if width == 64 or len(entries) == 2 or 6 * len(label) - 1 > text_span:
                    if len(entries) == 2 or width == 64:
                        label = COMPACT_REMINDER_LABELS.get(label, label)
                    lines = wrap(label, width=(text_span + 1) // 6)
                    if len(lines) > 2 and len(entries) == 2:
                        lines = [line.strip() for line in wrap(label, width=8,
                                 break_on_hyphens=False, drop_whitespace=False)[:2]]
                    gap = 1 if len(entries) == 2 else 2
                    top = row_top + (row_height - (len(lines) * (7 + gap) - gap)) // 2
                    for line_index, line in enumerate(lines):
                        draw(line, icon_span, top + line_index * (7 + gap), text_span, WHITE)
                else:
                    scale = 2 if (6 * len(label) - 1) * 2 <= text_span else 1
                    if holiday:
                        heading = "CALENDAR" if holiday == "pesach-sheni" else "YOM TOV"
                    else:
                        heading = "DAVENING TODAY"
                    draw(heading, icon_span, 3, text_span, BLUE)
                    draw(label, icon_span, 15 if scale == 2 else 18, text_span, WHITE, scale)
        elif screen == "parsha":
            label = parsha or "NO READING"
            scale = 2 if width > 64 and (len(label) * 6 - 1) * 2 <= width else 1
            lines = wrap(label, width=(width + 1) // 6)
            if len(lines) > 3:
                lines = ["NO READING"]
                scale = 1
            festival_reading = label.startswith("CHOL HAMOED ") or any(
                label == holiday_label for _, holiday_label in YOM_TOV_PREVIEWS.values()
            )
            heading = "READING" if festival_reading else "PARSHAT"
            draw(heading, 0, 0 if len(lines) == 3 else 3, width, BLUE)
            first_row = 9 if len(lines) == 3 else 13 if len(lines) == 2 else 16
            for index, line in enumerate(lines):
                draw(line, 0, first_row + index * 8, width, WHITE, scale)
        elif screen in SCREENS:
            icon, title, color, time_index = SCREENS[screen]
            icon_span = 16 if width == 64 else 32
            draw_icon(icon, 0, (HEIGHT - len(icon)) // 2, icon_span)
            draw(title, icon_span, 3, width - icon_span, color)
            label = (times[time_index] if times else None) or "NO DATA"
            day_label, label = split_time_day(label)
            scale = 2 if width > 64 and label != "NO DATA" and not day_label else 1
            draw(label, icon_span, 15 if day_label else 16 if scale == 2 else 19,
                 width - icon_span, WHITE, scale)
            if day_label:
                draw(day_label, icon_span, 24, width - icon_span, color)
        elif times is None:
            draw("SHABBAT", 0, 5, width, AMBER)
            draw("NO DATA", 0, 19, width, WHITE)
        else:
            for index, (value, color) in enumerate(zip(times, (AMBER, BLUE))):
                day_label, value = split_time_day(value or "NO DATA")
                if width == 64:
                    top = 6 + index * 14
                    draw(day_label or ("FRI", "SAT")[index], 0, top, 22, color)
                    draw(value.replace(" ", "") if value != "NO DATA" else value,
                         22, top, 42, WHITE)
                else:
                    span = width // 2
                    left = index * span
                    heading = day_label or ("CANDLES", "HAVDALAH")[index]
                    draw(heading, left, 3, span, color)
                    scale = 2 if (6 * len(value) - 1) * 2 <= span else 1
                    draw(value, left, 15 if scale == 2 else 19, span, WHITE, scale)

    header = struct.pack(">IIBBBBB", width, HEIGHT, 8, 2, 0, 0, 0)
    scanlines = b"".join(b"\0" + row for row in pixels)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
            + png_chunk(b"IDAT", zlib.compress(scanlines)) + png_chunk(b"IEND", b""))


def format_time(event):
    hour = event.hour % 12 or 12
    period = "AM" if event.hour < 12 else "PM"
    return f"{hour}:{event.minute:02d} {period}"


def visible_on(instant, local_zone):
    return instant.astimezone(local_zone).weekday() in (4, 5)


def split_time_day(value):
    prefix, _, rest = value.partition(" ")
    if prefix in DAY_ABBREVIATIONS:
        return prefix, rest
    return None, value


def extract_times(payload):
    candles = []
    havdalah = {}
    festival_days = set()
    for item in payload["items"]:
        category = item["category"]
        if category in ("candles", "havdalah"):
            event = datetime.fromisoformat(item["date"])
            if category == "candles" and event.weekday() == 4:
                candles.append(event)
            elif category == "havdalah":
                havdalah[event.date()] = event
        elif category == "holiday" and item.get("yomtov"):
            festival_days.add(date.fromisoformat(item["date"][:10]))
    if len(candles) != 1:
        return None

    friday = candles[0]
    shabbos = friday.date() + timedelta(days=1)
    end_day = shabbos
    while end_day not in havdalah and end_day + timedelta(days=1) in festival_days:
        end_day += timedelta(days=1)

    end_time = havdalah.get(end_day)
    if end_time is None:
        return format_time(friday), None
    end_label = format_time(end_time)
    if end_day != shabbos:
        end_label = f"{DAY_ABBREVIATIONS[end_day.weekday()]} {end_label}"
    return format_time(friday), end_label


def extract_parsha(payload):
    for item in payload["items"]:
        if item["category"] == "parashat":
            title = item["title"].removeprefix("Parashat ").upper()
            title = title.replace("’", "'").replace("‘", "'").replace("ʼ", "'")
            return " ".join(re.findall(r"[A-Z]+(?:[-'][A-Z]+)*", title)) or None
    for item in payload["items"]:
        if item["category"] != "holiday":
            continue
        day = date.fromisoformat(item["date"][:10])
        if day.weekday() != 5:
            continue
        title = item["title"].casefold()
        if title.startswith(("pesach ", "sukkot ")) and re.search(r"ch[^a-z]*m", title):
            festival = "PESACH" if title.startswith("pesach ") else "SUKKOS"
            return f"CHOL HAMOED {festival}"
        if item.get("yomtov"):
            holiday = select_holiday([item], day)
            if holiday:
                return YOM_TOV_PREVIEWS[holiday][1]
    return None


def fetch_json(url, params):
    with urlopen(url + "?" + urlencode(params), timeout=5) as response:
        return json.load(response)


def location_params(zip_code, geoname_id):
    return {"geo": "zip", "zip": zip_code} if zip_code else {"geonameid": geoname_id}


@lru_cache(maxsize=16)
def fetch_zmanim(zip_code, geoname_id, day):
    params = {"cfg": "json", "date": day, **location_params(zip_code, geoname_id)}
    return fetch_json("https://www.hebcal.com/zmanim", params)


def calendar_day(zip_code, geoname_id, instant):
    reference = fetch_zmanim(zip_code, geoname_id, instant.date())
    location = reference["location"]
    now = instant.astimezone(ZoneInfo(location["tzid"]))
    day = now.date()
    zmanim = reference if day == instant.date() else fetch_zmanim(zip_code, geoname_id, day)
    sunset = datetime.fromisoformat(zmanim["times"]["sunset"])
    if now >= sunset:
        day += timedelta(days=1)
    return day, location


@lru_cache(maxsize=16)
def fetch_calendar(day, israel, cache_slot):
    params = {
        "cfg": "json", "v": 1, "maj": "on", "min": "on", "d": "on",
        "start": day - timedelta(days=1), "end": day, "i": "on" if israel else "off",
    }
    return fetch_json("https://www.hebcal.com/hebcal", params)["items"]


def select_holiday(events, day):
    for event in events:
        if event["date"] != day.isoformat() or event["category"] != "holiday":
            continue
        title = event["title"].casefold()
        if title == "pesach sheni":
            return "pesach-sheni"
        if title == "rosh hashana labehemot" or title.startswith("yom kippur katan"):
            continue
        for name, icon in HOLIDAY_NAMES.items():
            if title == name or title.startswith(name + " "):
                # The festival title also prefixes Chol Hamoed entries.
                return icon
    return None


@lru_cache(maxsize=16)
def fetch_davening(day, lat, lon, zone, nusach, cache_slot):
    params = {
        "date": day, "lat": lat, "lon": lon, "tz": zone, "nusach": nusach,
        "features": "davening", "fields": "none",
    }
    payload = fetch_json("https://getamud.com/api/v1/day", params)
    return next((record["davening"] for record in payload["days"]
                 if record["date"] == day.isoformat()), [])


def strip_hebrew_marks(text):
    return "".join(char for char in text if not unicodedata.combining(char))


def select_reminders(reminders, events, day):
    today = day.isoformat()
    yesterday = (day - timedelta(days=1)).isoformat()
    holidays = [(event["date"][:10], event["title"].casefold()) for event in events
                if event["category"] == "holiday"]
    is_purim = any(event_day == today and title in ("purim", "shushan purim", "purim meshulash")
                   for event_day, title in holidays)
    # Hebcal dates candle events to the evening when the candles are lit.
    is_chanukah = any(event_day in (today, yesterday) and title.startswith(("chanukah", "hanukkah"))
                      for event_day, title in holidays)
    hidden_keys = {"lamnatzeach", "tefillinrc", "barchirc", "barchishabbos", "mussaf", "ulchaporas"}
    selected = []
    for item in reminders:
        key = item["key"]
        if key in hidden_keys or key.startswith("korbanos"):
            continue
        # Amud uses this key both for removing tefillin and for not wearing
        # them on Chol Hamoed. Only the removal reminder is hidden.
        if key == "tefillinch":
            hebrew = strip_hebrew_marks(item.get("he", ""))
            if "חולצים" in hebrew:
                continue
        if key == "alhanisim":
            if is_chanukah:
                name = "chanukah"
            elif is_purim:
                name = "purim"
            else:
                name = "al-hanissim"
        else:
            name = DAVENING_BY_KEY.get(key)
            if key == "shofarrh" and "אין תוקעין" in strip_hebrew_marks(item.get("he", "")):
                name = "no-shofar-shabbos"
            if key in ("hallel", "tachanun") and item.get("he"):
                hebrew = strip_hebrew_marks(item["he"])
                optional = "יש נוהגים" in hebrew
                if key == "hallel":
                    if "חצי" in hebrew:
                        name = "half-hallel"
                    elif "שלם" in hebrew:
                        name = "hallel-minhag" if optional else "full-hallel"
                elif "אין תחנון במנחה" in hebrew:
                    name = "tachanun-mincha-minhag" if optional else "tachanun-mincha"
                elif optional:
                    name = "tachanun-minhag"
        if name and name not in selected:
            selected.append(name)
    priority = ("rosh-chodesh", "chanukah", "purim", "al-hanissim")
    selected.sort(key=lambda name: priority.index(name) if name in priority else len(priority))
    return selected


@lru_cache(maxsize=2)
def fetch_times(zip_code, geoname_id, candles_minutes, havdalah_minutes, israel, cache_slot):
    params = {"cfg": "json", "leyning": "off", **location_params(zip_code, geoname_id)}
    if israel is not None:
        params["i"] = "on" if israel else "off"
    if candles_minutes is not None:
        params["b"] = candles_minutes
    if havdalah_minutes is None:
        params["M"] = "on"
    else:
        params["m"] = havdalah_minutes
    payload = fetch_json("https://www.hebcal.com/shabbat", params)
    local_zone = ZoneInfo(payload["location"]["tzid"])
    return extract_times(payload), extract_parsha(payload), local_zone


def reminder_page(reminders, page, *, overflow_slot=None):
    start = (page - 1) * REMINDERS_PER_PAGE
    if overflow_slot is not None and start < len(reminders):
        remaining = len(reminders) - start
        page_count = (remaining + REMINDERS_PER_PAGE - 1) // REMINDERS_PER_PAGE
        start += (overflow_slot % page_count) * REMINDERS_PER_PAGE
    return reminders[start:start + REMINDERS_PER_PAGE]


def parse_page(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 9:
        raise ValueError("page must be a positive integer")
    page = int(value)
    if page < 1:
        raise ValueError("page must be a positive integer")
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    location = parser.add_mutually_exclusive_group()
    location.add_argument("--zip", help="US ZIP code")
    location.add_argument("--geoname-id", type=int, help="GeoNames city ID")
    location.add_argument("--sample", action="store_true", help="render fixed example times")
    parser.add_argument("--width", type=int, choices=(64, 128, 192), default=128)
    parser.add_argument("--candles-minutes", type=int, help="minutes before sunset")
    parser.add_argument("--havdalah-minutes", type=int, help="minutes after sunset")
    parser.add_argument("--bind", default="127.0.0.1", help="use your LAN address to reach it from the Scroll")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--calendar", choices=("auto", "israel", "diaspora"), default="auto",
                        help="Hebcal observance calendar; auto follows the configured location")
    parser.add_argument("--nusach", choices=("ashkenaz", "sefard", "chabad", "edot"),
                        default="ashkenaz", help="Amud davening custom")
    parser.add_argument("--screen", choices=tuple(ROUTES.values()), default="both",
                        help="layout to use with --output")
    previews = parser.add_mutually_exclusive_group()
    previews.add_argument("--davening-preview", choices=DAVENING_PREVIEWS,
                        help="render a sample Davening Today screen with --output")
    previews.add_argument("--yom-tov-preview", choices=YOM_TOV_PREVIEWS,
                          help="render a sample Yom Tov screen with --output")
    parser.add_argument("--page", type=parse_page, default=1,
                        help="davening page number for --screen davening --output")
    parser.add_argument("--output", help="write one PNG and exit")
    args = parser.parse_args()
    if args.davening_preview or args.yom_tov_preview:
        if not args.output:
            parser.error("preview options require --output")
        with open(args.output, "wb") as output:
            output.write(render(args.width, None, davening=(args.davening_preview,) if args.davening_preview else (),
                                holiday=args.yom_tov_preview))
        return
    if not (args.zip or args.geoname_id or args.sample):
        parser.error("choose --zip, --geoname-id, or --sample")
    if args.zip and (len(args.zip) != 5 or not args.zip.isascii() or not args.zip.isdecimal()):
        parser.error("--zip must be a five-digit US ZIP code")
    if args.geoname_id is not None and args.geoname_id <= 0:
        parser.error("--geoname-id must be positive")
    for minutes in (args.candles_minutes, args.havdalah_minutes):
        if minutes is not None and minutes <= 0:
            parser.error("offsets must be positive")

    israel = None if args.calendar == "auto" else args.calendar == "israel"

    def get_image(screen, reminder=None, page=1, overflow=False):
        overflow_slot = int(time.time()) // OVERFLOW_INTERVAL_SECONDS if overflow else None
        if args.sample:
            if screen == "yom-tov":
                return render(args.width, None, holiday="rosh-hashanah")
            if screen == "davening":
                selected = (reminder,) if reminder else reminder_page(
                    SAMPLE_REMINDERS, page, overflow_slot=overflow_slot)
                return render(args.width, None, davening=selected, visible=bool(selected))
            return render(args.width, ("4:18 PM", "5:24 PM"), screen,
                          parsha="VAYAKHEL-PEKUDEI")
        cache_slot = int(time.monotonic()) // 600
        try:
            if screen in ("yom-tov", "davening"):
                day, local = calendar_day(args.zip, args.geoname_id, datetime.now(timezone.utc))
                events = fetch_calendar(day, local.get("il", local.get("cc") == "IL")
                                        if israel is None else israel, cache_slot)
                holiday = select_holiday(events, day)
                if screen == "yom-tov":
                    return render(args.width, None, holiday=holiday, visible=bool(holiday))
                reminders = fetch_davening(day, local["latitude"], local["longitude"],
                                           local["tzid"], args.nusach, cache_slot)
                selected = select_reminders(reminders, events, day)
                if reminder:
                    key = DAVENING_PREVIEWS[reminder][0]
                    if reminder == DAVENING_BY_KEY.get(key):
                        selected = [name for name in selected if DAVENING_PREVIEWS[name][0] == key]
                    else:
                        selected = [reminder] if reminder in selected else []
                else:
                    selected = reminder_page(selected, page, overflow_slot=overflow_slot)
                return render(args.width, None, davening=selected, reminder_holiday=holiday,
                              visible=bool(selected))

            times, parsha, local_zone = fetch_times(args.zip, args.geoname_id, args.candles_minutes,
                                                     args.havdalah_minutes, israel, cache_slot)
            visible = visible_on(datetime.now(local_zone), local_zone)
            return render(args.width, times, screen, parsha=parsha, visible=visible)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"{screen}: calendar data unavailable ({error})", flush=True)
            return render(args.width, None, screen, visible=False)

    if args.output:
        with open(args.output, "wb") as output:
            output.write(get_image(args.screen, page=args.page))
        return

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            screen = ROUTES.get(url.path)
            if screen is None:
                self.send_error(404)
                return
            query = parse_qs(url.query, keep_blank_values=True)
            reminder = query.get("reminder", [None])[0]
            if reminder is not None and (screen != "davening" or reminder not in DAVENING_PREVIEWS):
                self.send_error(404)
                return
            try:
                page = parse_page(query.get("page", ["1"])[0])
            except ValueError as error:
                self.send_error(400, str(error))
                return
            overflow = screen == "davening" and query.get("overflow") == ["1"]
            image = get_image(screen, reminder, page, overflow)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(image)))
            self.end_headers()
            self.wfile.write(image)

    with ThreadingHTTPServer((args.bind, args.port), Handler) as server:
        for path in ROUTES:
            print(f"Serving http://{args.bind}:{args.port}{path}", flush=True)
        print("Davening data by Amud: https://getamud.com", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
