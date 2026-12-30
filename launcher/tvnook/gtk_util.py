import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


def mark(widget, on):
    if on:
        widget.add_css_class("selected")
    else:
        widget.remove_css_class("selected")


def on_click(widget, callback, *args, button=None, signal="released"):
    click = Gtk.GestureClick()
    if button is not None:
        click.set_button(button)
    click.connect(signal, callback, *args)
    widget.add_controller(click)
