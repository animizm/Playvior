"""
Playvior GUI — CustomTkinter front end for export_playlists.py / import_playlists.py.

Requires: pip install customtkinter plexapi

This file does not duplicate any Plex logic. It imports the same
functions the CLI scripts use (export_separate_files, export_combined_file,
get_video_playlists, load_playlist_docs, build_library_index, import_playlist)
so the GUI and CLI always behave identically — this is just a different
front end onto the same tested code.
"""

import math
import sys
import threading
import webbrowser
from pathlib import Path
import tkinter
import tkinter.filedialog as filedialog
import tkinter.messagebox as messagebox

import customtkinter as ctk
from customtkinter.windows.widgets.core_rendering.draw_engine import DrawEngine
from customtkinter.windows.widgets.scaling import ScalingTracker
from plexapi.myplex import MyPlexAccount, MyPlexPinLogin

from export_playlists import (
    get_video_playlists,
    export_separate_files,
    export_combined_file,
)
from import_playlists import (
    load_playlist_docs,
    build_library_index,
    import_playlist,
)
from update_check import RELEASES_PAGE, newer_release

# --- Windows DPI awareness ------------------------------------------------
# Must happen before Tk creates any window. CustomTkinter tries to set this
# itself, but on some setups (notably launching via a plain python.exe from
# PowerShell/cmd, which is exactly how this app is normally started) that
# call happens too late or silently no-ops, leaving Tk convinced the screen
# is lower-resolution than it is. The visible symptom is small canvas-drawn
# icons (dropdown chevrons, checkmarks) rendering as a blurry cluster of
# dots instead of a clean shape, since they're drawn at the wrong pixel
# density and then stretched. Setting this explicitly, early, fixes it.
if sys.platform == "win32":
    try:
        from ctypes import windll, c_void_p
        # Per-Monitor-v2 (Windows 10 1703+) is the modern, complete awareness
        # level. Plain "system aware" (the old fallback below) still lets
        # customtkinter's own scaling tracker apply a second, fractional
        # scale factor on top of what Windows reports, which is what turns
        # anti-aliased lines (dropdown chevrons, rounded corners) into a
        # scatter of dots instead of a clean shape.
        windll.user32.SetProcessDpiAwarenessContext(c_void_p(-4))
    except Exception:
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                from ctypes import windll
                windll.user32.SetProcessDPIAware()
            except Exception:
                pass

# --- icon / corner rendering -------------------------------------------------
# CustomTkinter can draw rounded corners and small icons three ways. The
# default on Windows/Linux is "font_shapes": each corner (and icon) is a glyph
# from a bundled font, rasterised by the operating system's text engine. That
# gives true antialiased, evenly curved corners that stay smooth at any
# display scaling. The alternative, "polygon_shapes", draws the corner as a
# Tk canvas polygon, and Tk does not antialias canvas shapes, so corners come
# out stair-stepped and uneven. So the global drawing method is left on its
# default, and the two small icons that rendered badly as font glyphs are
# pinned individually instead:
#   - dropdown chevron: always drawn as a vector line (a solid, connected
#     shape, where the glyph version broke up into dots at these sizes)
#   - checkbox checkmark: always drawn as a font glyph (it looked worse as
#     a vector line)
def _line_dropdown_arrow(self, x_position, y_position, size):
    size = round(size)
    # Tk coordinates address pixel *edges*, so the centre of the pixel box that
    # CustomTkinter reports sits half a pixel before x/y_position. Rounding
    # these to whole numbers instead pushed the chevron 1px right and down.
    x_position, y_position = x_position - 0.5, y_position - 0.5
    requires_recoloring = False
    if not self._canvas.find_withtag("dropdown_arrow"):
        # Both items share the "dropdown_arrow" tag, which is what CTkOptionMenu
        # recolors, so the fill and its outline always match. Tk's polygon fill
        # drops pixels along the right and top edges, which clipped the right
        # arm of the V; the 1px outline line restores them evenly on both sides.
        self._canvas.create_polygon(
            0, 0, 0, 0, 0, 0, tags=("dropdown_arrow", "dropdown_arrow_fill"), outline=""
        )
        self._canvas.create_line(
            0, 0, 0, 0, tags=("dropdown_arrow", "dropdown_arrow_edge"), width=1,
            joinstyle=tkinter.ROUND, capstyle=tkinter.ROUND,
        )
        self._canvas.tag_raise("dropdown_arrow")
        requires_recoloring = True
    # A filled "V": steep arms meeting at a sharp point, with flat arm ends.
    # (A thick line with a mitered join left a stray spur below the tip.)
    # Two parallel V shapes, the lower one offset down by `thickness`, with the
    # pair centred on y_position.
    half_width = size * 0.45
    depth = size * 0.6
    thickness = size * 0.36
    top = y_position - (depth + thickness) / 2
    points = [
        x_position - half_width, top,
        x_position, top + depth,
        x_position + half_width, top,
        x_position + half_width, top + thickness,
        x_position, top + depth + thickness,
        x_position - half_width, top + thickness,
    ]
    self._canvas.coords("dropdown_arrow_fill", *points)
    self._canvas.coords("dropdown_arrow_edge", *points, *points[:2])
    return requires_recoloring


def _font_checkmark(self, width, height, size):
    size = round(size)
    requires_recoloring = False
    if not self._canvas.find_withtag("checkmark"):
        self._canvas.create_text(
            0, 0, text="Z", font=("CustomTkinter_shapes_font", -size),
            tags=("checkmark", "create_text"), anchor="center",
        )
        self._canvas.tag_raise("checkmark")
        requires_recoloring = True
    self._canvas.coords("checkmark", round(width / 2), round(height / 2))
    return requires_recoloring


DrawEngine.draw_dropdown_arrow = _line_dropdown_arrow
DrawEngine.draw_checkmark = _font_checkmark

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# --- brand colors -----------------------------------------------------------
# Swap the built-in "blue" theme's accent and background colors for the
# app's own palette: Gamboge/Amber for anything interactive (buttons,
# checkmarks, the progress bar, selected states) and Shark/Dark Grey for
# backgrounds. This edits the theme dict customtkinter just loaded, in
# place, rather than shipping a separate theme file — every widget still
# reads corner radii, border widths, etc. from the "blue" theme's
# structure, just with these colors substituted in. Each value is a
# (light-mode, dark-mode) pair; both are set the same since this app always
# forces dark mode.
_AMBER = "#E5A00D"
_AMBER_HOVER = "#C3880B"
_AMBER_PRESSED = "#A6740A"
_GLOW_BLUE = "#5AA9E6"       # bright end of the action-button pulse outline
_GLOW_BLUE_DIM = "#2C4A5E"   # dim end — a dark, desaturated blue rather than off
_BG = "#282A2D"          # Shark — window background
_PANEL = "#303236"       # one step lighter than _BG, for "card" frames
_PANEL_HOVER = "#3A3C40"
_INSET = "#1F2023"       # darker than _BG, for input fields and log boxes
_BORDER = "#45474B"
_TEXT_ON_AMBER = "#1A1A1A"   # dark text for contrast against the amber fill
_TEXT = "#DCE4EE"            # ordinary light body text


def _themed(color):
    return [color, color]


_theme = ctk.ThemeManager.theme

_theme["CTk"]["fg_color"] = _themed(_BG)
_theme["CTkToplevel"]["fg_color"] = _themed(_BG)

_theme["CTkFrame"]["fg_color"] = _themed(_PANEL)
_theme["CTkFrame"]["top_fg_color"] = _themed(_PANEL_HOVER)
_theme["CTkFrame"]["border_color"] = _themed(_BORDER)

_theme["CTkButton"]["fg_color"] = _themed(_AMBER)
_theme["CTkButton"]["hover_color"] = _themed(_AMBER_HOVER)
_theme["CTkButton"]["border_color"] = _themed(_BORDER)
_theme["CTkButton"]["text_color"] = _themed(_TEXT_ON_AMBER)

_theme["CTkLabel"]["text_color"] = _themed(_TEXT)

_theme["CTkEntry"]["fg_color"] = _themed(_INSET)
_theme["CTkEntry"]["border_color"] = _themed(_BORDER)
_theme["CTkEntry"]["text_color"] = _themed(_TEXT)

_theme["CTkCheckBox"]["fg_color"] = _themed(_AMBER)
_theme["CTkCheckBox"]["hover_color"] = _themed(_AMBER_HOVER)
_theme["CTkCheckBox"]["border_color"] = _themed(_BORDER)
_theme["CTkCheckBox"]["checkmark_color"] = _themed(_TEXT_ON_AMBER)
_theme["CTkCheckBox"]["text_color"] = _themed(_TEXT)

_theme["CTkProgressBar"]["fg_color"] = _themed(_PANEL_HOVER)
_theme["CTkProgressBar"]["progress_color"] = _themed(_AMBER)

_theme["CTkOptionMenu"]["fg_color"] = _themed(_AMBER)
_theme["CTkOptionMenu"]["button_color"] = _themed(_AMBER_HOVER)
_theme["CTkOptionMenu"]["button_hover_color"] = _themed(_AMBER_PRESSED)
_theme["CTkOptionMenu"]["text_color"] = _themed(_TEXT_ON_AMBER)

_theme["CTkSegmentedButton"]["fg_color"] = _themed(_PANEL_HOVER)
_theme["CTkSegmentedButton"]["selected_color"] = _themed(_AMBER)
_theme["CTkSegmentedButton"]["selected_hover_color"] = _themed(_AMBER_HOVER)
_theme["CTkSegmentedButton"]["unselected_color"] = _themed(_PANEL_HOVER)
_theme["CTkSegmentedButton"]["unselected_hover_color"] = _themed(_BORDER)
_theme["CTkSegmentedButton"]["text_color"] = _themed(_TEXT)

_theme["CTkTextbox"]["fg_color"] = _themed(_INSET)
_theme["CTkTextbox"]["border_color"] = _themed(_BORDER)
_theme["CTkTextbox"]["text_color"] = _themed(_TEXT)

_theme["CTkScrollableFrame"]["label_fg_color"] = _themed(_PANEL)

_theme["DropdownMenu"]["fg_color"] = _themed(_PANEL)
_theme["DropdownMenu"]["hover_color"] = _themed(_PANEL_HOVER)
_theme["DropdownMenu"]["text_color"] = _themed(_TEXT)

_theme["CTkSwitch"]["progress_color"] = _themed(_AMBER)
_theme["CTkRadioButton"]["fg_color"] = _themed(_AMBER)
_theme["CTkRadioButton"]["hover_color"] = _themed(_AMBER_HOVER)
_theme["CTkSlider"]["button_color"] = _themed(_AMBER)
_theme["CTkSlider"]["button_hover_color"] = _themed(_AMBER_HOVER)

# Force a flat 1.0 scale rather than letting customtkinter compute its own
# factor from the (now correctly reported) OS DPI. Two multiplying scale
# factors compounding into a fractional value is the other half of the
# "dotted icon" symptom — this keeps geometry on clean pixel boundaries.
ctk.set_widget_scaling(1.0)
ctk.set_window_scaling(1.0)

MUTED = "#9aa5b1"
DIM = "#6f7a86"
BAD = "#e06c6c"

# Cap for the Server dropdown's displayed name, so a long Plex server name
# truncates with an ellipsis instead of growing the dropdown without bound.
SERVER_NAME_MAX_CHARS = 22


def _truncate_server_name(name):
    if len(name) <= SERVER_NAME_MAX_CHARS:
        return name
    return name[: SERVER_NAME_MAX_CHARS - 1].rstrip() + "…"


def _app_version():
    """The version from the VERSION file, or "" if it can't be read.

    The installers bundle VERSION next to gui.py (see the --add-data options
    in the build workflow), so this works from source and from a built app.
    """
    try:
        return (Path(__file__).resolve().parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _documents_folder():
    """The user's Documents folder, or the home folder if there isn't one."""
    if sys.platform == "win32":
        # Documents is often redirected (OneDrive, another drive), so ask
        # Windows for it rather than assuming a path. 5 = CSIDL_PERSONAL.
        from ctypes import create_unicode_buffer, windll
        buffer = create_unicode_buffer(260)
        if windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0 and buffer.value:
            return Path(buffer.value)
    documents = Path.home() / "Documents"
    return documents if documents.is_dir() else Path.home()


def _default_output_folder():
    """Where exports go unless the user picks somewhere else.

    This must not depend on the current directory: an installed app starts in
    its install folder (Windows, read-only) or in "/" (macOS).
    """
    return _documents_folder() / "Playvior"


# Playlist checkboxes are smaller than CustomTkinter's 24px default, with the
# corner radius and border thinned to match.
_CHECKBOX_OPTIONS = {
    "checkbox_width": 18, "checkbox_height": 18, "corner_radius": 4, "border_width": 2,
}

_GLOW_BORDER_WIDTH = 2  # thickness of the pulsing outline traced on the button itself


def _blend_hex(c1, c2, t):
    """Linear-interpolate between two '#rrggbb' colors at t in [0, 1]."""
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


class PlayviorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Playvior")
        self._set_app_icon()
        self.geometry("860x780")
        self.minsize(760, 700)

        # --- connection state, shared by both tabs ---------------------
        self.account = None            # MyPlexAccount once signed in
        self.server = None             # PlexServer currently connected
        self.resources = []            # available server resources
        self._server_name_by_display = {}   # truncated dropdown label -> real server name
        self._connect_attempt = 0      # identifies the latest server choice

        # --- export tab state --------------------------------------------
        self.export_playlists_cache = []   # plexapi Playlist objects
        # Checkboxes are keyed by position, not title: Plex allows several
        # playlists with the same name.
        self.export_checkboxes = {}        # index in the cache -> CTkCheckBox
        self._exporting = False            # an export is running

        # --- import tab state --------------------------------------------
        self.import_docs = []              # loaded playlist docs (dicts)
        self.import_checkboxes = {}        # index in import_docs -> CTkCheckBox
        self._importing = False            # an import is running

        # --- busy indicator (sign-in / server connect) --------------------
        self._busy_active = False

        # --- pulsing-glow animation state (bottom Export/Import buttons,
        # active + populated with playlists) --------------------------------
        self._glow_jobs = {}    # button -> scheduled `after` id, while pulsing

        # --- list scrollbar sync (see _sync_scrollbar / _on_resize) ---------
        self._syncing_scrollbar = False
        self._resize_job = None

        self._build_layout()
        self._fit_minimum_size()

    # Sizes Windows/X11/macOS actually pick between for a window icon. Below
    # ~40px the full ribbon-badge mark turns to mush (the scalloped border
    # and ribbon tails are too fine), so the small sizes use a simplified
    # ring + play-triangle version instead -- see assets/playvior_<n>.png,
    # which the icon-generation script bakes with the matching design per
    # size, and playvior.ico bundles the same per-size images for Windows.
    _ICON_PNG_SIZES = (16, 20, 24, 32, 48, 64, 128, 256)

    def _set_app_icon(self):
        """Best-effort: use the .ico on Windows (title bar + taskbar) and the
        per-size .png files everywhere else (and as an iconphoto fallback on
        Windows too), so every size Tk/the OS might pick gets a crisp image
        rather than one shrunk from a single detailed source. Never let a
        missing/unsupported icon stop the app from starting."""
        assets_dir = Path(__file__).resolve().parent / "assets"
        icon_ico = assets_dir / "playvior.ico"
        try:
            if sys.platform.startswith("win") and icon_ico.exists():
                self.iconbitmap(default=str(icon_ico))
        except Exception:
            pass
        try:
            images = []
            for size in self._ICON_PNG_SIZES:
                png_path = assets_dir / f"playvior_{size}.png"
                if png_path.exists():
                    images.append(tkinter.PhotoImage(file=str(png_path)))
            if images:
                # Keep references on self -- Tk drops an image (blanking the
                # icon) once nothing still refers to it.
                self._app_icon_images = images
                self.iconphoto(True, *images)
        except Exception:
            pass

    # ------------------------------------------------------------ layout --

    def _build_layout(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(20, 8))
        title_row = ctk.CTkFrame(header, fg_color="transparent")
        title_row.pack(anchor="w")
        self._title_row = title_row
        self.update_button = None      # appears only if a newer release exists
        title_font = ctk.CTkFont(size=22, weight="bold")
        # Two-tone wordmark: "Play" in the regular text color, "vior" in the
        # brand amber, packed with no gap so it reads as one word.
        ctk.CTkLabel(title_row, text="Play", font=title_font, text_color=_TEXT).pack(side="left")
        ctk.CTkLabel(title_row, text="vior", font=title_font, text_color=_AMBER).pack(side="left")
        version = _app_version()
        if version:
            # Smaller and muted so it reads as a tag on the wordmark; anchored
            # to the bottom so it shares the wordmark's baseline.
            ctk.CTkLabel(
                title_row, text=version, font=ctk.CTkFont(size=13), text_color=MUTED
            ).pack(side="left", padx=(8, 0), pady=(0, 3), anchor="s")
        ctk.CTkLabel(header, text="Export and import Plex video playlists", text_color=MUTED).pack(anchor="w")

        conn = ctk.CTkFrame(self, corner_radius=10)
        conn.pack(fill="x", padx=24, pady=8)
        conn.grid_columnconfigure(1, weight=1)

        self.signin_button = ctk.CTkButton(conn, text="Sign in with Plex", command=self.start_login)
        self.signin_button.grid(row=0, column=0, padx=14, pady=14, sticky="w")

        status_row = ctk.CTkFrame(conn, fg_color="transparent")
        status_row.grid(row=0, column=1, padx=8, pady=14, sticky="w")
        self.status_label = ctk.CTkLabel(status_row, text="Not signed in", text_color=MUTED)
        self.status_label.pack(side="left")
        # Green dot shown after the server name once actually connected;
        # hidden the rest of the time (pack_forget'd immediately below, and
        # again whenever a new sign-in/connect cycle starts).
        self.status_dot = ctk.CTkLabel(
            status_row, text="●", text_color="#3CCB5A", font=ctk.CTkFont(size=13)
        )
        self.status_dot.pack(side="left", padx=(6, 0))
        self.status_dot.pack_forget()

        ctk.CTkLabel(conn, text="Server:").grid(row=0, column=2, padx=(20, 6), pady=14, sticky="e")
        self.server_menu = ctk.CTkOptionMenu(
            conn,
            values=["(sign in first)"],
            command=self._on_server_menu_selected,
            width=220,
            dynamic_resizing=False,
        )
        self.server_menu.grid(row=0, column=3, padx=(0, 14), pady=14, sticky="e")
        self._set_optionmenu_active(self.server_menu, False)

        self.busy_bar = ctk.CTkProgressBar(conn, mode="indeterminate")
        self.busy_bar.grid(row=1, column=0, columnspan=4, padx=14, pady=(0, 12), sticky="ew")
        self.busy_bar.grid_remove()

        # --- tab switcher ---------------------------------------------------
        # CTkTabview's built-in tab selector renders each button's outer
        # corners by blending two *different* background colors together
        # (the window behind it above, the panel behind it below) — a
        # computation that turned out to depend on exact pixel geometry
        # and kept coming out wrong on certain DPI/scaling combinations no
        # matter how it was patched. A plain, standalone CTkButton doesn't
        # have that problem: every one of its corners sits against a
        # single flat background color, the same way the Sign in/Export/
        # Import buttons elsewhere in this window already render cleanly
        # everywhere. So instead of patching CTkTabview further, the tab
        # switcher here is just two ordinary buttons that toggle which
        # content frame is packed — no internal corner-blending involved.
        tab_bar = ctk.CTkFrame(self, fg_color="transparent")
        tab_bar.pack(fill="x", padx=24, pady=(8, 0))

        self.tab_export_btn = ctk.CTkButton(
            tab_bar, text="Export", width=80, command=lambda: self._select_tab("Export")
        )
        self.tab_export_btn.pack(side="left", padx=(14, 8))
        self.tab_import_btn = ctk.CTkButton(
            tab_bar, text="Import", width=80, command=lambda: self._select_tab("Import")
        )
        self.tab_import_btn.pack(side="left")

        self.tab_content = ctk.CTkFrame(self, fg_color="transparent")
        self.tab_content.pack(fill="both", expand=True, padx=24, pady=(8, 20))

        self.export_tab_frame = ctk.CTkFrame(self.tab_content, fg_color="transparent")
        self.import_tab_frame = ctk.CTkFrame(self.tab_content, fg_color="transparent")

        self._build_export_tab(self.export_tab_frame)
        self._build_import_tab(self.import_tab_frame)

        # A CTkScrollbar asks for 200px of height by default; when shown, that
        # request stretched the list taller than its canvas was configured to
        # be (and past its own content), which is what made the show/hide
        # decision in _sync_scrollbar unstable. The grid still stretches the
        # scrollbar to the list's full height, so it needs no height of its own.
        for container in (self.export_list_container, self.import_list_container):
            scrollbar = getattr(container, "_scrollbar", None)
            if scrollbar is not None:
                scrollbar.configure(height=0)

        self._current_tab = None
        self._select_tab("Export")

        self.bind("<Configure>", self._on_resize)

    def _fit_minimum_size(self):
        """Set the window's minimum size to what the layout actually needs.

        Everything is packed top to bottom, so when the window is shorter than
        the content Tk quietly squeezes whatever is packed last -- the log
        console at the bottom -- down to a sliver, and the layout stops
        looking right. The needed height depends on the display scaling and
        fonts, so a hard-coded number goes stale; instead measure both tabs
        (the Import tab is the taller one) and use the larger. 700 and 760
        remain as floors.
        """
        scale = ScalingTracker.get_window_scaling(self) or 1.0
        need_w = need_h = 0
        for name in ("Import", "Export"):  # finish on Export, the startup tab
            self._select_tab(name)
            self.update_idletasks()
            need_w = max(need_w, self.winfo_reqwidth())
            need_h = max(need_h, self.winfo_reqheight())
        min_w = max(760, math.ceil(need_w / scale))
        min_h = max(700, math.ceil(need_h / scale))
        self.minsize(min_w, min_h)
        # Keep the opening size comfortably above the minimum.
        self.geometry(f"{max(860, min_w + 40)}x{max(780, min_h + 20)}")

    def _select_tab(self, name):
        if name == self._current_tab:
            return
        self._current_tab = name
        if name == "Export":
            self.import_tab_frame.pack_forget()
            self.export_tab_frame.pack(fill="both", expand=True)
        else:
            self.export_tab_frame.pack_forget()
            self.import_tab_frame.pack(fill="both", expand=True)
        self._style_toggle_button(self.tab_export_btn, name == "Export")
        self._style_toggle_button(self.tab_import_btn, name == "Import")

    @staticmethod
    def _style_toggle_button(button, selected):
        if selected:
            # Back to each CTkButton's own default (theme accent) styling.
            button.configure(
                fg_color=ctk.ThemeManager.theme["CTkButton"]["fg_color"],
                hover_color=ctk.ThemeManager.theme["CTkButton"]["hover_color"],
                text_color=ctk.ThemeManager.theme["CTkButton"]["text_color"],
                border_width=0,
            )
        else:
            button.configure(
                fg_color="transparent",
                hover_color=("gray85", "gray25"),
                text_color=MUTED,
                border_width=1,
                border_color=("gray70", "gray35"),
            )

    @staticmethod
    def _set_button_active(button, active):
        """Enable/disable a CTkButton, and swap it to a neutral grey while
        disabled instead of leaving it filled amber with faint grey text —
        amber is bright enough that disabled-state text on top of it reads
        too light to be comfortable."""
        if active:
            button.configure(
                state="normal", fg_color=_AMBER, hover_color=_AMBER_HOVER, text_color=_TEXT_ON_AMBER
            )
        else:
            button.configure(
                state="disabled",
                fg_color=_PANEL_HOVER,
                hover_color=_PANEL_HOVER,
                text_color=_TEXT,
                text_color_disabled=_TEXT,
            )

    @staticmethod
    def _set_optionmenu_active(menu, active):
        """Same idea as _set_button_active, for the Server dropdown."""
        if active:
            menu.configure(
                state="normal",
                fg_color=_AMBER,
                button_color=_AMBER_HOVER,
                button_hover_color=_AMBER_PRESSED,
                text_color=_TEXT_ON_AMBER,
            )
        else:
            menu.configure(
                state="disabled",
                fg_color=_PANEL_HOVER,
                button_color=_PANEL_HOVER,
                button_hover_color=_PANEL_HOVER,
                text_color=_TEXT,
                text_color_disabled=_TEXT,
            )

    # ---------------------------------------------------- pulsing glow --
    # A subtle "ready to go" cue on the bottom Export/Import buttons: once a
    # button is active *and* has playlists loaded (and at least one is
    # checked), a sharp blue outline pulses right on the button's own edge —
    # its border_color breathes between a dim and a bright blue. This is
    # drawn by the button itself (border_width/border_color), so the line is
    # crisp, not a separate overlapping widget, and border_width doesn't
    # change customtkinter's overall button footprint, so it never affects
    # this button's own size/position/alignment with anything else in the row.

    _GLOW_STEPS = 60          # steps per full pulse cycle
    _GLOW_INTERVAL_MS = 40    # ms between steps (~2.4s per cycle)

    def _start_glow(self, button):
        if button in self._glow_jobs:
            return  # already pulsing
        self._glow_tick(button, 0)

    def _stop_glow(self, button):
        job = self._glow_jobs.pop(button, None)
        if job is not None:
            self.after_cancel(job)
        try:
            button.configure(border_width=0)
        except Exception:
            pass  # button may have been destroyed

    def _glow_tick(self, button, step):
        try:
            if not button.winfo_exists():
                self._glow_jobs.pop(button, None)
                return
        except Exception:
            self._glow_jobs.pop(button, None)
            return
        t = (step % self._GLOW_STEPS) / self._GLOW_STEPS
        intensity = (math.sin(t * 2 * math.pi) + 1) / 2  # smooth 0..1..0
        button.configure(
            border_width=_GLOW_BORDER_WIDTH, border_color=_blend_hex(_GLOW_BLUE_DIM, _GLOW_BLUE, intensity)
        )
        self._glow_jobs[button] = self.after(
            self._GLOW_INTERVAL_MS, lambda: self._glow_tick(button, step + 1)
        )

    def _update_export_glow(self):
        active = str(self.export_button.cget("state")) == "normal"
        populated = bool(self.export_playlists_cache)
        if active and populated:
            self._start_glow(self.export_button)
        else:
            self._stop_glow(self.export_button)

    def _update_import_glow(self):
        active = str(self.import_button.cget("state")) == "normal"
        populated = bool(self.import_docs)
        if active and populated:
            self._start_glow(self.import_button)
        else:
            self._stop_glow(self.import_button)

    # ------------------------------------------------- action-button state --
    # Whether the bottom Export/Import buttons are enabled depends on more
    # than just "connected"/"file loaded": if the user has unchecked every
    # playlist in the list, there is nothing to act on, so the button goes
    # grey (inactive) even though the underlying data is still there.

    def _update_export_button_state(self):
        for button in self.export_select_buttons:
            button.configure(state="normal" if self.export_checkboxes else "disabled")
        any_checked = any(cb.get() for cb in self.export_checkboxes.values())
        self._set_button_active(
            self.export_button, bool(self.server) and any_checked and not self._exporting
        )
        self._update_export_glow()

    def _update_import_button_state(self):
        for button in self.import_select_buttons:
            button.configure(state="normal" if self.import_checkboxes else "disabled")
        any_checked = any(cb.get() for cb in self.import_checkboxes.values())
        self._set_button_active(
            self.import_button,
            bool(self.server) and bool(self.import_docs) and any_checked and not self._importing,
        )
        self._update_import_glow()

    def _select_export_mode(self, mode):
        if mode == self.export_mode:
            return
        self.export_mode = mode
        self._style_toggle_button(self.mode_separate_btn, mode == "separate")
        self._style_toggle_button(self.mode_combined_btn, mode == "combined")

    def _build_list_heading(self, parent, title, on_select_all):
        """A playlist list's heading with "Select all" and "Deselect all"
        beside it. Returns those two buttons."""
        heading = ctk.CTkFrame(parent, fg_color="transparent")
        heading.pack(fill="x", padx=16, pady=(10, 4))
        ctk.CTkLabel(
            heading, text=title, font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED
        ).pack(side="left", padx=(0, 10))
        buttons = []
        for text, checked in (("Select all", True), ("Deselect all", False)):
            button = ctk.CTkButton(
                heading,
                text=text,
                width=0,
                height=22,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                hover_color=_PANEL_HOVER,
                text_color=_AMBER,
                text_color_disabled=DIM,
                state="disabled",  # until the list has something in it
                command=lambda checked=checked: on_select_all(checked),
            )
            button.pack(side="left", padx=(0, 4))
            buttons.append(button)
        return buttons

    @staticmethod
    def _set_all_checked(checkboxes, checked):
        for checkbox in checkboxes.values():
            if checked:
                checkbox.select()
            else:
                checkbox.deselect()

    def _select_all_exports(self, checked):
        self._set_all_checked(self.export_checkboxes, checked)
        self._update_export_button_state()

    def _select_all_imports(self, checked):
        self._set_all_checked(self.import_checkboxes, checked)
        self._update_import_button_state()

    def _build_export_tab(self, parent):
        list_frame = ctk.CTkFrame(parent, corner_radius=10)
        list_frame.pack(fill="x", padx=4, pady=(4, 8))
        self.export_select_buttons = self._build_list_heading(
            list_frame, "VIDEO PLAYLISTS", self._select_all_exports
        )

        self.export_list_container = ctk.CTkScrollableFrame(list_frame, fg_color="transparent", height=130)
        self.export_list_container.pack(fill="both", padx=10, pady=(0, 10))
        ctk.CTkLabel(
            self.export_list_container,
            text="Sign in and choose a server to see its video playlists.",
            text_color=DIM,
        ).pack(anchor="w", pady=20, padx=6)

        folder_section = ctk.CTkFrame(parent, corner_radius=10)
        folder_section.pack(fill="x", padx=4, pady=8)
        folder_section.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            folder_section, text="OUTPUT FOLDER", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        folder_row = ctk.CTkFrame(folder_section, fg_color="transparent")
        folder_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 14))

        self.output_folder_var = ctk.StringVar(value=str(_default_output_folder()))
        self.output_entry = ctk.CTkEntry(folder_row, textvariable=self.output_folder_var)
        self.output_entry.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(folder_row, text="Browse", width=80, command=self.browse_output_folder).pack(
            side="left", padx=(8, 0)
        )

        mode_section = ctk.CTkFrame(parent, corner_radius=10)
        mode_section.pack(fill="x", padx=4, pady=8)
        ctk.CTkLabel(
            mode_section, text="EXPORT MODE", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        mode_row = ctk.CTkFrame(mode_section, fg_color="transparent")
        mode_row.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 14))
        # Same reasoning as the Export/Import tab switcher above: two plain
        # buttons instead of a CTkSegmentedButton, so corner rendering never
        # depends on blending backgrounds between adjacent segments.
        self.mode_separate_btn = ctk.CTkButton(
            mode_row, text="One file per playlist", command=lambda: self._select_export_mode("separate")
        )
        self.mode_separate_btn.pack(side="left", padx=(0, 8))
        self.mode_combined_btn = ctk.CTkButton(
            mode_row, text="Single combined file", command=lambda: self._select_export_mode("combined")
        )
        self.mode_combined_btn.pack(side="left")
        self.export_mode = None
        self._select_export_mode("separate")

        action_row = ctk.CTkFrame(parent, fg_color="transparent")
        action_row.pack(fill="x", padx=4, pady=(0, 8))
        # Packed exactly like the Browse button above (same width, same
        # side="right"/padx) so their edges line up — the pulsing outline
        # (see _start_glow/_glow_tick) is drawn via this button's own
        # border_width/border_color and never changes its footprint.
        self.export_button = ctk.CTkButton(action_row, text="Export", width=80, command=self.start_export)
        self.export_button.pack(side="right", padx=(0, 14))
        self._set_button_active(self.export_button, False)

        self.export_log = ctk.CTkTextbox(parent, height=90, font=ctk.CTkFont(family="Consolas", size=12))
        self.export_log.pack(fill="x", padx=4, pady=(0, 4))
        self.export_log.configure(state="disabled")

    def _build_import_tab(self, parent):
        file_row = ctk.CTkFrame(parent, corner_radius=10)
        file_row.pack(fill="x", padx=4, pady=(4, 8))
        file_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            file_row,
            text="EXPORTED JSON FILE",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))

        entry_row = ctk.CTkFrame(file_row, fg_color="transparent")
        entry_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 14))
        self.import_file_var = ctk.StringVar(value="")
        # If the user hand-clears this field (rather than picking a new file
        # via Browse), the previously loaded playlist list no longer refers
        # to anything on screen, so drop it rather than leaving stale
        # checkboxes checked against a file path that's no longer shown.
        self.import_file_var.trace_add("write", self._on_import_file_var_changed)
        self.import_file_entry = ctk.CTkEntry(
            entry_row, textvariable=self.import_file_var, placeholder_text="Choose an exported .json file..."
        )
        self.import_file_entry.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(entry_row, text="Browse", width=80, command=self.browse_import_file).pack(
            side="left", padx=(8, 0)
        )

        list_frame = ctk.CTkFrame(parent, corner_radius=10)
        list_frame.pack(fill="x", padx=4, pady=8)
        self.import_select_buttons = self._build_list_heading(
            list_frame, "PLAYLISTS IN FILE", self._select_all_imports
        )
        self.import_list_container = ctk.CTkScrollableFrame(list_frame, fg_color="transparent", height=130)
        self.import_list_container.pack(fill="both", padx=10, pady=(0, 10))
        ctk.CTkLabel(
            self.import_list_container, text="Choose a file to see the playlists inside it.", text_color=DIM
        ).pack(anchor="w", pady=20, padx=6)

        options = ctk.CTkFrame(parent, corner_radius=10)
        options.pack(fill="x", padx=4, pady=8)
        ctk.CTkLabel(
            options,
            text="IF A PLAYLIST ALREADY EXISTS",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        self.conflict_menu = ctk.CTkOptionMenu(options, values=["Skip", "Replace", "Duplicate"])
        self.conflict_menu.set("Skip")
        self.conflict_menu.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 14))

        action_row = ctk.CTkFrame(parent, fg_color="transparent")
        action_row.pack(fill="x", padx=4, pady=(0, 8))
        self.import_button = ctk.CTkButton(action_row, text="Import", width=80, command=self.start_import)
        self.import_button.pack(side="right", padx=(0, 14))
        self._set_button_active(self.import_button, False)

        self.import_log = ctk.CTkTextbox(parent, height=90, font=ctk.CTkFont(family="Consolas", size=12))
        self.import_log.pack(fill="x", padx=4, pady=(0, 4))
        self.import_log.configure(state="disabled")

    # ----------------------------------------------------------- helpers --

    def log(self, box, message):
        box.configure(state="normal")
        box.insert("end", message + "\n")
        box.see("end")
        box.configure(state="disabled")

    def _hide_widget(self, widget):
        """Hide a widget under whichever geometry manager placed it, and
        remember how, so _show_widget can restore it exactly."""
        manager = widget.winfo_manager()
        if manager == "grid":
            widget._playvior_saved_geo = ("grid", widget.grid_info())
            widget.grid_remove()
        elif manager == "pack":
            widget._playvior_saved_geo = ("pack", widget.pack_info())
            widget.pack_forget()
        elif manager == "place":
            widget._playvior_saved_geo = ("place", widget.place_info())
            widget.place_forget()

    def _show_widget(self, widget):
        saved = getattr(widget, "_playvior_saved_geo", None)
        if widget.winfo_manager():
            return  # already shown
        if not saved:
            return  # was never hidden by us
        manager, info = saved
        # grid_info()/pack_info()/place_info() report real, already-scaled
        # pixel values. CustomTkinter widgets override grid()/pack()/place()
        # to multiply padding by the display scale factor, so replaying the
        # saved values through those overrides compounds the padding by that
        # factor on every hide/show cycle (x1.25 at 125% scaling) -- after a
        # few window resizes the scrollbar's cell grew to hundreds of pixels
        # tall, ballooning the list panel and finally making Windows refuse
        # the canvas buffer ("CreateDIBSection"). Go straight to Tk's own
        # methods so the values are restored exactly as saved.
        if manager == "grid":
            tkinter.Grid.grid_configure(widget, **info)
        elif manager == "pack":
            tkinter.Pack.pack_configure(widget, **info)
        elif manager == "place":
            tkinter.Place.place_configure(widget, **info)

    def _sync_scrollbar(self, frame):
        """
        CTkScrollableFrame always allocates a scrollbar track, even when
        every row fits without scrolling. Show it only when the content
        actually overflows the visible area, and hide it otherwise.

        This reaches into customtkinter's internal _parent_canvas /
        _scrollbar attributes, since there's no public API for this. It
        also re-checks a couple of times shortly after, since right after
        populating the list Tk may not have finished laying it out yet
        (winfo_height() can still read a stale/placeholder value), which
        would otherwise make this decide wrong and never correct itself.
        """

        def attempt():
            canvas = getattr(frame, "_parent_canvas", None)
            scrollbar = getattr(frame, "_scrollbar", None)
            if canvas is None or scrollbar is None:
                return
            # update_idletasks() below can deliver a pending <Configure>
            # event, which would land back here; don't re-enter.
            if self._syncing_scrollbar:
                return
            self._syncing_scrollbar = True
            try:
                frame.update_idletasks()
                bbox = canvas.bbox("all")
                content_height = (bbox[3] - bbox[1]) if bbox else 0
                # Compare against the canvas's *configured* height, not its
                # live one. The live height changes when the scrollbar is
                # shown or hidden, so judging by it made the decision depend
                # on its own outcome and flip back and forth forever.
                visible_height = canvas.winfo_reqheight()
                if visible_height <= 1:
                    return  # not laid out yet; a later retry will catch it
                if content_height > visible_height:
                    self._show_widget(scrollbar)
                else:
                    self._hide_widget(scrollbar)
            except Exception:
                pass
            finally:
                self._syncing_scrollbar = False

        attempt()
        self.after(60, attempt)
        self.after(250, attempt)

    def _on_resize(self, event=None):
        # A <Configure> binding on the root also fires for every child
        # widget that changes size (including the ones _sync_scrollbar
        # itself touches), so only react to the window's own resize, and
        # coalesce bursts of them into a single check.
        if event is not None and event.widget is not self:
            return
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(50, self._apply_resize)

    def _apply_resize(self):
        self._resize_job = None
        self._sync_scrollbar(self.export_list_container)
        self._sync_scrollbar(self.import_list_container)

    # -------------------------------------------------------- busy state --
    # Sign-in and server-connect both wait on real network round trips
    # (the browser approval, then plexapi probing possible connection
    # routes to the server) that we can't meaningfully shortcut — so
    # instead we make the wait itself legible: an indeterminate progress
    # bar plus a "Just a moment..." status message, so it's clear the app
    # is still working rather than frozen.

    def _start_busy(self, label):
        self._busy_active = True
        self.status_label.configure(text=f"{label} Just a moment...")
        self.busy_bar.grid()
        self.busy_bar.start()

    def _stop_busy(self, final_text):
        self._busy_active = False
        self.busy_bar.stop()
        self.busy_bar.grid_remove()
        self.status_label.configure(text=final_text)

    def browse_output_folder(self):
        chosen = filedialog.askdirectory(title="Choose output folder")
        if chosen:
            self.output_folder_var.set(chosen)

    def browse_import_file(self):
        chosen = filedialog.askopenfilename(
            title="Choose an exported playlist file", filetypes=[("JSON files", "*.json")]
        )
        if chosen:
            self.import_file_var.set(chosen)
            self.load_import_file(chosen)

    # ------------------------------------------------------- update check --
    # Started from the __main__ block rather than __init__, so that merely
    # creating the window (as the tests do) never goes on the network.

    def check_for_update(self):
        """Ask in the background whether a newer release exists."""
        version = _app_version()
        if version:
            threading.Thread(target=self._update_worker, args=(version,), daemon=True).start()

    def _update_worker(self, version):
        latest = newer_release(version)
        if latest:
            self.after(0, self._show_update_notice, latest)

    def _show_update_notice(self, latest):
        """A link beside the version number to the download page."""
        self.update_button = ctk.CTkButton(
            self._title_row,
            text=f"Update available: {latest}",
            width=0,
            height=22,
            font=ctk.CTkFont(size=13, underline=True),
            fg_color="transparent",
            hover_color=_PANEL_HOVER,
            text_color=_AMBER,
            command=lambda: webbrowser.open(RELEASES_PAGE),
        )
        self.update_button.pack(side="left", padx=(8, 0), pady=(0, 5), anchor="s")

    # ------------------------------------------------------------ sign-in --
    # Runs plexapi's real PIN/OAuth flow (MyPlexPinLogin) in a background
    # thread so the window never freezes while waiting on the browser
    # approval. UI updates are marshalled back via self.after(...).

    def start_login(self):
        self.status_dot.pack_forget()
        self.signin_button.configure(
            text="Signing in...", state="disabled", text_color_disabled=_TEXT_ON_AMBER
        )
        self._start_busy("Waiting for approval in your browser...")
        threading.Thread(target=self._login_worker, daemon=True).start()

    def _login_worker(self):
        try:
            pinlogin = MyPlexPinLogin(oauth=True)
            webbrowser.open(pinlogin.oauthUrl())
            pinlogin.run(timeout=120)
            pinlogin.waitForLogin()
            if not pinlogin.token:
                self.after(0, self._login_failed, "Sign-in timed out or was not approved.")
                return
            account = MyPlexAccount(token=pinlogin.token)
            resources = [r for r in account.resources() if r.provides == "server"]
            self.after(0, self._login_succeeded, account, resources)
        except Exception as exc:
            self.after(0, self._login_failed, str(exc))

    def _login_succeeded(self, account, resources):
        self.account = account
        self.resources = resources
        names = [r.name for r in resources] or ["(no servers found)"]
        self._stop_busy(f"Signed in as {account.username}")
        display_names = [_truncate_server_name(n) for n in names]
        self._server_name_by_display = dict(zip(display_names, names, strict=True))
        self.server_menu.configure(values=display_names)
        self._set_optionmenu_active(self.server_menu, bool(resources))
        self.server_menu.set(display_names[0])
        if resources:
            # A server connection attempt starts immediately below (and its
            # own status message will replace "Signed in as ..." right
            # away), so the button stays "Connecting..." rather than
            # jumping to "Signed in" early -- on_server_selected takes it
            # from here and _connect_succeeded/_connect_failed settle it.
            self.on_server_selected(names[0])
        else:
            self.signin_button.configure(
                text="Signed in", state="disabled", text_color_disabled=_TEXT_ON_AMBER
            )

    def _login_failed(self, message):
        self._stop_busy(f"Sign-in failed: {message}")
        self.signin_button.configure(text="Sign in with Plex", state="normal")

    def _on_server_menu_selected(self, display_value):
        """The dropdown shows a possibly-truncated label; translate it back
        to the real server name before handing it to on_server_selected."""
        self.on_server_selected(self._server_name_by_display.get(display_value, display_value))

    def on_server_selected(self, name):
        # Drop the previous server and its playlists straight away, so nothing
        # can act on it while this connection is pending or after it fails.
        self.server = None
        self._connect_attempt += 1
        self.status_dot.pack_forget()
        self._start_busy(f"Connecting to {name}...")
        self.signin_button.configure(
            text="Connecting...", state="disabled", text_color_disabled=_TEXT_ON_AMBER
        )
        self._reset_export_list(f"Connecting to {name}...")
        self._update_import_button_state()
        threading.Thread(
            target=self._connect_worker, args=(name, self._connect_attempt), daemon=True
        ).start()

    def _connect_worker(self, name, attempt):
        try:
            resource = next(r for r in self.resources if r.name == name)
            server = resource.connect()
            self.after(0, self._connect_succeeded, server, name, attempt)
        except Exception as exc:
            self.after(0, self._connect_failed, str(exc), attempt)

    def _connect_succeeded(self, server, name, attempt):
        if attempt != self._connect_attempt:
            return  # the user has since chosen another server
        self.server = server
        self._stop_busy(f"Connected to {name}")
        self.status_dot.pack(side="left", padx=(6, 0))
        self.signin_button.configure(
            text="Signed in", state="disabled", text_color_disabled=_TEXT_ON_AMBER
        )
        self.refresh_export_playlists()
        self._update_import_button_state()

    def _connect_failed(self, message, attempt):
        if attempt != self._connect_attempt:
            return  # the user has since chosen another server
        self._stop_busy(f"Connection failed: {message}")
        self.signin_button.configure(
            text="Signed in", state="disabled", text_color_disabled=_TEXT_ON_AMBER
        )
        self._reset_export_list("Couldn't connect. Choose a server to try again.")

    # ------------------------------------------------------------ export --

    def _clear_export_list(self):
        for child in self.export_list_container.winfo_children():
            child.destroy()
        self.export_checkboxes = {}
        self.export_playlists_cache = []

    def _reset_export_list(self, message, color=DIM):
        """Empty the export playlist list and show a message in its place."""
        self._clear_export_list()
        ctk.CTkLabel(self.export_list_container, text=message, text_color=color).pack(
            anchor="w", pady=20, padx=6
        )
        self._sync_scrollbar(self.export_list_container)
        self._update_export_button_state()

    def refresh_export_playlists(self):
        """Load the server's playlists in the background."""
        self._reset_export_list("Loading playlists...")
        threading.Thread(
            target=self._playlists_worker, args=(self.server, self._connect_attempt), daemon=True
        ).start()

    def _playlists_worker(self, server, attempt):
        try:
            # Counting a playlist's items is a server request too, so it is
            # done here rather than while the list is being built.
            loaded = [(pl, len(pl.items())) for pl in get_video_playlists(server)]
            self.after(0, self._show_playlists, loaded, attempt)
        except Exception as exc:
            self.after(0, self._playlists_failed, str(exc), attempt)

    def _playlists_failed(self, message, attempt):
        if attempt != self._connect_attempt:
            return  # the user has since chosen another server
        self._reset_export_list(
            f"Couldn't load playlists: {message}\nChoose the server again to retry.", BAD
        )

    def _show_playlists(self, loaded, attempt):
        if attempt != self._connect_attempt:
            return  # the user has since chosen another server
        if not loaded:
            self._reset_export_list("No video playlists found on this server.")
            return

        self._clear_export_list()
        self.export_playlists_cache = [pl for pl, _ in loaded]
        for index, (pl, item_count) in enumerate(loaded):
            row = ctk.CTkFrame(self.export_list_container, fg_color="transparent")
            row.pack(fill="x", pady=3)
            cb = ctk.CTkCheckBox(
                row, text=pl.title, command=self._update_export_button_state, **_CHECKBOX_OPTIONS
            )
            cb.select()
            cb.pack(side="left")
            ctk.CTkLabel(row, text=f"{item_count} items", text_color=DIM).pack(side="right", padx=8)
            self.export_checkboxes[index] = cb

        self._sync_scrollbar(self.export_list_container)
        self._update_export_button_state()

    def start_export(self):
        selected = [
            self.export_playlists_cache[i] for i, cb in self.export_checkboxes.items() if cb.get()
        ]
        if not selected:
            messagebox.showwarning("Playvior", "Select at least one playlist to export.")
            return

        mode = self.export_mode
        output_dir = Path(self.output_folder_var.get())

        self._exporting = True
        self._update_export_button_state()
        self.log(self.export_log, f"Exporting {len(selected)} playlist(s)...")
        # The worker gets the server as it is now; self.server can change while
        # it runs if the user picks another one.
        threading.Thread(
            target=self._export_worker, args=(self.server, selected, mode, output_dir), daemon=True
        ).start()

    def _export_worker(self, server, playlists, mode, output_dir):
        try:
            if mode == "separate":
                written = export_separate_files(playlists, server, output_dir)
                for path in written:
                    self.after(0, self.log, self.export_log, f"Wrote {path.name}")
            else:
                path = export_combined_file(playlists, server, output_dir)
                self.after(0, self.log, self.export_log, f"Wrote {path.name}")
            self.after(0, self.log, self.export_log, "Done.")
        except Exception as exc:
            self.after(0, self.log, self.export_log, f"Export failed: {exc}")
        finally:
            self.after(0, self._export_finished)

    def _export_finished(self):
        self._exporting = False
        self._update_export_button_state()

    # ------------------------------------------------------------ import --

    def _on_import_file_var_changed(self, *_args):
        if not self.import_file_var.get().strip():
            self._clear_import_playlists()

    def _clear_import_playlists(self):
        for child in self.import_list_container.winfo_children():
            child.destroy()
        self.import_checkboxes = {}
        self.import_docs = []
        ctk.CTkLabel(
            self.import_list_container, text="Choose a file to see the playlists inside it.", text_color=DIM
        ).pack(anchor="w", pady=20, padx=6)
        self._sync_scrollbar(self.import_list_container)
        self._update_import_button_state()

    def load_import_file(self, path):
        for child in self.import_list_container.winfo_children():
            child.destroy()
        self.import_checkboxes = {}

        try:
            docs = load_playlist_docs(Path(path))
        except Exception as exc:
            ctk.CTkLabel(
                self.import_list_container, text=f"Couldn't read file: {exc}", text_color=BAD
            ).pack(anchor="w", pady=20, padx=6)
            self.import_docs = []
            self._sync_scrollbar(self.import_list_container)
            self._update_import_button_state()
            return

        self.import_docs = docs
        for index, doc in enumerate(docs):
            row = ctk.CTkFrame(self.import_list_container, fg_color="transparent")
            row.pack(fill="x", pady=3)
            cb = ctk.CTkCheckBox(
                row, text=doc["playlist_title"], command=self._update_import_button_state, **_CHECKBOX_OPTIONS
            )
            cb.select()
            cb.pack(side="left")
            ctk.CTkLabel(row, text=f"{doc['item_count']} items", text_color=DIM).pack(side="right", padx=8)
            self.import_checkboxes[index] = cb

        self._sync_scrollbar(self.import_list_container)
        self._update_import_button_state()

    def start_import(self):
        selected_docs = [
            self.import_docs[i] for i, cb in self.import_checkboxes.items() if cb.get()
        ]
        if not selected_docs:
            messagebox.showwarning("Playvior", "Select at least one playlist to import.")
            return
        if not self.server:
            messagebox.showwarning("Playvior", "Sign in and choose a target server first.")
            return

        conflict_map = {"Skip": "skip", "Replace": "replace", "Duplicate": "rename"}
        on_conflict = conflict_map[self.conflict_menu.get()]

        self._importing = True
        self._update_import_button_state()
        self.log(self.import_log, "Indexing target server library...")
        threading.Thread(
            target=self._import_worker, args=(self.server, selected_docs, on_conflict), daemon=True
        ).start()

    def _import_worker(self, server, docs, on_conflict):
        try:
            idx = build_library_index(server)
            self.after(0, self.log, self.import_log, "Importing...")
            created = set()  # so "Replace" can't delete what this run just made
            for doc in docs:
                result = import_playlist(
                    server, doc, idx, on_conflict=on_conflict, created_keys=created
                )
                if result.skipped_reason:
                    self.after(0, self.log, self.import_log, f"⚠️ {result.playlist_title}: {result.skipped_reason}")
                    continue
                self.after(
                    0,
                    self.log,
                    self.import_log,
                    f"✅ {result.playlist_title}: {len(result.matched)} matched, {len(result.unmatched)} unmatched",
                )
                for entry in result.unmatched:
                    label = (
                        entry["title"]
                        if entry["type"] == "movie"
                        else (
                            f"{entry.get('show_title')} S{entry.get('season_number')}"
                            f"E{entry.get('episode_number')} - {entry['title']}"
                        )
                    )
                    self.after(0, self.log, self.import_log, f"    - {label}")
            self.after(0, self.log, self.import_log, "Done.")
        except Exception as exc:
            self.after(0, self.log, self.import_log, f"Import failed: {exc}")
        finally:
            self.after(0, self._import_finished)

    def _import_finished(self):
        self._importing = False
        self._update_import_button_state()


if __name__ == "__main__":
    app = PlayviorApp()
    app.after(0, app.check_for_update)
    app.mainloop()
