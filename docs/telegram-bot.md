# Telegram bot commands

The bot shows live MTC buses in Telegram, without Home Assistant.

> **There is no public bot yet.** Nobody has tried it on real Telegram so far. To use it, [run your own](../mtc_bot/README.md).

| You want to know | Send |
|---|---|
| Every bus coming to a stop | [`/stop Velachery`](#stop-velachery) |
| Only the buses between two stops | [`/go Adyar B.T. to Velachery`](#go-adyar-bt-to-velachery) |
| Which buses go there from where you are | [`/go Velachery`](#go-velachery) |
| Where the buses on a route are | [`/bus 91R`](#bus-91r) |
| What is around you | [`/nearby`](#nearby) |

The answers below are real ones from the evening of 31 December 2026, made with live data and a simulated Telegram. Longer ones are shortened where you see "…". Those with buses were refreshed after a few minutes, so that some speeds are known.

## `/stop Velachery`

Shows the next five live buses at a stop. If several stops match the name, you choose one with a button.

> **You:** /stop Broadway
>
> **Bot:** Which stop do you mean?
>
> `Broadway` `Broadway Theatre` `Broadway Loyer Square` `Broadway Flower Bazzar`
>
> **You press:** `Broadway`
>
> **Bot:** **Broadway**
>
> **242** to Redhills Bus Terminus: **due now**<br>
> Electric, estimated speed 5 km/h<br>
> Number plate TN01BV3775
>
> **17D** to K.K. Nagar: **2 min**<br>
> Ordinary<br>
> Number plate TN01AN4077
>
> **42** to Periyar Nagar B.T.: **5 min**<br>
> Ordinary, estimated speed 9 km/h<br>
> Number plate TN01AN2107
>
> **15G** to MMDA Colony Road Junction: **8 min**<br>
> Deluxe<br>
> Number plate TN01AN4001
>
> Updated at 17:22. Times and speeds are estimates.<br>
> Live bus data: MTC, via reclaim.city
>
> `Refresh`

Press **Refresh** to update the answer. An estimated speed needs two GPS reports from the bus, so it often appears only after a few minutes.

## `/go Adyar B.T. to Velachery`

Shows only the buses that go from one stop to the other without a change. Send the stop where you get on first, then **to**, then where you are going. A bus that goes further is shown too, with its own final stop.

> **You:** /go Guindy to Velachery
>
> **Bot:** Which trip do you mean? If yours is missing, use a longer name.
>
> `Guindy B.T. to Velachery` `Guindy B.T. to Velachery Railway Station` …
>
> **You press:** `Guindy B.T. to Velachery`
>
> **Bot:** **Guindy B.T.** to **Velachery**
>
> **570S** to Siruseri I.T. Park: **1 min**<br>
> Electric AC<br>
> Number plate TN01BW8435
>
> **M70** to Thiruvanmiyur: **4 min**<br>
> Low floor, estimated speed 18 km/h<br>
> Number plate TN01AN4546
>
> **570ET** to Thiruporur Bus Stand: **4 min**<br>
> Low floor, estimated speed 18 km/h<br>
> Number plate TN01AN5707
>
> **D70** to Velachery: **11 min**<br>
> Electric AC, estimated speed 7 km/h<br>
> Number plate TN01BY2264
>
> …
>
> Updated at 17:29. Times and speeds are estimates.<br>
> Live bus data: MTC, via reclaim.city
>
> `Refresh`

Here, only the D70 ends at Velachery. The others stop there and go further.

## `/go Velachery`

The same, when you don't know the name of the stop you are at. Send only where you are going, and the bot asks for your location. It offers the closest stops first, with how far away they are.

> **You:** /go Velachery
>
> **Bot:** Press the button below to share where you are. …
>
> **You press:** `Share my location`
>
> **Bot:** Which trip do you mean? If yours is missing, use a longer name.
>
> `Guindy B.T. (10 m) to Velachery` `Guindy Metro Station (200 m) to Velachery` `Guindy Railway Station (250 m) to Velachery` …
>
> **You press:** `Guindy B.T. (10 m) to Velachery`
>
> **Bot:** **Guindy B.T.** to **Velachery**
>
> **570S** to Siruseri I.T. Park: **1 min**<br>
> Electric AC<br>
> Number plate TN01BW8435
>
> **M70** to Thiruvanmiyur: **4 min**<br>
> Low floor, estimated speed 18 km/h<br>
> Number plate TN01AN4546
>
> …

- It works on a phone, in a direct chat with the bot. In a group, send both stops instead.
- Share your location within 10 minutes. After that, the bot shows what is around you, as with `/nearby`.
- The bot does not save your location. See [privacy](../mtc_bot/README.md#privacy-and-fair-use).

## `/bus 91R`

Shows where the live buses on a route are, for each direction.

> **You:** /bus 5C
>
> **Bot:** **Route 5C**
>
> To **Royapuram B.T.**<br>
> • Near Westly School Royapettah, 2 min ago, TN01BW9310<br>
> • Near CIT Colony, 2 min ago, TN01AN5411<br>
> • Near Kotturpuram, 2 min ago, TN01BW9354
>
> To **Taramani Bus Terminus**<br>
> • Near Tidel Park, 2 min ago, TN01BW9379<br>
> • Near Gopalapuram, 2 min ago, TN01AN5260
>
> Updated at 17:17. Times and speeds are estimates.<br>
> Live bus data: MTC, via reclaim.city
>
> `Refresh`

"2 min ago" is when the bus last sent its position, so it has probably moved since.

## `/nearby`

Asks for your location, then shows the closest live buses, with a button for each stop around you. Like the short `/go`, it needs a phone and a direct chat.

> **You:** /nearby
>
> **Bot:** Press the button below to share where you are. …
>
> **You press:** `Share my location`
>
> **Bot:** **Buses around you**
>
> • **32A** to Tondiarpet-1 Bus Depot, 50 m away, 2 min ago, TN01BW9903<br>
> • **1CCT** to Thiruvottiyur Bus Stand, 90 m away, 2 min ago, TN01AN6405<br>
> • **32B** to Korukkupet Bus Stand, 180 m away, 4 min ago, TN01AN5456<br>
> …
>
> Press a stop below to see its next buses.
>
> `Broadway, 40 m` `High Court 2, 220 m` `Flower Bazzar, 260 m` …

## If the answer is not what you expected

| The bot says | What to do |
|---|---|
| No MTC stop matches that name | Try another spelling, or only part of the name. |
| I know of no MTC bus that goes there without a change | Try another stop nearby, or `/stop` to see every bus. The bot does not plan trips with a change. |
| Its route is not known, so check first | Reclaim does not know where this bus is going. Look at the sign on the bus. |
| Its GPS position is over 10 minutes old | The bus may be waiting at a terminus, so its time is less certain. |
| No live buses going there | A bus does run there, but none is coming now. Try another stop from the list. |
| That button is too old | Send the command again. |
| Live MTC bus data is down | Try again later. It recovers by itself. |
| Too many people are asking | Wait a minute. The bot limits its requests to Reclaim. |

Arrival times and speeds are always estimates.
