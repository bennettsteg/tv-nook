# Manual checklist: Settings shell and Sound

Steps 1 and 2 run anywhere, including plain Windows. Steps 3 to 16 need the real machine (the LXC
or bare metal) with Sway running as the `tv` user, PipeWire with WirePlumber running for `tv`
(`pw-dump` and `wpctl` on the path), at least one sound output, and the system packages `python3-gi`
and `gir1.2-gtk-4.0`. Steps 12 and 13 need a second sound output (or none, for 13).

1. `pytest` and `ruff check .` finish with no failures (`pip install -e ".[dev]"` first).
2. `pytest launcher/tests/test_sound.py launcher/tests/test_settings_model.py launcher/tests/test_launcher_settings.py`
   passes: these are the PipeWire parsing, the exact `wpctl` argument lists and the key handling.
3. As `tv`, inside the Sway session, start `python3 -m tvnook.launcher`. A **Settings** button shows
   at the top right, above the grid. It is not highlighted at first; the first Tile is.
4. Press Up on the first row of Tiles (any Tile in it): the highlight moves to the Settings button.
   Press Up from a lower row: it moves up one row and only reaches the button from the first row.
5. On the button, Left, Right and Up do nothing. Down returns to the Tile you left.
6. Press Enter on the button: the Settings menu opens (title "Settings", rows "Sound" and "Back").
   No Tile launches. Escape closes it and the button is highlighted again.
7. Move the pointer over the Settings button: it highlights without opening. Click it: Settings opens.
   Moving the pointer over a Tile highlights that Tile instead.
8. Open Sound. The page lists Volume (a percentage), Mute (On or Off), every sound output with
   "Default" next to the current default, and Back. Compare with `wpctl status`: same default, same
   volume, same mute state.
9. On the Volume row press Right three times and Left once: `wpctl get-volume @DEFAULT_AUDIO_SINK@`
   goes up by 5% per press (net +10%) and the page shows the same value. Hold Right at 100%: it
   stops at 100%.
10. Move to Mute and press Enter: sound mutes (or unmutes), the page shows On or Off, and
    `wpctl get-volume` agrees. Do it with something playing in the Launcher's neighbour (for
    example start Netflix first, press Home, then open Settings) and hear it stop.
11. With the Sound page open, change the volume or mute with the remote's (or keyboard's) volume
    keys: within about half a second the page shows the new level and mute state, without touching
    any key in Settings. Compare with `wpctl get-volume @DEFAULT_AUDIO_SINK@`. Hold Right on the
    Volume row while pressing the remote: the page never jumps back to an older value.
12. With two or more outputs: select a different output and press Enter. "Default" moves to it, the
    highlight stays on the row, `wpctl status` shows the new default (marked `*`), and the sound
    comes out of it.
13. Stop PipeWire for the `tv` user (`systemctl --user stop pipewire pipewire-pulse wireplumber`) and
    open Sound: no crash, a message in red says what failed, Volume shows "unknown", and Back still
    works. Start the services again.
14. Escape on the Sound page goes back to the menu; Escape on the menu goes back to the grid. The
    Back rows do the same with Enter or a click.
15. Click a row with the touchpad: it does what Enter does. Pointer movement highlights rows.
16. While Settings is open press Home (the key bound in Sway): the Launcher is the only thing on
    screen, as before; Settings is still showing. (Closing it on Home is not part of this ticket.)

Open for the real machine:

- The HDMI sound output (`TV_HDMI_CARD` and `TV_HDMI_DEVICE` in the config file) is made to exist
  by the hardware setup ticket. Until then Sound lists whatever PipeWire already has.
- Check what `pw-dump` calls the HDMI sink's `node.description` on the real hardware; the page shows
  that text.
- The Launcher window is fullscreen with no title bar; if the Settings page looks too large or too
  small from the sofa, adjust the font sizes in the CSS in `launcher/tvnook/settings_view.py`.
