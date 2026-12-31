# Run the Telegram bot

This bot shows live MTC buses in Telegram. It does not need Home Assistant.

> **This is an early test.** It has only been tried with a simulated Telegram, so expect rough edges. Please don't share your bot widely yet.

| Command | What it shows |
|---|---|
| `/stop Velachery` | The next live buses at a stop |
| `/go Adyar B.T. to Velachery` | Only the buses from the stop where you get on (first) to where you are going (second) |
| `/go Velachery` | The same, from the stops around you. It asks for your location first. |
| `/bus 91R` | Where the live buses on a route are |
| `/nearby` | Stops and live buses around you |

## Before you start

You need:

- A Telegram account.
- A computer that stays on while people use the bot. A Raspberry Pi with a 64-bit system works too.
- [Docker](https://docs.docker.com/get-started/get-docker/) and [Git](https://git-scm.com/downloads) on that computer.

You don't need to open any ports on your router.

## Create your bot

1. In Telegram, open [@BotFather](https://t.me/BotFather) and send `/newbot`.
2. Choose a name, then a username that ends in `bot`.
3. Copy the token from its reply. It looks like `123456789:AAExampleExampleExample`.

The token works like a password: anyone who has it controls your bot. Never post it or send it to anyone, including the author of this project. If it gets out, send `/revoke` to @BotFather for a new one.

## Start it

1. Open a terminal and download the project:

   ```bash
   git clone https://github.com/Mani13-PM/mtc-live-tracker.git
   cd mtc-live-tracker
   ```

2. In the `mtc_bot` folder, create a text file named `token.txt` with this one line, using your own token:

   ```text
   TELEGRAM_BOT_TOKEN=123456789:AAExampleExampleExample
   ```

3. Build and start the bot:

   ```bash
   docker build --tag mtc-bot --file mtc_bot/Dockerfile .
   docker run --detach --name mtc-bot --restart unless-stopped --env-file mtc_bot/token.txt mtc-bot
   ```

4. Check that it is running:

   ```bash
   docker logs mtc-bot
   ```

   The last line should say `Application started`.

5. In Telegram, open the link that @BotFather gave you and select **Start**.

The bot starts again by itself when Docker starts, for example after a restart of the computer.

## Try it

These are the checks that help most:

1. Send `/stop Velachery`. Choose a stop, then select **Refresh** after about 3 minutes. An estimated speed should appear for most moving buses.
2. Send `/go` with two stops you know. Are the buses the right ones? On your phone, also try `/go` with only where you are going.
3. Send `/bus` with a route you know. Are the places believable?
4. On your phone, send `/nearby` and share your location. Are the stops and distances right?

Then [tell us how it went](https://github.com/Mani13-PM/mtc-live-tracker/issues), even if everything worked. The issue is public, so leave out your token, your location and screenshots that show where you live.

## Update or stop it

To update, run these in the `mtc-live-tracker` folder:

```bash
git pull
docker build --tag mtc-bot --file mtc_bot/Dockerfile .
docker rm --force mtc-bot
docker run --detach --name mtc-bot --restart unless-stopped --env-file mtc_bot/token.txt mtc-bot
```

To stop it for good, run `docker rm --force mtc-bot`. To delete the bot from Telegram too, send `/deletebot` to @BotFather.

## If something looks wrong

Run `docker logs mtc-bot` and look at the last lines.

| What you see | What to do |
|---|---|
| `Set TELEGRAM_BOT_TOKEN` | The token is missing. Check `mtc_bot/token.txt`. |
| `Telegram does not accept this TELEGRAM_BOT_TOKEN` | Copy the token from @BotFather again, without spaces or quotes. |
| `terminated by other getUpdates request` | The same token is running somewhere else. Stop one of them. |
| `Cannot reach Reclaim` | Reclaim or your internet connection is down. The bot recovers by itself. |
| The bot answers "Too many people are asking" | It has reached its limit of 30 requests a minute to Reclaim. Wait a minute. |

After changing `token.txt`, run `docker rm --force mtc-bot`, then the `docker run` command again.

## Privacy and fair use

- The bot does not save messages, locations or who uses it. Its log has only technical messages, without your token.
- After the short `/go`, it keeps where you are going in memory until you share your location. Nothing is written to disk.
- For `/nearby` and the short `/go`, it sends Reclaim the location rounded to about 100 metres. Telegram itself also sees every message to the bot.
- Live data comes from MTC through [reclaim.city](https://reclaim.city/), a free service that its team pays for. Please don't raise the limit of 30 requests a minute.

This is an unofficial project. It is not affiliated with or endorsed by MTC or Reclaim.
