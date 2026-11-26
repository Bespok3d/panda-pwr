# Changelog

## 0.0.3

When a Panda PWR stops sending readings, the page now says so at the top instead of still saying
"Reading the Panda PWR." above readings it has marked as old, and the plugin gives up on the silent
connection after 30 seconds instead of 60, so a Panda PWR that lost its power is reported as not
reachable about half a minute sooner. Both were seen on a real Panda PWR V2 taken off the mains.

## 0.0.2

Live readings. Enter your Panda PWR's IP address in this plugin's settings, and its page shows the
voltage, current, power and energy used, and whether the printer's power and the USB ports are on,
refreshed every few seconds. A reading that stops arriving is marked as not current, and a Panda PWR
that cannot be reached is said to be unreachable, with the reason.

The plugin finds out by itself which Panda PWR it is talking to: a V2, a V1 on BIQU's firmware, or a
V1 on the community firmware. The V2 and the V1 on BIQU's firmware are read. The community firmware
is recognized and named but not read yet, because its own interface has not been seen yet; it is
never shown with made-up numbers. Support for the V1 has been tested against a pretend device only
so far, not on a real one.

It only reads. Nothing in this version can switch anything. The V2 sends your Wi-Fi password to
anything that connects to it; the plugin keeps only the readings and the firmware version from that
message and drops the rest at once, without logging, storing or showing it.

## 0.0.1

The foundation. The plugin installs a small service that serves a page at `/panda-pwr/` and a
health check at `/panda-pwr/health`, and nothing else: it does not talk to your Panda PWR yet and
cannot switch anything. It exists to prove the plumbing on a printer before any feature rests on
it. Reading the power meter comes next.
