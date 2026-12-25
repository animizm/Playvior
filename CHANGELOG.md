# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.4] - 2026-12-24

### Changed

- Updated the README screenshots.

### Added

- The GUI checks GitHub for a newer release when it starts, and shows an
  "Update available" link beside the version number if there is one. The
  privacy policy describes the request.

## [0.1.3] - 2026-12-22

### Changed

- The GUI's default output folder is now a `Playvior` folder in your
  Documents, instead of `exported_playlists` wherever the app was started.
- The Linux build pins `appimagetool` 1.9.1 and the AppImage runtime, and
  checks their hashes, instead of using the latest rolling builds.
- The README notes that the macOS download is for Apple Silicon.
- Updated the README screenshots.

### Fixed

- Fixed exporting from the installed app with the default output folder, which
  pointed inside the read-only install folder on Windows.
- Importing with "Replace" (or "Skip") now only considers video playlists, so
  a music or photo playlist with the same name is no longer deleted. The old
  playlist is also deleted only after its replacement has been created.
- Exporting one file per playlist no longer overwrites one playlist with
  another whose name produces the same filename (such as "Sci/Fi" and
  "Sci:Fi", or "Kids" and "kids"). Later ones get a number: `Sci_Fi (2).json`.
- Choosing another server now disconnects from the previous one at once, so a
  failed or slow connection can't leave Export or Import acting on it.
- Ticking a checkbox while an export or import is running no longer re-enables
  the button and lets a second run start.
- Playlists that share a title can now be ticked separately, and importing two
  of them from one file no longer makes the second skip or replace the first.
- The window no longer freezes while a server's playlists load, and a loading
  error is now shown.
- The command-line scripts now open your browser to sign in, as described.
- A missing or wrong `--server-name` now gives a short message listing your
  servers, instead of a traceback that named the option wrongly.
- The command-line scripts no longer crash when their output is redirected and
  a title or symbol can't be written in that encoding.

### Added

- "Select all" and "Deselect all" beside the playlist lists on the Export and
  Import tabs.
- Unit tests (`python -m unittest discover -s tests`), run by GitHub Actions on
  pushes to `main` and on pull requests.

## [0.1.2] - 2026-11-28

### Changed

- The Python requirement is now 3.10+ (was 3.9+). Python 3.9 and 3.10 are end
  of life, and PlexAPI 4.18 and newer need 3.10 or later.
- Minimum dependency versions are now `customtkinter>=6.0.0` and
  `plexapi>=4.18.3`.
- The dropdown boxes (Server and "If a playlist already exists") are now the
  same height as the buttons.
- The dropdown chevron is now a sharper, pointed "V" that is centered in its
  button box and no longer clipped on the right.
- The Windows and macOS installer builds use Python 3.13 (the Linux build uses
  Ubuntu 24.04's own Python 3.12), and the Windows build pins Inno Setup 6.7.1
  so a future Inno Setup 7 release can't break the build.
- The playlist checkboxes are smaller (18px instead of 24px).
- The window header now shows the version number beside the Playvior name. The
  installers bundle the `VERSION` file so it also shows in installed builds.
- Updated the README screenshots.

### Added

- Releases now include a `SHA256SUMS.txt` file with the SHA-256 checksum of
  each installer, so downloads can be verified. See `packaging/README.md`.
- Installer metadata: the publisher is now "Scott Atkins" and the support,
  publisher and update links point to the project's GitHub issues, home page
  and releases (they previously pointed to `https://github.com/`).
  - Windows: the setup program and `Playvior.exe` now carry company, product
    name, version and copyright details on their Properties → Details tab.
    The app is listed in Settings → Apps as "Playvior" instead of "Playvior
    version 0.1.2"; its version still appears in the Version column.
  - macOS: the app has a bundle identifier (`com.animizm.playvior`), display
    name, version, copyright and Utilities category.
  - Linux: the AppImage includes AppStream metadata (developer, license,
    home page and issue-tracker links) and a keywords/generic name in its
    desktop entry.

## [0.1.1] - 2026-10-27

### Changed

- Rounded corners on buttons and frames are now drawn with CustomTkinter's
  default antialiased glyph rendering instead of forced canvas polygons, so
  they are smooth and even instead of stair-stepped. The dropdown chevron and
  checkbox checkmark keep their own pinned drawing methods.
- Export tab: Output Folder and Export Mode are now separate sections, with
  Export Mode below Output Folder.
- The window's minimum size is now measured from the layout itself (taller on
  the Import tab) instead of a fixed value, so the log console at the bottom
  is no longer squeezed when the window is made small.

### Fixed

- Fixed a crash after connecting to a server (Windows "CreateDIBSection"
  error, with duplicated Export/Import tab buttons). The scrollbar-sync code
  re-triggered itself on every child-widget resize until Windows ran out of
  graphics handles. It now reacts only to the window's own resize, debounces
  the check, and can no longer re-enter itself.
- Fixed the playlist list ballooning to fill the window, pushing the options
  and log console out of view (and eventually raising the same "CreateDIBSection"
  error) when the window was resized. Hiding and re-showing the list's
  scrollbar compounded its padding by the display scale factor each time; the
  saved layout is now restored exactly.
- Fixed the list scrollbar flickering on and off, and often showing the wrong
  state. Whether it is needed is now judged against the list's fixed height
  rather than its own current size, and the scrollbar no longer asks for extra
  height of its own.

## [0.1.0] - 2026-09-27

Initial public release.

### Added

- Command-line scripts for exporting (`export_playlists.py`) and importing
  (`import_playlists.py`) Plex video playlists as portable JSON files.
  - Matches items on import by external GUID (IMDb/TMDb/TVDB) first,
    falling back to title/year (movies) or show/season/episode (episodes).
  - Export as one file per playlist, or a single combined backup file.
  - Configurable conflict handling on import: skip, replace, or duplicate
    a playlist that already exists on the target server.
  - Plex sign-in via either the PIN/OAuth browser flow or a direct
    server URL + token.
- Desktop GUI (`gui.py`, built with CustomTkinter) as a friendlier front
  end onto the same export/import logic:
  - Sign in with Plex, choose a server, and browse its video playlists.
  - Export and Import tabs with per-playlist checklists.
  - Export/Import action buttons that enable only once a server is
    connected, playlists are loaded, and at least one is checked; a
    pulsing blue outline highlights the button once it's ready to go.
  - Custom application icon and window branding.
- Cross-platform support: Linux, Windows, and macOS.
- Packaged installer builds for Windows (`PlayviorSetup-<version>.exe` via
  Inno Setup), macOS (`Playvior-<version>.dmg`), and Linux
  (`Playvior-<version>-x86_64.AppImage`), built automatically by a GitHub
  Actions workflow whenever a `v*` tag is pushed and attached to the
  resulting release. See `packaging/README.md` for details and local build
  instructions.

[0.1.4]: https://github.com/animizm/Playvior/releases/tag/v0.1.4
[0.1.3]: https://github.com/animizm/Playvior/releases/tag/v0.1.3
[0.1.2]: https://github.com/animizm/Playvior/releases/tag/v0.1.2
[0.1.1]: https://github.com/animizm/Playvior/releases/tag/v0.1.1
[0.1.0]: https://github.com/animizm/Playvior/releases/tag/v0.1.0
