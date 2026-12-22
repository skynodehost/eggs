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

## FiveM: automatic setup

`egg-fivem.json` sets every new FiveM server up by itself. There is no txAdmin setup wizard and no PIN.

- **The install deploys a txAdmin recipe** with `fivem/skynode-deploy.py`, which is embedded in the install script. It runs the same tasks with the same variables as txAdmin's own deployer, then:
  - points txAdmin at the folder (`txData/default/config.json`),
  - makes txAdmin's owner login `owner` with a one-time password, saved in `.skynode/txadmin-login.json` so the panel's txAdmin page can show it.
- **Server type** (`FRAMEWORK`): `cfx` (CFX Default) unless changed. The panel's txAdmin page switches to ESX Legacy, QBCore, Qbox or vMenu. It makes the server's database, passes its login in the hidden `SN_DB_*` variables and reinstalls. Each type gets its own folder (`txData/ESXLegacy.base`, ...). A folder that is replaced is renamed with the date, never deleted.
- **Startup** passes txAdmin `TXHOST_FXS_PORT` (the game port), `TXHOST_MAX_SLOTS` (the plan's players) and `TXHOST_PROVIDER_NAME=Skynode`.
- **A key set on the Startup page works too.** txAdmin starts the game server from its own folder's `server.cfg`, which ignores the Startup page. The install writes `.skynode/license-sync.sh`, and the startup runs it before every start: it copies a valid `FIVEM_LICENSE` into that `server.cfg` and turns autostart on.
- **No license key, no autostart.** txAdmin only starts the game server by itself when `FIVEM_LICENSE` is a real key. Otherwise it would retry every few seconds until Cfx.re blocks the address. Saving the key on the panel turns autostart on.
- GitHub downloads use codeload, not GitHub's API, which allows 60 calls an hour per address. QBCore alone downloads about 70 repositories.

After changing `fivem/skynode-deploy.py`, rebuild the egg: `python panelv2/fivem/build-egg.py`.

Tested on panelv2. Each takes about a minute:

| Type | Database tables | Size |
| --- | --- | --- |
| CFX Default | none | 0.6 MB |
| ESX Legacy | 24 | 69 MB |
| QBCore | 24 | 163 MB |
| Qbox | 34 | 133 MB |
