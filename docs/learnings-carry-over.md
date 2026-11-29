# Learnings carry-over

Ace OS is not a blank sheet. I have already built and run the pieces it ties together, and the point of this doc is to make sure that knowledge moves into the OS instead of being relearned. This is where I capture what to reuse from each island, and the traps I already know about.

## From aiov2_ctl (the AIO v2 control app)

This is the closest thing to a prototype Ace OS already has.

- The GUI itself. `ops_gui` is a PyQt6 app that already runs the uConsole face. In v3 it becomes the shell, so its structure, its launcher patterns and its screen model are the starting point, not something to reinvent.
- Screen and TTY switching. The uConsole already switches between the GUI and a terminal cleanly. That mechanism is the model for the OS-level terminal switching, and it already proves the idea works.
- The radio rails ethos. GPS, LoRa and mesh, SDR, Wi-Fi and Bluetooth are treated as rails the app rides. In v3 these become OS services, but the service boundaries and the way the app talks to them are already mapped in v2.
- Release discipline. The app runs dev, beta and main with a clean update path. The OS should mirror this, and the v2 channel setup is the reference for how I like it to feel.

## From the Pi (Ace Pi)

- It is one of the target machines, so whatever makes the Pi pleasant to run is a requirement, not a nice-to-have.
- Service patterns, the tooling I keep on it, and the Google and Cloudflare helper scripts show the kind of connective glue the OS should make first-class rather than bolted on.
- The cleanup work on the Pi (disk, zram, trimming services) is a lesson in what a lean Pi OS should and should not carry by default. Ace OS should start lean and let me add, not start bloated and make me cut.

## From AceHost

- The hosting and deployment discipline is the model for the OS update and channel story. Clean deploys, known-good states, rollbacks I trust.
- Whatever connective services live on AceHost are candidates for the "one connective OS" promise. The OS should be able to reach my world the way AceHost already does, rather than each machine being an island.

## Traps I already know about

- Keep anything mail-related and certificate-related sane at the infrastructure layer. I have been bitten by proxying things that must stay direct, and by duplicate records that cause permanent failures. The OS networking layer should not repeat those mistakes.
- Lean by default. Every service that ships on by default is something I will later have to justify or cut. Start minimal.
- The SD-card safety net is sacred. No workflow should ever require me to risk my daily machine to test a change.

## How to use this doc

When I lift a pattern from one of these islands into Ace OS, I note it here with a line on what I took and why. When I hit a trap, I add it to the traps list so the next layer does not walk into it. This doc should grow as the build does.
