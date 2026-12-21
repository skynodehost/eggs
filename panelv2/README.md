# Panel v2 eggs (x86)

Exports from the panel v2 test panel (panelv2.skynode.pro, node Test-01, x86_64).
Most come from the official Pterodactyl egg catalog. Each one was installed and
started on a test server in December 2026, and the fixes below were added. Import
them on a v2 panel through Admin → Eggs → Import.

## Fix in every SteamCMD egg

A freshly downloaded SteamCMD fails its first `app_update` with
`ERROR! Failed to install app ... (Missing configuration)`. On the test machine this
happened on about one in three first installs (ARK, Valheim, Don't Starve Together,
Project Zomboid, Windrose, Unturned). Each install script now runs SteamCMD once by
itself before the download, so that it can update itself first. The line is marked
`# Skynode: warm up SteamCMD`.

## Game-specific fixes

| Egg | Problem | Fix |
| --- | --- | --- |
| Ark: Survival Evolved | The startup command uses a shell function, which the `games:source` image cannot run | Image `ghcr.io/pelican-eggs/steamcmd:debian` |
| Project Zomboid | The game's `ProjectZomboid64.json` asks for an 8 GB Java heap, so a smaller plan's server gets killed for using too much memory during startup | At startup the heap is set to the plan's memory minus about 15% |
| The Isle | No `steam_appid.txt`, so Steam fails to start ("AppId: 0") | Written at startup (376210) |
| Sons Of The Forest | Crashes on `wine_latest` (Wine page fault) | `wine_staging` is now the default image |
| NeoForge | Current NeoForge needs Java 25 | `java_25` is now the default image |
| tshock | Current tShock needs .NET 9 | `dotnet_9` is now the default image |
| 7 Days To Die | Epic crossplay login fails (EOS `AuthInvalidToken`) | Not fixed in the egg. Turn crossplay off in `platform.cfg` |

The Isle's startup command contains the game's own Epic client ID and secret. Every
Isle server uses the same values, and they come from the upstream egg; they are not a
Skynode key.

## Games that need something from the customer

| Egg | Needs |
| --- | --- |
| FiveM, RedM | A Cfx.re license key |
| BeamMP | A BeamMP auth key |
| Hytale | A one-time device login in the console |
| Don't Starve Together | A Klei cluster token |
| Unturned | A Steam game server login token (GSLT) to be listed publicly |
| Minecraft (Fabric, Purpur, NeoForge, Paper) | Accepting the Minecraft EULA |

Palworld is in its own pull request, with the Skynode status helper.
