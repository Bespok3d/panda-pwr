# Panda PWR

Brings the BIQU Panda PWR smart power controller into your printer's web interface.

The Panda PWR sits between the wall socket and your printer. It switches the printer's mains
power, measures what the printer draws, and has a USB port it can switch on and off.

## What this version does

**Version 0.0.2 shows your Panda PWR's live readings.** Its page, reachable from the Bespok3d app
and at `/panda-pwr/` on your printer, shows the voltage, current, power and energy used, and whether
the printer's power and the USB ports are on. It refreshes every few seconds. A reading that has
stopped arriving is marked as not current, and a Panda PWR that cannot be reached is said to be
unreachable, with the reason.

It only reads. Nothing in this version can switch anything.

| Your Panda PWR | What you get |
| --- | --- |
| V2 | Live readings |
| V1 on BIQU's own firmware | Live readings (tested against a pretend device so far) |
| V1 on the community firmware | Recognized and named, not read yet |

The plugin finds out which one you have by itself. The energy figure of a V1 is shown in kWh, which
is still to be confirmed on a real V1.

`/panda-pwr/status` gives the same as JSON, and `/panda-pwr/health` says whether the service runs.

## Setting it up

1. Find the Panda PWR's IP address, in your router or on the Panda PWR's own page.
2. Reserve that address for it in your router, so it does not change.
3. Enter it as **Panda PWR address** in this plugin's settings in the Bespok3d app.

Use the IP address, not a name ending in `.local`: many printers, the Snapmaker U1 among them,
cannot look those up.

## What is coming

1. The Panda PWR's USB ports as switches in Fluidd and Mainsail, so a light or a small accessory
   can follow the printer.
2. Switching the printer off at the wall after a print has finished and cooled down, if you turn it
   on.

## Your printer's power is never cut while it runs

The Panda PWR feeds the printer's own computer. Cutting its power while it runs can damage what the
printer is writing to its storage. So this plugin never offers an "off" button for the printer's
power, in Fluidd, in a macro or on its own page. The only way it will ever switch the printer off is
the after-print option above: the printer shuts down cleanly first, and the Panda PWR cuts the power
afterwards. If anything about that is in doubt, the printer stays on.

## Good to know

- Out of the box the Panda PWR's own web interface has no password: anything on your network can
  switch it. The V1 has no way to add one; the V2 has a "High Security" switch in its Settings. Keep
  it on a network you trust.
- With High Security off, a V2 sends your Wi-Fi password to anything on your network that connects
  to it. This plugin keeps only the readings and the firmware version from that message and drops
  the rest at once: it is never logged, stored or shown. Whether the plugin still works with High
  Security on has not been tried yet.
- This is an `experiment` release: expect it to change.

## Requirements

A Klipper printer enrolled in Bespok3d. Developed on a Snapmaker U1 with a Panda PWR V2; the Panda
PWR V1 is meant to work too.

## Uninstalling

Uninstall from the Bespok3d app. The page and the service are removed; your printer's power is not
touched.
