# Changelog

## 0.1.0-beta.1

- Project structure and automatic checks
- Reclaim client with a limit of 30 requests a minute
- Add a stop by name, with ETA sensors for its next three live buses
- Bus locations with GPS age, and a "Live data" sensor that reports outages
- Settings for routes, stop IDs and refresh interval, which can be changed later
- Destinations from Reclaim's route list, and no buses that end their trip at the stop
- A "Going to" setting that shows only buses that stop where you are going
- Stop names that follow their settings, unless you rename them
- A ready-made alert for when a bus is close, with its number plate
- A setup guide, including alerts on Telegram
- Route numbers on map markers, in the colour of the bus type
- Estimated speed of each bus, averaged between its last two GPS reports
- An early Telegram bot that works without Home Assistant, with `/stop`, `/go`, `/bus` and `/nearby` commands
- `/go` with only where you are going, which starts from the stops around you
- Guides with pictures and real example answers
- A ready-made dashboard card with a map, estimated speeds, number plates and a colour legend
- Buses at stops such as Guindy B.T., where another stop is close by, are no longer missing
