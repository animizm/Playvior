# Building installers

Playvior's GUI can be packaged into a native installer for Windows, macOS,
and Linux, using [PyInstaller](https://pyinstaller.org/) plus a small
OS-specific packaging step. The easiest way to get all three is to let CI do
it (see below) — a GUI binary can only be built on the OS it targets, so
producing all three from one machine isn't possible.

## Automated (recommended): GitHub Actions

`.github/workflows/build-installers.yml` builds all three installers on
GitHub-hosted Windows/macOS/Linux runners.

- **Push a tag** like `v<version>` to build and attach installers to a new
  GitHub Release automatically:

  ```bash
  git tag v<version>
  git push origin v<version>
  ```

- **Or trigger it manually** without tagging, from the repo's Actions tab →
  "Build installers" → "Run workflow". The three installers are then
  attached to that run as downloadable artifacts instead of a release.

Each release also includes a `SHA256SUMS.txt` listing the SHA-256 checksum of
the three installers. To verify a download, put it in the same folder as the
installer and run `sha256sum -c --ignore-missing SHA256SUMS.txt` (Linux), or
compare the output of `shasum -a 256 <file>` (macOS) or
`Get-FileHash <file>` (Windows PowerShell) against the matching line.

The version number embedded in filenames and the Windows installer comes
from the top-level `VERSION` file — bump that alongside `CHANGELOG.md` when
cutting a release.

## Building locally

You only need the steps for your own OS.

### Windows → `PlayviorSetup-<version>.exe`

1. `pip install -r requirements.txt pyinstaller`
2. Build the executable. The first command writes the version details
   (company, product name, version, copyright) that show up on the exe's
   Properties → Details tab, from the `VERSION` file:
   ```powershell
   python packaging\windows\make_version_info.py
   pyinstaller --noconfirm --onefile --windowed --name Playvior `
     --icon assets\playvior.ico --version-file build\version_info.txt `
     --add-data "assets;assets" --add-data "VERSION;." gui.py
   ```
3. Install [Inno Setup](https://jrsoftware.org/isinfo.php), then compile
   `packaging\windows\installer.iss` — either open it in the Inno Setup
   Compiler GUI and click Build, or from a command prompt with `iscc.exe`
   on `PATH`:
   ```powershell
   iscc /DMyAppVersion=<version> packaging\windows\installer.iss
   ```
   The installer is written to `dist\installer\PlayviorSetup-<version>.exe`.

The installer isn't code-signed (that needs a paid code-signing
certificate), so Windows SmartScreen may warn on first run; users can click
"More info" → "Run anyway".

### macOS → `Playvior-<version>.dmg`

1. `pip install -r requirements.txt pyinstaller`
2. Generate an `.icns` from the existing PNGs (one-time, or whenever the
   icon changes):
   ```bash
   ICONSET=Playvior.iconset
   mkdir "$ICONSET"
   cp assets/playvior_16.png  "$ICONSET/icon_16x16.png"
   cp assets/playvior_32.png  "$ICONSET/icon_16x16@2x.png"
   cp assets/playvior_32.png  "$ICONSET/icon_32x32.png"
   cp assets/playvior_64.png  "$ICONSET/icon_32x32@2x.png"
   cp assets/playvior_128.png "$ICONSET/icon_128x128.png"
   cp assets/playvior_256.png "$ICONSET/icon_128x128@2x.png"
   cp assets/playvior_256.png "$ICONSET/icon_256x256.png"
   cp assets/playvior_256.png "$ICONSET/icon_256x256@2x.png"
   iconutil -c icns "$ICONSET" -o assets/Playvior.icns
   ```
3. Build the `.app`:
   ```bash
   pyinstaller --noconfirm --windowed --name Playvior \
     --osx-bundle-identifier com.animizm.playvior \
     --icon assets/Playvior.icns --add-data "assets:assets" --add-data "VERSION:." gui.py
   ```
4. Fill in the app's display name, version, copyright and category, then
   re-sign it (editing `Info.plist` breaks PyInstaller's ad-hoc signature):
   ```bash
   sh packaging/macos/set_metadata.sh dist/Playvior.app <version>
   ```
5. Package it as a `.dmg`:
   ```bash
   STAGING=dist/dmg-staging
   mkdir -p "$STAGING"
   cp -R dist/Playvior.app "$STAGING/"
   ln -s /Applications "$STAGING/Applications"
   hdiutil create -volname Playvior -srcfolder "$STAGING" \
     -ov -format UDZO dist/Playvior-<version>.dmg
   ```

The app isn't signed or notarized (that needs a paid Apple Developer
account), so Gatekeeper will call it "unidentified developer" on first
launch; users right-click the app → Open → Open, once, to bypass that.

### Linux → `Playvior-<version>-x86_64.AppImage`

1. Make sure the Tk binding matches your Python's version, e.g.
   `sudo apt install python3-tk` (Debian/Ubuntu) or the equivalent for your
   distro — otherwise PyInstaller silently drops `tkinter` from the build
   and the binary won't start.
2. `pip install -r requirements.txt pyinstaller`
3. Build the executable:
   ```bash
   pyinstaller --noconfirm --onefile --name playvior \
     --add-data "assets:assets" --add-data "VERSION:." gui.py
   ```
4. Assemble the AppDir and build the AppImage:
   ```bash
   mkdir -p AppDir/usr/bin
   cp dist/playvior AppDir/usr/bin/playvior
   chmod +x AppDir/usr/bin/playvior
   cp assets/playvior_256.png AppDir/playvior.png
   cp packaging/linux/playvior.desktop AppDir/playvior.desktop
   mkdir -p AppDir/usr/share/metainfo
   cp packaging/linux/io.github.animizm.Playvior.metainfo.xml AppDir/usr/share/metainfo/
   cp packaging/linux/AppRun AppDir/AppRun
   chmod +x AppDir/AppRun

   curl -sSfL -o appimagetool.AppImage \
     https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
   curl -sSfL -o runtime-x86_64 \
     https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
   chmod +x appimagetool.AppImage
   ARCH=x86_64 ./appimagetool.AppImage --no-appstream --runtime-file runtime-x86_64 \
     AppDir dist/Playvior-<version>-x86_64.AppImage
   ```
   CI also checks both downloads against the SHA-256 hashes recorded in
   `.github/workflows/build-installers.yml`.

The resulting `.AppImage` is a single file: users `chmod +x` it and
double-click (or run) it directly — no install step, no root required.
