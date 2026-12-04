# Desktop appearance

I set my wallpaper under **Settings → Desktop** and manage the panel under **Settings → Taskbar**. I can choose a PNG, GIF, PPM or PGM image, restore the Ace dither, or hide the taskbar until I move the pointer down to the bottom edge. The desktop keeps these choices in my Ace settings folder. They carry over on the persistent desktop.

I tested selecting a PNG and restoring the dither in a separate VM. I also checked that the taskbar hid, returned at the bottom edge, and let the desktop take back the space while it was hidden.

## Projects I want to study

- Xfce shows how panel position, auto-hide and applets can fit into a small set of controls. Its wallpaper options are a good reference for fit modes and multiple displays. [Panel settings](https://docs.xfce.org/xfce/xfce4-panel/preferences) · [Wallpaper settings](https://docs.xfce.org/xfce/xfdesktop/preferences)
- System76's COSMIC is a reference for building a whole desktop in separate components, with a panel, settings and a compositor that each have clear responsibilities. [COSMIC source](https://github.com/pop-os/cosmic-epoch)
- Bazzite is a reference for making Steam and controller-first gaming a distinct session. I want to see how it handles Gamescope and how it keeps gaming settings separate from the desktop. [Bazzite gaming mode](https://github.com/ublue-os/docs.bazzite.gg/blob/main/src/Handheld_and_HTPC_edition/Steam_Gaming_Mode.md)

## Ace Kit themes

I brought the Ace Kit colours into the full desktop and gave its Tk buttons, entries and selection states shared defaults. I can switch between light and dark in **Settings → Desktop**. The wallpaper follows the theme when I use my built-in dither. I added a full-screen pixel ripple to the switch and a pixel rain screensaver preview in the same settings window. The preview exits with a key, click or pointer movement.

I use the orange Arc key for the main action and a neutral key for the other actions. They have stepped corners and a dithered lower edge like the buttons on my plugin sites. On the installer I can tab to Install and press Return to review my choices. The confirmation opens with Cancel focused. [Arc button reference](https://arc.acemedia.ninja/)

When I add an Ace Tk app I call `theme.apply(root, mode)` before making the controls. I use `theme.primary_button` or `theme.secondary_button` for actions. Both take the usual ttk button command and state. Entries, dropdowns and spinners pick up the shared field and focus colours automatically. I use `python3 scripts/check-desktop.py` from an X11 session to check the keyboard behaviour and the colours after a theme switch.

I kept appearance, wallpaper and effects in separate modules, following the component boundaries I liked in COSMIC. I opened [#24](https://github.com/AceMedia/ace-os/issues/24) to build on the Xfce panel and wallpaper controls and [#25](https://github.com/AceMedia/ace-os/issues/25) to evaluate a Bazzite-style Steam session on suitable hardware.

I moved the Workspace shortcuts into their own window and added a Places sidebar to Ace Files. I can turn the memory and storage widgets, clock date and Notices button on or off. The full desktop adds a small pointer-reactive layer to the built-in wallpaper. I can switch that off in appearance settings, and the lightweight launcher always uses the still rendering.

## Desktop layer and taskbar

I put the wallpaper and optional desktop widgets on the X11 desktop layer so they stay behind ordinary windows. I moved process and CPU monitoring into Ace Workspace, which opens from its own taskbar button. Start uses a small pixel alien icon of its own. I can click it to search and open apps, then press Escape to close it.

Drag the dotted handle or an empty part of the taskbar to the bottom, top, left or right edge. I can also choose an edge under **Settings → Desktop**. The taskbar remembers its edge in the installed or persistent desktop and reserves space for maximised windows when auto-hide is off. The clock uses the larger Ace body font, with a smaller upper-case pixel date and Notices alongside it.

## Wallpaper pixel size

I can choose Fine, Standard or Coarse under **Settings → Desktop appearance → Wallpaper pixels**. The dither and its pointer-reactive sparks use the same grid. Standard keeps the original look, and Coarse gives me larger pixels with less rendering work. I verified all three sizes in the WSL desktop check.

## Window appearance

I can open **Settings → Desktop appearance → Window borders, corners and shadows** to adjust the corner radius live with the slider. I can also set border thickness, the active border colour and shadow strength, then press **Apply** to use those changes in open windows. The border colour marks the focused window, and the frame follows my light or dark theme.

Ace Kit is my default. Soft gives me more roundness, Classic gives me square corners and a stronger outline, and Minimal drops the border and shadow. I can save my own named presets and reapply them from the same list. The installed and persistent desktops keep my choices between sessions.

I tested the frames on Ace Files and XTerm in QEMU, including that maximising Ace Files squares the corners. Openbox draws the native borders and picom supplies the corners and shadows in the full X11 session. Apps with their own title bars draw those title bars themselves. The lightweight launcher skips the compositor. I use WSLg to check the widgets and setting files, and QEMU to check the actual window frames.

## Theme switch in the taskbar

I put Ace Kit's pixel moon and sun beside the clock. The pixels morph as I switch themes. A click starts a full-screen dither ripple from the button, using the previous desktop picture as the new palette is revealed. **Desktop appearance** uses the same switch, and the persistent desktop remembers the chosen mode. Ace apps, the desktop, the taskbar and Openbox frames share it. Apps with their own appearance settings can still keep their own colours.

## Tester feedback and game crashes

I enable **Show tester feedback button** under **Settings → Taskbar** when I want to send reports from the taskbar. I can write what I tried, expected and saw, then preview the optional screenshot and session diagnostics. For a game crash I can choose a Proton or game text log and edit the last part of it before attaching it.

I can open a GitHub draft or submit from the form using my own signed-in GitHub CLI. The repository is private and my GitHub account needs access. With GitHub CLI 2.99 or later and repository push access, the form can upload the screenshot with the issue. The browser draft path saves the PNG so I can attach it in GitHub. The form only sends the evidence I select.

## Ace Updates

I can open **Updates** from Start, Settings or Notifications. It checks the configured signed Debian archive, shows available package updates and lets me install them. I can opt into a daily check and automatic installation while the full desktop is running. I can also open the optional app manager from here to uninstall supported packages.

Ace Updates checks GitHub development activity separately and notices a new revision on main when my GitHub CLI account can read the repository. A development commit doesn't replace my installed image. The live image uses the build snapshot. Fresh installs use Debian's signed stable, updates and security archives. Newly installed IGA, GE-Proton setup and Nexus Launcher modules can be removed from Ace Updates. Their per-user runtimes and data stay in the home folder. The [signed Ace preview channel](signed-updates.md) updates the desktop itself. Optional modules still need their own release packages in the channel.

## Skully and the theme ripple

I used [my Skully character](https://acemedia.ninja/skully/) for the square pixel Start icon. The system shortcuts and running app icons are larger to match. The theme switch now carries a moving band of coloured dither across the full X11 desktop, including open windows and the panel. An app that controls its own palette can keep it after the ripple passes.

## Optional creative and media apps

I can pick Blender, FreeCAD, Kdenlive and Audacity in the Full installer. VLC and mpv are available in both Lightweight and Full. I can install and remove those same packages from Ace Store after setup. The installer offers offline installation when the image carries the app bundle. I verified all six dependency sets with APT against the Ace image.

I put the official Vivaldi Browser download in Ace Store. Ace Media Player is
a separate optional package built from the uConsole Ops Media tab. It keeps the
local music library and visualisers, follows the Ace desktop colour mode and
lets me change the audio output from its menu.

I build the package on a Linux packaging host and install it on a disposable
test machine:

```bash
bash scripts/package-ace-media.sh 0.1.0 /tmp/ace-os-media.deb
sudo apt install /tmp/ace-os-media.deb
ace-media
```

The package includes the pinned uConsole source revision and its licence.
I verified dark and light startup after installing the package on a Linux
runner. I still have the Ace OS VM playback and hardware output checks open.

Skully's button is a 42 by 42 square on each taskbar edge. I set the default window radius to seven pixels, removed the separate lower window handle and added a final one-pixel divider to the open-app group. Ace Files puts the navigation, actions, Places and list directly against the window frame.
