# FlashForge 3D Printer

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

[![hacs][hacsbadge]][hacs]

For newer printers, check out this repo:
https://github.com/Parallel-7/ff-5mp-hass or
https://gitlab.com/GhostTypes/ff-5mp-hass


# About
_Integration to integrate with [FlashForge 3D printers][flashforge]._

**This integration will set up the following platforms.**

Platform | Description
-- | --
`sensor` | Show info from your 3d printer. <ul><li>temp sensors (bed and all extruders)</li><li>Print progress</li><li>Printer status</li><li>Estimated remaining time and end of the print</li></ul>
`camera` | Printer camera if exists.

# Installation
## Manual installation process.
1. Using the tool of choice open the directory (folder) for your HA configuration (where you find `configuration.yaml`).
1. If you do not have a `custom_components` directory (folder) there, you need to create it.
1. In the `custom_components` directory (folder) create a new folder called `flashforge`.
1. Download _all_ the files from the `custom_components/flashforge/` directory (folder) in this repository.
1. Place the files you downloaded in the new directory (folder) you created.
## Install through HACS
1. Add this repo as a custom repo in HACS by clicking on the three dots in the right corner in HACS
1. Select "custom repositories" and add "joseffallman/hass_flashforge" as a integration category.
1. Restart Home Assistant

## Configuration is done in the UI
1. In the HA UI go to "Configuration" -> "Integrations" click "+" and search for "FlashForge"
<!---->

## Options
The polling interval can be changed in the options of the integration (default 60 s). Some printer firmwares (e.g. Creator 3 V1.4.8, Adventurer 3) stop accepting network connections after many requests until the printer is restarted. A longer interval makes that less likely.

The printer accepts only one network connection at a time. The integration connects for each update and disconnects right away, so FlashPrint can still connect.

## Remaining time
The printers don't report a remaining time, so it's estimated from the progress rate of the last 5 % once 10 % are done. Time before the first progress (heating up) and pauses doesn't count. The `Job Remaining` sensor has attributes that show why there is no estimate (yet).

## Diagnostics
If something doesn't work, download the diagnostics from the three dots menu of the integration and attach the file to your issue. It has the values the integration read from the printer. Serial number, IP address, MAC address and the names of the printer and files are left out. Home Assistant adds its version, the system type, the time zone and the installed custom integrations.


# Contributions are welcome!

If you want to contribute to this please read the [Contribution guidelines](CONTRIBUTING.md)

***

[flashforge]: https://github.com/joseffallman/hass_flashforge
[commits-shield]: https://img.shields.io/github/commit-activity/y/joseffallman/hass_flashforge.svg?style=for-the-badge
[commits]: https://github.com/joseffallman/hass_flashforge/commits/main
[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[exampleimg]: example.png
[license-shield]: https://img.shields.io/github/license/joseffallman/hass_flashforge.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/joseffallman/hass_flashforge.svg?style=for-the-badge
[releases]: https://github.com/joseffallman/hass_flashforge/releases
