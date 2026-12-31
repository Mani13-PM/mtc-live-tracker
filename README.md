# Chennai MTC Live Tracker

See the next live MTC buses at your stop in [Home Assistant](https://www.home-assistant.io/), and get an alert when your bus is close. It needs no server or account of its own.

> **This is a beta.** It can still change, and some things are not proven yet. See [what to expect from the beta](#what-to-expect-from-the-beta).

## What you get

- The next three live buses at a stop, with their estimated arrival times
- Only the buses you can use, by route or by where you are going
- Those buses on a map, with the age of each GPS position
- An alert when a bus is close

## Before you start

- You need a running Home Assistant, version 2026.10.4 or later. If you don't have one, see [how to install it](https://www.home-assistant.io/installation/).
- Until this project is in the Home Assistant Marketplace, installing it also needs a free GitHub account.

## Install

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

| Setting | What it does |
|---|---|
| Routes | Shows only these routes. `51` does not include `51A`. |
| Going to | Shows only buses that stop at one of these places after your stop. |
| Stop IDs | A stop can have several, such as one on each side of the road. Remove any you don't use. |
| Refresh every | Buses report about every 3 minutes, so faster than 60 seconds rarely helps. |

To change the settings later, open the stop under **Settings** > **Devices & services**. You can add the same stop twice with different settings, for example one for work and one for home.

## What each stop shows

| Entity | What it shows |
|---|---|
| Next bus 1, 2 and 3 ETA | Minutes until the bus arrives, with its route, destination, number plate, bus type, estimated speed, delay and GPS age |
| Next bus 1, 2 and 3 location | The last GPS position of the same bus |
| Live data | Whether live MTC data is working |

Bus 1 is always the next to arrive. Once it has passed, the others move up.

Speeds are **estimates**. MTC does not send them, so `estimated_speed_kmh` is the average between the bus's last two GPS reports, which are usually about 3 minutes apart. It is not how fast the bus is going right now.

## See your buses on a dashboard

This card shows a map, your next buses with their estimated speeds and number plates, and what each colour means. It finds your stops by itself.

1. Go to **Settings** > **Dashboards**, select **Add dashboard** > **New dashboard from scratch**, and give it a name. The **Map** choice there cannot hold this card.
2. Open the dashboard and select the pencil in the upper-right corner.
3. Select **Add card**, then **Manual**.
4. Replace the text there with everything in [next_buses.yaml](dashboards/next_buses.yaml), then select **Save**.

Buses also appear on Home Assistant's own **Map** page, under **Devices**, but that page cannot show a legend or speeds. There, select a marker, then the three dots and **Details** to see the rest.

| Colour | Bus type |
|---|---|
| Pink | Ordinary |
| Purple | Low floor |
| Orange | Deluxe |
| Yellow | Express |
| Grey | Small bus |
| Light pink | Ladies only |
| Green | Electric, with or without AC |
| Gold | Premium |
| Blue | Not known |

These are the colours of [Reclaim's map](https://mtc.reclaimchennai.city/), except blue.

## Get an alert when your bus is close

[![Import the alert into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMani13-PM%2Fmtc-live-tracker%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmtc_live_tracker%2Fbus_is_close.yaml)

1. Select the button above, then **Preview** and **Import blueprint**.
2. Go to **Settings** > **Automations & scenes** > **Blueprints** and select **MTC bus is close**.
3. Choose your stop, how many minutes away, and when you want alerts.
4. Select **Save**.

You get one alert for each bus, as a notification in Home Assistant. To get it on your phone, install the [Home Assistant app](https://companion.home-assistant.io/) and change **What to do** to send a notification to your phone, with `{{ message }}` as the message.

Arrival times are estimates, so allow a few extra minutes to reach the stop.

### Get the alert on Telegram

This uses Home Assistant's own [Telegram bot](https://www.home-assistant.io/integrations/telegram_bot/) integration and a bot that belongs to you.

1. In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot` and follow its steps. It gives you a token and a link to your bot. The token works like a password, so don't share it.
2. Open the link to your bot and send it `/start`. Bots cannot write to you first.
3. Send any message to [@id_bot](https://t.me/id_bot). Note the number after **ID**, which is your chat ID.
4. In Home Assistant, go to **Settings** > **Devices & services** > **Add integration** and choose **Telegram bot**. Set **Platform** to **Broadcast**, which only sends messages, and enter the token.
5. On the Telegram bot page, select the three dots next to your bot, then **Add allowed chat ID**, and enter your chat ID.
6. Open your **MTC bus is close** alert. Under **What to do**, add the action **Send a notification message**, choose your Telegram chat as the target, and enter `{{ message }}` as the message.

Keep the notification that is already under **What to do** if you want both, or delete it. Telegram receives the text of each alert, which includes the name of your stop.

## More automations

To use one of these, create an empty automation, select the three dots, then **Edit in YAML**. Replace `velachery` with the name in your own entities.

Tell me when the next bus is over 10 minutes late:

```yaml
alias: Next bus is late
triggers:
  - trigger: numeric_state
    entity_id: sensor.velachery_next_bus_1_eta
    attribute: delay_minutes
    above: 10
actions:
  - action: persistent_notification.create
    data:
      message: >-
        Bus {{ state_attr('sensor.velachery_next_bus_1_eta', 'route') }} is running late.
```

Tell me when live data has been down for 5 minutes:

```yaml
alias: Live bus data is down
triggers:
  - trigger: state
    entity_id: binary_sensor.velachery_live_data
    to: "off"
    for:
      minutes: 5
actions:
  - action: persistent_notification.create
    data:
      message: Live MTC bus data is down. Arrival times are not shown.
```

## What to expect from the beta

- **Arrival times are estimates.** In a check on one morning, 85% of buses expected in 10 minutes came within 3 minutes of that time. At 20 minutes, it was 80%. Other days and stops can differ.
- **Speeds are estimates.** They are averages over the last few minutes, not live readings.
- **Phone alerts are not tested on a real phone yet.** The alert inside Home Assistant has worked in a real trial. The Telegram alert has only been tested with a simulated Telegram server. If you use either on your phone, please [tell us how it went](https://github.com/Mani13-PM/mtc-live-tracker/issues).
- **Running for several days is not tested yet.** If it stops updating, please [open an issue](https://github.com/Mani13-PM/mtc-live-tracker/issues).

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

Home Assistant sends Reclaim the stops you search for and choose. This integration sends nothing else about you, and nothing to the author.

This is an unofficial project. It is not affiliated with or endorsed by MTC or Reclaim.

Inspired by [BMTC Live Tracker](https://github.com/Adil-MohammedK/bmtcapp-ntfy) by Adil-MohammedK.

## Telegram bot, without Home Assistant

There is also a Telegram bot that answers commands such as `/stop Velachery`. It is an early test that nobody has tried on real Telegram yet, so there is no public bot to use. If you have a Telegram account and a computer that can stay on, you can help by [running your own](mtc_bot/README.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The code is under the [MIT licence](LICENSE).
