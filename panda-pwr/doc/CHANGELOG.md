# Changelog

## 0.1.0

The first release. It brings BIQU's Panda PWR smart power controller into your printer's web
interface, and it works with the Panda PWR V2, with a V1 on BIQU's own firmware and with a V1 on the
DragonPWR community firmware. The plugin finds out by itself which one you have. All three were
checked on real hardware.

- **Live readings on the plugin's page:** voltage, current, power, the energy used, and whether the
  printer's power and the USB ports are on. A reading that stops arriving is marked as not current,
  and a Panda PWR that cannot be reached is said plainly, with the reason.
- **The USB ports as switches in Fluidd and Mainsail**, locked while a print runs, so a light or a
  small accessory can follow the printer. On a DragonPWR, the USB-A port, with an optional control
  token.
- **A history of the readings**, one row a minute, kept for as many days as you choose, with charts
  for the last hour, 6 hours, 24 hours or 7 days. It can also be fetched as JSON or scraped by
  Prometheus, for Grafana and similar tools.
- **A V2 with High Security on is said plainly.** Logging in to one is an experiment, off by
  default: turn on "Log in with High Security on" in the plugin's settings, then enter the Panda
  PWR's password once on the plugin's page. Only a key made from the password is kept.

It never switches the printer's own power. The Panda PWR feeds the printer's computer, so cutting
it during a print could damage the printer. Switching the printer off safely after a print comes in
a later version, and only if you turn it on.

The plugin is published in the testing channel. The history before this release, 0.0.1 to 0.0.21,
is in the repository as
[`CHANGELOG_DEV.md`](https://github.com/Bespok3d/panda-pwr/blob/main/CHANGELOG_DEV.md).
