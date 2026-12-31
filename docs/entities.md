# Entities

Each stop you add becomes one device with seven entities. This page uses a stop named Broadway. Yours have the name of your own stop.

| Entity | State | Example ID |
|---|---|---|
| Next bus 1, 2 and 3 ETA | Minutes until the bus arrives | `sensor.broadway_next_bus_1_eta` |
| Next bus 1, 2 and 3 location | The last GPS position of the same bus, for maps | `device_tracker.broadway_next_bus_1_location` |
| Live data | On while live MTC data is working | `binary_sensor.broadway_live_data` |

Bus 1 is always the next to arrive. Once it has passed, the others move up.

An ETA is "Unknown" when there are not enough live buses to fill it, and "Unavailable" while live data is down.

## Attributes

To see these for one of your buses, open the entity, then select the three dots and **Details**.

### On both the ETA and the location

| Attribute | What it is | Example |
|---|---|---|
| `route` | Route number | `5C` |
| `bus_type` | Type of bus, as in the colour table below | `Ordinary` |
| `fleet_number` | MTC's own number for the bus | `L1111` |
| `estimated_speed_kmh` | Average speed between the last two GPS reports | `16` |
| `gps_age_minutes` | How old the GPS position is | `2` |
| `stale` | True if the position is over 10 minutes old | `false` |

### Only on the ETA

| Attribute | What it is | Example |
|---|---|---|
| `destination` | Where the bus ends its trip | `Taramani Bus Terminus` |
| `plate` | Number plate | `TN01AN5260` |
| `predicted_time` | When the bus should arrive | `2026-12-31T17:30:00+05:30` |
| `delay_minutes` | How late the bus is, compared with its timetable | `4` |
| `stop_id` | Which of the stop's IDs the bus is coming to | `SM3` |
| `trip_id` | Reclaim's ID for the trip | |

An attribute can be empty when Reclaim does not know it.

Speeds are **estimates**. MTC does not send them, so each one is an average between two GPS reports, which are usually about 3 minutes apart. It is not how fast the bus is going right now.

## Colours

Map markers and the [dashboard card](../README.md#see-your-buses-on-a-dashboard) use the colours of [Reclaim's map](https://mtc.reclaimchennai.city/), except blue.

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

## Use them in a card or message

For example, this template:

```jinja
{% set bus = 'sensor.broadway_next_bus_1_eta' %}
{{ state_attr(bus, 'route') }} in {{ states(bus) }} min, {{ state_attr(bus, 'plate') }}
```

shows `5C in 8 min, TN01AN5260`. You can try your own in Home Assistant's **Developer tools**, under **Template**.

For full automations, see [examples to copy](alerts.md#examples-to-copy).
