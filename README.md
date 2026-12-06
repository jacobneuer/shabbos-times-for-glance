# Shabbos Times for Glance

A self-hosted Python app that turns local candle-lighting and Havdalah times, Parshas HaShavua, holiday icons, and davening reminders into pixel-art PNGs for GLANCE displays. It can also serve the same images to a phone browser.

![Three separate Glance screens showing two Shabbos candles, a braided Havdalah candle, and Parshas HaShavua](previews/shabbos-and-parshas.png)

[Questions, bug reports, and contributions](#questions-and-contributions)

## Preview gallery

All times and dates in these images are samples. Each panel on a sheet represents one Glance screen.

- **Shabbos:** [Candle-lighting](previews/candles.png), [Havdalah](previews/havdalah.png), and [Parshas](previews/parshas.png)
- **Holidays:** [All holiday icons](previews/holidays.png), including the Rosh Hashanah apple, Pesach and Pesach Sheni matzah, and the Shavuos luchos
- **Davening:** [Icon sheet 1](previews/davening-1.png), [icon sheet 2](previews/davening-2.png), and [icon sheet 3](previews/davening-3.png). The gallery includes alternate labels and previews for reminders that the live rotation filters out.
- **Two reminders on one screen:** [Ya’aleh Veyavo and Al Hanissim together](previews/davening-overlap.png)

The pixel art is built into the Python script. You can generate any individual preview using the `--yom-tov-preview` or `--davening-preview` options.

## Compatibility

A physical display needs the **Private Apps** image-URL feature in GLANCE Setup. GLANCE documents it for the Scroll and lists V2 in its Community Apps rollout. Check for a **Private Apps** tab and a **+** button with your device selected. Support for the Classic (V1) has not been verified. The app supports 64 × 32, 128 × 32, and 192 × 32 images. Select the width your device accepts.

See the [GLANCE Private Apps guide](https://glance-led.dev/docs/private-apps/) and the [GLANCE Setup release notes](https://apps.apple.com/us/app/glance-setup/id6737709089).

## Quick start

Use Python 3.9 or newer. The script uses the Python standard library. On systems without an IANA time zone database, install it with `python3 -m pip install tzdata` (or `py -m pip install tzdata` on Windows). This may be needed on Windows.

1. Download this repository with **Code → Download ZIP**, unzip it, and open Terminal or PowerShell in the unzipped folder.
2. Start the server in sample mode. On Windows, replace `python3` with `py`.

   ```bash
   python3 shabbat_glance.py --sample --width 64 --bind 0.0.0.0
   ```

3. On the computer, open [the first sample page](http://127.0.0.1:8765/davening.png?page=1). On a phone connected to the same home Wi-Fi, use the computer's local IPv4 address in place of `127.0.0.1`. For example, open `http://192.168.1.50:8765/davening.png?page=1`. Replace that example address with your computer's address.
4. Press **Ctrl+C** and restart without `--sample` to use live data. Change the example ZIP code, nusach, and width to match your setup.

   ```bash
   python3 shabbat_glance.py --zip 10001 --nusach ashkenaz --width 64 --bind 0.0.0.0
   ```

## Add screens to GLANCE

In **GLANCE Setup → Private Apps → +**, paste a full URL such as `http://192.168.1.50:8765/candles.png`. Use the same host address you tested from your phone. Each URL is a separate entry.

| Path | What it shows |
| --- | --- |
| `/candles.png` | Friday candle-lighting with two candles |
| `/havdalah.png` | Havdalah with a braided candle and a day label when Havdalah is delayed |
| `/parsha.png` | Parshas HaShavua or festival reading |
| `/yom-tov.png` | The holiday name and icon on supported dates |
| `/davening.png?page=1` | The first two davening reminders |
| `/davening.png?page=2` | The next two reminders |
| `/shabbat.png` | A combined candle-lighting and Havdalah layout |

Start with one URL and confirm it appears on the display. The Scroll supports up to 10 private entries. With the four separate Shabbos and holiday screens, up to six entries are available for davening. The last davening URL can be `/davening.png?page=6&overflow=1` to cycle through that page and any additional pages in ten-minute blocks. A five-minute refresh interval lets the device pick up those changes.

## What appears when

- Candle-lighting, Havdalah, and the reading screen appear on Friday and Saturday in the configured city's time zone. These are the weekly Shabbos screens.
- The holiday screen shows supported dates such as Rosh Hashanah, Yom Kippur, Sukkos, Shemini Atzeres, Simchas Torah, Pesach, Pesach Sheni, and Shavuos. Chanukah and Purim have occasion icons on their Al Hanissim reminders.
- The holiday and davening screens switch dates at local sunset. The device displays the new image after its next refresh.
- Reminders appear two per page. Unused pages and inactive screens return black PNGs. GLANCE may still include those entries in the rotation.
- The app currently filters out Lamnatzeach omissions, korbanos, instructions to remove tefillin, Barchi Nafshi, Mussaf, and Ulchaparas Pesha. These exclusions are defined in `select_reminders` in the Python file.

## Configuration and previews

- Use `--zip` with a five-digit US ZIP code or `--geoname-id` with a city's numeric GeoNames ID.
- Use `--nusach ashkenaz`, `sefard`, `chabad`, or `edot` for Amud reminders.
- Use `--calendar auto`, `israel`, or `diaspora` to choose Hebcal's observance calendar. Amud follows the configured location.
- Use `--candles-minutes` to override candle-lighting minutes before sunset or `--havdalah-minutes` for a fixed number of minutes after sunset. The default Havdalah setting uses Hebcal's 8.5° nightfall.
- Use `--port` if 8765 is in use. Update the URLs in GLANCE to match.
- Run `python3 shabbat_glance.py --help` for all flags and individual holiday and reminder previews.

Write a PNG without starting a server:

```bash
python3 shabbat_glance.py --sample --width 64 --screen davening --page 2 --output davening.png
```

## Hosting, privacy, and troubleshooting

- **Home Wi-Fi.** Leave the computer awake and the terminal running. The phone only needs to be on the same network when it opens the local URLs. If the host's IP address changes, update the saved URLs.
- **Remote use.** A phone or GLANCE outside the home network needs a reachable host. GLANCE's private image feature uses plain HTTP, so use the image URLs for content you are comfortable sharing. This project contains the server code and does not include a hosted instance.
- **Live data.** The server sends your configured ZIP code or GeoNames ID to Hebcal. It sends the resolved city coordinates, time zone, and nusach to Amud for davening. The app does not need a GLANCE MAC address or API credentials.
- **Phone test fails.** First try the loopback URL on the host computer. For the phone, check the LAN address, Wi-Fi network, and whether the host allows connections on the configured port. The address `0.0.0.0` belongs in the launch command.
- **Image loads but is black.** Try sample mode. A live page can be blank because it is inactive, there are no reminders on that page, or an upstream request failed. Check the terminal for errors.
- **Images stop updating.** Check whether the host is asleep and whether the process is still running. The display may keep its last cached image until it can fetch a fresh one.

## Data and attribution

- [Hebcal](https://www.hebcal.com/home/developer-apis) provides Shabbos times, the weekly reading, the Jewish calendar, and local sunset.
- [Zmanim by Amud - getamud.com](https://getamud.com/) provides the daily davening changes.
- This is an independent project for compatible GLANCE displays.

## Questions and contributions

[Open a GitHub issue](https://github.com/jacobneuer/shabbos-times-for-glance/issues/new) to reach the maintainer, ask a question, report a bug, or suggest a feature. For a bug, include your GLANCE model, panel width, Python version, and steps to reproduce it. Mention whether it happens in sample mode or with live data. Please leave device MAC addresses, private URLs, and credentials out of public issues.

To contribute a fix, icon, or documentation update:

1. Fork the repo and make your changes on a branch.
2. If you change a screen, run the app in sample mode at the affected widths. Include a preview PNG in the pull request so it can be reviewed at panel size.
3. [Open a pull request](https://github.com/jacobneuer/shabbos-times-for-glance/compare). Describe what changed and how you checked it. Link a related issue if there is one.

## License

The code and original pixel art are released under the [MIT License](LICENSE). Upstream calendar data remains subject to its providers' terms.
