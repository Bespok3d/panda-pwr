# Security Policy

This plugin talks to a device that switches a 3D printer's mains power, on a printer that runs the
Bespok3d daemon. We take security reports seriously.

## Reporting a vulnerability

Please report security issues privately, not in a public issue or pull request: open this
repository's **Security** tab and choose **Report a vulnerability**. That opens a private advisory
only the maintainers can see.

Tell us what you found, how to reproduce it, and what an attacker could do with it. We will
acknowledge your report as quickly as we can and keep you posted while we work on a fix.

## What matters most

- a way to make the plugin cut the power to a running printer,
- a way to switch the Panda PWR through this plugin without the printer's own authentication,
- a plugin package that can run unintended code on the printer,
- a way to leave a printer unusable from a remote request.

The Panda PWR's own web interface has no authentication; anything on the same network can switch it
directly. That is a property of the device, documented on the plugin's page, and outside what this
plugin can fix.

## Please do not

- open a public issue for a security bug,
- test against a printer, a Panda PWR or a daemon you do not own,
- run destructive tests against a printer that is plugged into a Panda PWR.
