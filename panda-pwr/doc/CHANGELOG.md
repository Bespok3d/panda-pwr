# Changelog

## 0.2.0

**Power off after print**, an experiment and off by default. When you turn it on in the plugin's
settings, the Panda PWR switches the printer off after a print, the way you would switch it off
yourself. The printer has no shutdown of its own, so this is how it is switched off anyway; the
plugin only makes sure it happens at a quiet moment.

- After a print completes (and, if you choose, after a cancelled or failed one), it waits a few
  minutes with a Cancel button on the plugin's page. A new print in that time keeps the printer on.
- Then it waits for every heater to cool below the temperature you set and for the printer to be
  idle, writes everything pending to the printer's storage, and arms the Panda PWR's own countdown,
  60 seconds by default. The Panda PWR switches the printer off when it ends.
- The countdown is counted as armed or cancelled only once the Panda PWR's own readings show it,
  from the same connection the command went to, and both arm and cancel only on the Panda PWR it
  was armed on: if you change the Panda PWR's address in the settings meanwhile, the other one is
  never armed, and its readings never end a countdown running on the first. A print starting, the printer moving or a heater
  being switched on, Moonraker not answering, the plugin being stopped or a Cancel on the page all
  cancel it. A cancel that is not confirmed is tried again until it is, and the page says the
  printer may still switch off meanwhile. If anything is in doubt, the printer stays on, and the page
  says why.
- Once armed, the countdown runs on the Panda PWR itself: if the plugin loses contact with it in
  that last minute, it still switches the printer off when it ends. The README says more.
- The page shows the last power-off, how it ended and when.
- While it is on, a countdown found running on the Panda PWR when the plugin starts is cancelled,
  because the Panda PWR keeps a countdown through a power cut and would otherwise switch the printer
  off again while it starts up. If that countdown was the plugin's own, the power-off starts over
  from the waiting minutes. A countdown the plugin itself armed is cancelled at start even if you
  have turned the setting off since.
- After the Panda PWR has switched the printer off, a power cut in your home switches it on again:
  both Panda PWR models turn their output back on when power returns.

On a Panda PWR V2 and a V1 on BIQU's firmware. A V1 on DragonPWR has no countdown the plugin knows
yet, and the page says so.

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
