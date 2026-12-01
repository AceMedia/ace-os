# Learnings carry-over

Ace OS is not a blank sheet. I have already built and run the pieces it ties together, and the point of this doc is to make sure that knowledge moves into the OS instead of being relearned. This is where I capture what to reuse from each island, and the traps I already know about.

Before I build the OS I go and assess what I already run, chiefly on AceHost and on the Ace Pi this is being planned on, and distil the good decisions out of them. Ace OS should be the portable version of what already works, not a fresh guess. The sections below are the first proper pass of that assessment, grouped as **Reuse** (carry over largely as-is), **Adapt** (good idea, needs reshaping for a device OS) and **Leave** (hosting-side or machine-specific, not for the device OS).

## Ace OS and AceHost coexist

Worth stating plainly so the carry-over stays honest: Ace OS does not replace AceHost. AceHost is the hosting and it stays. Ace OS is the local and device OS, and the two work together. There is always a developer build with the extra bits that I run myself. So when I lift something from AceHost, I am lifting a pattern or a decision into the local OS, not moving AceHost onto it.

The assessment sharpened this: "AceHost" is really two things, and only one of them is a candidate for Ace OS. There is the hosting **control plane** (the Symfony app over CloudPanel at `/var/www/html/AceHost`) and there is the **site convention** every WordPress site follows (the `/core` + `/assets` layout, pinned submodules, the local/live config split). The control plane stays hosting-side. The site convention is where the portable patterns live, and it already encodes the "always a developer build" story end to end.

## From aiov2_ctl (the AIO v2 control app)

This is the closest thing to a prototype Ace OS already has. In full it is `aiov2_ctl`, a single large PyQt6 app at `/home/shane/aiov2/aiov2_ctl/aiov2_ctl.py` (a fork of `hackergadgets/aiov2_ctl`), with the various `wt-*` and `ops_gui` paths being git worktrees of the same project. The important reality check from the assessment: today it is a **system-tray applet, not a boot shell**. It rides inside the full desktop session (lightdm greeter then a labwc/wayfire Wayland session) and toggles the uConsole board's GPIO rails via `pinctrl`, reports power draw, and does battery load-shed and safe shutdown.

**Reuse**
- The GUI itself. It already runs the uConsole face in PyQt6, so its structure, launcher patterns and screen model are the starting point, not something to reinvent.
- The GPIO rail model and `aiov2-rails-boot.service` (the root oneshot that restores rail states at boot via `--apply-boot-rails`). Truth-first level parsing, `pinctrl`-driven. This is core uConsole hardware function.
- Screen and TTY switching. The uConsole already switches between the GUI and a terminal cleanly, and that mechanism is the model for OS-level terminal switching.
- The radio rails ethos. GPS, LoRa and mesh, SDR, Wi-Fi and Bluetooth treated as rails the app rides. In v3 these become OS services, but the service boundaries are already mapped in v2.

**Adapt**
- The controller as the boot shell. This is the real work of GUI-as-OS: reshape it from a tray icon that depends on the desktop panel's tray host into a standalone fullscreen/kiosk app the compositor launches directly (autologin, greeterless, a lightweight kiosk compositor). This is exactly what the current `feature/tray-autostart-fix` branch is circling, so that branch wants landing before the controller becomes the OS's shell source.
- Release discipline. The app's dev/beta/main channel feel is the reference for how I like updates to behave; the OS update model itself should borrow AceHost's atomic-deploy mechanism (below).

## From the Pi (Ace Pi)

The Pi is one of the target machines, so whatever makes it pleasant to run is a requirement, not a nice-to-have. Base is Raspberry Pi OS (Trixie-era, kernel `6.12.47-rpt-rpi-2712`, arm64) with system Python 3.11 and PyQt6 from apt, deliberately venv-free for the controller so `pinctrl` and system access just work.

**Reuse**
- The device-level systemd units only: `aiov2-rails-boot.service`, the memory-pressure trio (`zramswap` on lz4 at 50% plus `earlyoom`), the display backlight service, and Raspberry Pi Connect with wayvnc (`rpi-connect`, `rpi-connect-wayvnc`, `wayvnc-control`) for headless remote screen and support out of the box.
- The uConsole display and input config: `~/.config/wayfire.ini` and `~/.config/labwc/` with the ft5x06 touch to DSI mappings. Device-specific and non-obvious, so carry it.
- The system-Python, no-venv model for the controller itself.

**Adapt**
- Remote access as a per-device slot, not baked credentials. The reverse-tunnel pattern (`autossh-ace-tunnel.service`) and cloudflared (`/etc/cloudflared/config.yml`, tunnel to `pi.acemedia.ninja`) are worth keeping as patterns, but the endpoints, tunnel UUIDs and creds are this Pi's identity. Ship a slot each device fills, not the credentials.
- Swap and hardening sized down. `dphys-swapfile` at 2 GB and a full `fail2ban` policy are sized for a public web host; a device image wants little or no swap and a minimal policy.
- Networking base. Keep NetworkManager, wpa_supplicant and avahi, but ship with no saved Wi-Fi connection and provision fresh.

**Leave**
- The whole LAMP/WordPress hosting stack: apache2, nginx, php-fpm, mariadb, redis, exim4, phpMyAdmin, the vhosts and the many `future-client-*.htpasswd` files.
- `dnsmasq` resolving `*.pi` to the local WP sites. Hosting-LAN convenience, not a device feature.
- The crontab (wp-cron ticks, data pulls, yt-dlp refresh and the like) and the `acemedia-watch` user services (my AI-session telemetry and dev tooling).
- The per-app venvs (`~/odysseus`, `~/.hermes`, `~/gpt-cli-env`, `~/duraflex-venv`). Hosting and dev-side apps.

## From AceHost

The gold here is the site convention, not the control plane.

**Reuse (lift the pattern)**
- The `/core` + `/assets` split as the project shape: read-only core, all mutable state alongside it. This is the model for an Ace OS base image plus overlay filesystem.
- Shared components as pinned git submodules with a lockfile (`.gitmodules` plus `submodules.lock` recording exact SHAs). A package-manager-by-git that gives the OS a reproducible "lean base, add known-good components, pin versions" composition model.
- The local/live config switch as the coexistence mechanism. A gitignored `local-config.php` (and `wp-cli.local.yml`) chosen by file presence, pointing at `.pi` URLs and a local DB. One codebase, environment chosen by a gitignored local overlay. This **is** the "always a developer build" pattern in miniature, and Ace OS should ship it as a first-class local-overlay layer so every machine is inherently a dev build of the same source.
- The atomic release/`current`/`shared` deploy triad: build a candidate fully, gate it on a pass check, flip a single symlink, keep user and device state in a `shared/` that survives flips and rollbacks. Battle-tested three ways on AceHost (dploy, the editor, the CodeDeploy hook), and it satisfies the SD-card safety-net rule directly. This is the OS update and channel model.

**Adapt**
- The editor app as the "app on rails" reference. It is local-first (File System Access API plus IndexedDB, media never leaves the device), has a zero-dependency backend and an MCP server so agents can drive it headless, and sets COOP/COEP isolation headers. Promote those three (a local storage/file broker, an agent/MCP bus, a security-headers default) to OS services so apps ride rails instead of each re-declaring them.
- One blessed build path. Of the plugins, most use wp-scripts and many carry a webpack config; the OS should bless one build path with an escape hatch, and carry the convention "a build script plus a committed lockfile", not a specific bundler.

**Leave (stays hosting-side)**
- The AceHost control plane itself (the Symfony/CloudPanel provisioning app, Cloudflare and Let's Encrypt automation, backups, its MCP tools).
- CloudPanel/Varnish/nginx provisioning defaults, the AWS CodeDeploy and origin-migration machinery, and the `ppapps` static microsites.
- The mail, DNS and TLS traps live at the Cloudflare and host layer; the OS networking layer should simply not re-implement them.

## Brand tokens

The Ace Media brand is the OS visual identity. Logos at `acemedia.host/ace-logo.svg` and `acemedia.host/ace-logo-pixel.svg`, brand marks under `acemedia.host/assets/icons/`, palette deep navy `#10233a`, mid blue `#336699`, orange accent `#f39510` on white. The branding workstream pulls from here.

## The rails, informed by the Flipper-class research

The v3 rails hardware is Flipper-Zero-class (sub-GHz, NFC, 125 kHz RFID, infrared, iButton/1-Wire, GPIO) but it runs on a CM4-class Linux SoC, not on the Flipper's own MCU. That is the whole opportunity: instead of one monolithic firmware image, each subsystem becomes a separately ownable, separately permissioned Linux service. It actually strengthens the safety posture rather than straining it. The detail lives in issue #17; the carry-over point is that the rails model is a **brokered-service** model, each rail boots receive-only, and sending is a separate explicit grant.

## The assessment itself, and the backup

The Ace Pi has its own separate private backup repo so its setup can be rolled out onto another device. Secrets are git-crypt encrypted and never committed in the clear. That backup is itself a form of assessment: deciding what matters enough to capture is the same question as what Ace OS should carry. Its README/RESTORE/KEY-HANDLING shape is a good model, but a device backup should be scoped to device config only, not the hosting world.

## Traps I already know about

- Keep anything mail-related and certificate-related sane at the infrastructure layer. I have been bitten by proxying things that must stay direct, and by duplicate records that cause permanent failures. The OS networking layer should not repeat those mistakes.
- Lean by default. Every service that ships on by default is something I will later have to justify or cut. Start minimal.
- The SD-card safety net is sacred. No workflow should ever require me to risk my daily machine to test a change.
- Do not bake machine identity into the image. Tunnel UUIDs, saved Wi-Fi, reverse-tunnel endpoints and tunnel creds are per-device. Ship slots, not secrets.
- The controller is a tray applet today. GUI-as-OS is not a repackage, it is reshaping it into a compositor-launched kiosk app, and that work starts from the in-flight autostart branch.

## How to use this doc

When I lift a pattern from one of these islands into Ace OS, I note it here with a line on what I took and why. When I hit a trap, I add it to the traps list so the next layer does not walk into it. This doc should grow as the build does.

## IGA and optional hardware

I pulled the IGA address handling, WebEngine helpers and local start page into a standalone **IGA** browser. I pinned the reused uConsole source and ship its MIT licence alongside the optional Full desktop app. The start page links to my sites. [uConsole Ops App](https://github.com/AceMedia/aiov2_ctl/tree/1a94d7352d34fd4d79d328919f9f5ec9ff40fdde)

I want the rails and antenna adapters as a separate, optional service. The UI should expose controls only after identifying compatible hardware. The x64 VM is useful for proving that missing hardware stays absent. Real rails and antenna validation still needs the uConsole. [Radio services #7](https://github.com/AceMedia/ace-os/issues/7)
