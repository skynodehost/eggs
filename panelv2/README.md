# Panel v2 eggs (x86)

Exports from the panel v2 test panel (panelv2.skynode.pro, node Test-01, x86_64).
Most come from the official Pterodactyl egg catalog. Each one was installed and
started on a test server in December 2026, and the fixes below were added. Import
them on a v2 panel through Admin → Eggs → Import.

## Fix in every SteamCMD egg

A freshly downloaded SteamCMD often fails its first download with
`ERROR! Failed to install app ... (Missing configuration)` and exit code 8. On the
test machine this happened on about half of all first installs. Each install script
now tries the download up to three times. The second try has always worked. Look for
`# Skynode: retry SteamCMD`. Palworld (`../palworld`) has the same fix.

## Game-specific fixes

| Egg | Problem | Fix |
| --- | --- | --- |
| Ark: Survival Evolved | The startup command uses a shell function, which the `games:source` image cannot run | Image `ghcr.io/pelican-eggs/steamcmd:debian` |
| 7 Days To Die | Epic crossplay login fails (EOS `AuthInvalidToken`) and the server never starts | New "Crossplay" setting, off by default. Off writes a Steam-only `platform.cfg` at every start |
| Project Zomboid | The game asks for an 8 GB Java heap, so a smaller plan's server gets killed for using too much memory during startup | At startup the heap is set to the plan's memory minus about 15% |
| The Isle | No `steam_appid.txt`, so Steam fails to start ("AppId: 0"). The ready text "Session started succesfully!" no longer appears, so the panel showed "starting" forever | Writes the file at startup (376210). Also treats "Load map complete" as ready |
| Sons Of The Forest | Crashes in Wine during its own internet reachability test | That test is skipped by default (`SKIP_TESTS=true`). Default image is production's `ghcr.io/parkervcp/yolks:wine_latest` |
| FiveM | Off by default, so customers ran a bare server.cfg without txAdmin | txAdmin is on by default (`TXADMIN_ENABLE=1`). It needs a second port for its web page: the panel's txAdmin page sets `TXHOST_TXA_PORT` with one click |
| NeoForge | Current NeoForge needs Java 25 | `java_25` is now the default image |
| tshock | Current tShock needs .NET 9 | `dotnet_9` is now the default image |

The Isle's startup command contains the game's own Epic client ID and secret. Every
Isle server uses the same values, and they come from the upstream egg; they are not a
Skynode key. Its RCON and queue ports both default to 44000: give each server its own
queue port.

Sons Of The Forest uses about 6.4 GB of memory while idle, so sell it with 8 GB or more.

## Discord bot hosting

Tagged `discord-bot` on the test panel. Each one was tested with a small bot that loads
the usual Discord library and keeps running.

| Egg | Default | Test |
| --- | --- | --- |
| node.js generic | Node.js 24 | discord.js 14 |
| Bun | Bun latest | discord.js 14 |
| python generic | Python 3.13 | discord.py 2.7 (from `requirements.txt`) |
| Generic Java | Java 21, `bot.jar` | Plain Java app (JDA bots start the same way) |

Fixes to the official eggs:
- All four had placeholder ready text ("change this text"), so bots stayed "starting"
  forever. They now count as running once the container launches the bot.
- node.js generic: the check `[[ "${MAIN_FILE}" == "*.js" ]]` never matches, so every bot
  ran through `ts-node`, which crashes on Node 24. It now uses `node` unless the file ends
  in `.ts`.

## Games that need something from the customer

| Egg | Needs |
| --- | --- |
| FiveM, RedM | A Cfx.re license key |
| BeamMP | A BeamMP auth key |
| Hytale | A one-time device login in the console |
| Don't Starve Together | A Klei cluster token |
| Unturned | A Steam game server login token (GSLT) to be listed publicly |
| Minecraft (Fabric, Purpur, NeoForge, Paper) | Accepting the Minecraft EULA |
| Discord bots | Their own code and bot token |
