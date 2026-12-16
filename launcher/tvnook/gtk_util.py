"""Two small GTK 4 helpers the Launcher's widgets share."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402  (must come after require_version)


def mark(widget, on):
    """Show the "selected" highlight on `widget` while `on` is true."""
    if on:
        widget.add_css_class("selected")
    else:
        widget.remove_css_class("selected")


def on_click(widget, callback, *args, button=None, signal="released"):
    """Call `callback(gesture, n_press, x, y, *args)` when `widget` is clicked or tapped.

    `button` limits it to one mouse button (1 is the primary button or a tap).
    """
    click = Gtk.GestureClick()
    if button is not None:
        click.set_button(button)
    click.connect(signal, callback, *args)
    widget.add_controller(click)
