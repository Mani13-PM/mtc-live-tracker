# Alerts and automations

## Get an alert when your bus is close

[![Import the alert into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMani13-PM%2Fmtc-live-tracker%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmtc_live_tracker%2Fbus_is_close.yaml)

1. Select the button above, then **Preview** and **Import blueprint**.
2. Go to **Settings** > **Automations & scenes** > **Blueprints** and select **MTC bus is close**.
3. Choose your stop, how many minutes away, and when you want alerts.
4. Select **Save**.

For example, to hear about buses on your way to work, choose 10 minutes, from 08:00 until 09:30, Monday to Friday.

You get one alert for each bus, as a notification in Home Assistant:

<img src="images/alerts.png" width="420" alt="Two notifications titled Your bus is close, such as: Broadway: bus 242CT to Perambur B.T. in about 4 min. Number plate TN01AN6613.">

Arrival times are estimates, so allow a few extra minutes to reach the stop. To hear only about some buses, set **Routes** or **Going to** on the stop.

### On your phone

1. Install the [Home Assistant app](https://companion.home-assistant.io/) and sign in.
2. Open your alert and find **What to do**.
3. Add an action that sends a notification to your phone, with `{{ message }}` as the message.

### On Telegram

This uses Home Assistant's own [Telegram bot](https://www.home-assistant.io/integrations/telegram_bot/) integration and a bot that belongs to you.

1. In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot` and follow its steps. It gives you a token and a link to your bot. The token works like a password, so don't share it.
2. Open the link to your bot and send it `/start`. Bots cannot write to you first.
3. Send any message to [@id_bot](https://t.me/id_bot). Note the number after **ID**, which is your chat ID.
4. In Home Assistant, go to **Settings** > **Devices & services** > **Add integration** and choose **Telegram bot**. Set **Platform** to **Broadcast**, which only sends messages, and enter the token.
5. On the Telegram bot page, select the three dots next to your bot, then **Add allowed chat ID**, and enter your chat ID.
6. Open your **MTC bus is close** alert. Under **What to do**, add the action **Send a notification message**, choose your Telegram chat as the target, and enter `{{ message }}` as the message.

Keep the notification that is already under **What to do** if you want both, or delete it. Telegram receives the text of each alert, which includes the name of your stop.

### Write your own message

Under **What to do**, you can use these values:

| Value | Example |
|---|---|
| `{{ message }}` | The whole message, as above |
| `{{ stop_name }}` | `Broadway` |
| `{{ route }}` | `5C` |
| `{{ destination }}` | `Taramani Bus Terminus`, or empty if it is not known |
| `{{ minutes }}` | `8` |
| `{{ plate }}` | `TN01AN5260`, or empty if it is not known |
| `{{ fleet_number }}` | MTC's own number for the bus |

For example, `Leave now! {{ route }} is {{ minutes }} minutes away.` sends "Leave now! 5C is 8 minutes away."

## Examples to copy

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

Every value you can use is in [Entities](entities.md).
