# Panda PWR

Brings the BIQU Panda PWR smart power controller into your printer's web interface.

The Panda PWR sits between the wall socket and your printer. It switches the printer's mains
power, measures what the printer draws, and has a USB port it can switch on and off.

## What this version does

**Version 0.0.1 is the foundation only.** It installs a page, reachable from the Bespok3d app and
at `/panda-pwr/` on your printer, and a health check at `/panda-pwr/health`. It does not talk to
your Panda PWR yet and cannot switch anything.

## What is coming

1. The printer's voltage, current, power and energy use, read from the Panda PWR, on this page.
2. The Panda PWR's USB port as a switch in Fluidd and Mainsail, so a light or a small accessory can
   follow the printer.
3. Switching the printer off at the wall after a print has finished and cooled down, if you turn it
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
- This is an `experiment` release: expect it to change.

## Requirements

A Klipper printer enrolled in Bespok3d. Developed on a Snapmaker U1 with a Panda PWR V2; the Panda
PWR V1 is meant to work too.

## Uninstalling

Uninstall from the Bespok3d app. The page and the service are removed; your printer's power is not
touched.
