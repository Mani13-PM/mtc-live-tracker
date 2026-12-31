# Chennai MTC Live Tracker

[![Checks](https://github.com/Mani13-PM/mtc-live-tracker/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Mani13-PM/mtc-live-tracker/actions/workflows/checks.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)
![Status: beta](https://img.shields.io/badge/status-beta-orange)

See the next live MTC buses at your stop in Chennai: when they arrive, where they are, and which bus to look for. Use it in [Home Assistant](https://www.home-assistant.io/), or run it as a Telegram bot.

<img src="https://raw.githubusercontent.com/Mani13-PM/mtc-live-tracker/main/docs/images/dashboard-card.png" width="420" alt="A map of Chennai with three buses marked by route number. Below it, each bus with its destination, minutes, type, estimated speed and number plate, then what each colour means.">

*The dashboard card in Home Assistant, with live buses at Broadway on 31 December 2026. Map: OpenStreetMap.*

> **This is a beta.** It can still change, and some things are not proven yet. See [what to expect](#what-to-expect-from-the-beta).

## Choose how to use it

| | Home Assistant | Telegram bot |
|---|---|---|
| **Good for** | A dashboard, a map and alerts at home | Asking about any stop from your phone |
| **You need** | Home Assistant 2026.10.4 or later | A Telegram account, and a computer that stays on |
| **Shows** | The next three buses at the stops you add | The next five buses at any stop, or between two stops |
| **Alerts when a bus is close** | Yes | Not yet |
| **Tested** | In a real Home Assistant | Only with a simulated Telegram so far |
| **Start here** | [Install it](#install-it-in-home-assistant) | [See the commands](docs/telegram-bot.md), then [run it](mtc_bot/README.md) |

They work separately, so you don't need both.

## Install it in Home Assistant

If you don't have Home Assistant yet, see [how to install it](https://www.home-assistant.io/installation/). Until this project is in the Home Assistant Marketplace, you also need a free GitHub account.

### Home Assistant 2026.11 or later

1. Go to **Settings** > **Marketplace**.
2. In the upper-right corner, select **Add from link**.
3. Enter `https://github.com/Mani13-PM/mtc-live-tracker` and select **Add**.
4. If Home Assistant asks you to connect GitHub, follow the steps it shows.
5. Open **Chennai MTC Live Tracker** in the list and select **Install**.
6. If Home Assistant asks for a restart, restart it.

### Home Assistant 2026.10

You need [HACS](https://hacs.xyz/).

1. In HACS, select the three dots in the top right corner, then **Custom repositories**.
2. Add `https://github.com/Mani13-PM/mtc-live-tracker` with the type **Integration**.
3. Open **Chennai MTC Live Tracker** in the list and download it.
4. Restart Home Assistant.

## Add your stop

1. Go to **Settings** > **Devices & services** and select **Add integration**.
2. Search for **Chennai MTC Live Tracker**.
3. Type the name of your stop, such as `Velachery`, and choose it from the matches.
4. Choose the settings. You can leave them all as they are.

<img src="https://raw.githubusercontent.com/Mani13-PM/mtc-live-tracker/main/docs/images/stop-settings.png" width="420" alt="The settings for a stop: Routes, Going to, Stop IDs and Refresh every.">

| Setting | What it does | Example |
|---|---|---|
| Routes | Shows only these routes. | `51` shows 51, but not 51A. |
| Going to | Shows only buses that stop at one of these places after your stop. | `Thiruvanmiyur` also shows a bus that goes further. |
| Stop IDs | A stop can have several, such as one on each side of the road. | Remove any you don't use. |
| Refresh every | How often to ask for new data. | Buses report about every 3 minutes, so faster than 60 seconds rarely helps. |

To change the settings later, open the stop under **Settings** > **Devices & services**. You can add the same stop twice with different settings, for example one for work and one for home.

## See your buses on a dashboard

The card in the picture above finds your stops by itself.

1. Go to **Settings** > **Dashboards**, select **Add dashboard** > **New dashboard from scratch**, and give it a name. The **Map** choice there cannot hold this card.
2. Open the dashboard and select the pencil in the upper-right corner.
3. Select **Add card**, then **Manual**.
4. Replace the text there with everything in [next_buses.yaml](dashboards/next_buses.yaml), then select **Save**.

The colours show the type of bus, as on [Reclaim's map](https://mtc.reclaimchennai.city/). Blue means that the type is not known.

Buses also appear on Home Assistant's own **Map** page, under **Devices**, but that page cannot show a legend or speeds.

## Get an alert when your bus is close

[![Import the alert into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMani13-PM%2Fmtc-live-tracker%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmtc_live_tracker%2Fbus_is_close.yaml)

You get one message for each bus, such as:

> **Your bus is close**<br>
> Broadway: bus 242CT to Perambur B.T. in about 4 min. Number plate TN01AN6613.

[Set up the alert](docs/alerts.md), which can also go to your phone or Telegram.

## More guides

| Guide | What is in it |
|---|---|
| [Alerts and automations](docs/alerts.md) | Alerts on your phone and Telegram, and examples to copy |
| [Entities](docs/entities.md) | Every value you can use in your own cards and automations |
| [Telegram bot commands](docs/telegram-bot.md) | What `/stop`, `/go`, `/bus` and `/nearby` do, with real answers |
| [Run the Telegram bot](mtc_bot/README.md) | How to create and start your own bot |
| [Contributing](CONTRIBUTING.md) | How the code works, and how to change it |
| [Changelog](CHANGELOG.md) | What each version adds |

## What to expect from the beta

- **Arrival times are estimates.** In a check on one morning, 85% of buses expected in 10 minutes came within 3 minutes of that time. At 20 minutes, it was 80%. Other days and stops can differ.
- **Speeds are estimates.** They are averages over the last few minutes, not live readings.
- **Phone alerts are not tested on a real phone yet.** The alert inside Home Assistant has worked in a real trial. The Telegram alert has only been tested with a simulated Telegram server. If you use either on your phone, please [tell us how it went](https://github.com/Mani13-PM/mtc-live-tracker/issues).
- **Running for several days is not tested yet.** If it stops updating, please [open an issue](https://github.com/Mani13-PM/mtc-live-tracker/issues).
- **The Telegram bot has not been tried on real Telegram yet.** There is no public bot to use. If you can run one, [you can help](mtc_bot/README.md#try-it).

## If something looks wrong

| What you see | Why |
|---|---|
| An ETA is "Unknown" | Fewer than three live buses match your settings. |
| ETAs are "Unavailable" and Live data is off | Reclaim or the MTC feed is down. It recovers by itself. |
| `stale` is true | The bus has not reported its position for over 10 minutes. It may be waiting at a terminus. |
| `estimated_speed_kmh` is empty | It needs two recent GPS reports from the bus, so it can take a few minutes. |
| A bus has no destination | Reclaim does not know its trip. It is still shown, even with "Going to" set. |
| A bus you can see on the road is missing | Not every bus sends its position, or Reclaim could not match it to a route. |
| No alerts just after saving or restarting | The alert can wait up to 5 minutes before it starts again. |

If that doesn't help, [open an issue](https://github.com/Mani13-PM/mtc-live-tracker/issues).

## Data, privacy and credits

Live bus data: MTC, via [reclaim.city](https://reclaim.city/), a free service that its team pays for. One installation never sends more than 30 requests a minute, and usually far fewer.

Home Assistant sends Reclaim the stops you search for and choose. This integration sends nothing else about you, and nothing to the author. For the Telegram bot, see [its privacy notes](mtc_bot/README.md#privacy-and-fair-use).

This is an unofficial project. It is not affiliated with or endorsed by MTC or Reclaim.

Inspired by [BMTC Live Tracker](https://github.com/Adil-MohammedK/bmtcapp-ntfy) by Adil-MohammedK. The code is under the [MIT licence](LICENSE).
