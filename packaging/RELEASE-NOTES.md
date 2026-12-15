## Installation

### macOS (Apple Silicon)

Die App ist nicht notarisiert. Über den Browser geladen, startet macOS sie nicht
(das Icon hüpft nur im Dock). Deshalb im **Terminal** laden und öffnen:

```sh
curl -L -o ~/Downloads/pytlock.dmg https://github.com/effzett/pytlock/releases/download/v@@VERSION@@/pytlock-macos-arm64.dmg
open ~/Downloads/pytlock.dmg
```

Im geöffneten Fenster `pytlock.app` auf „Programme“ ziehen (eine ältere Version
vorher in den Papierkorb legen), Disk-Image auswerfen, pytlock starten.

Kommandozeile (optional): den Befehl `pytlock` einmalig einrichten, danach
neues Terminalfenster öffnen:

```sh
mkdir -p ~/bin
printf '#!/bin/sh\nexec /Applications/pytlock.app/Contents/MacOS/pytlock "$@"\n' > ~/bin/pytlock
chmod +x ~/bin/pytlock
grep -q 'HOME/bin' ~/.zshrc 2>/dev/null || echo 'export PATH="$HOME/bin:$PATH"' >> ~/.zshrc
```

### Windows 10/11 (x64)

`pytlock-windows-x64-setup.exe` laden und ausführen; Adminrechte sind nicht
nötig. SmartScreen warnt, weil das Programm nicht signiert ist: „Weitere
Informationen“ → „Trotzdem ausführen“. Ohne Installation:
`pytlock-windows-x64-portable.zip` entpacken und `pytlock\pytlock.exe` starten.
Kommandozeile: `pytlock-cli.exe` im Programmordner, nach der Installation
`& "$env:LOCALAPPDATA\Programs\pytlock\pytlock-cli.exe" --version`.

### Debian/Ubuntu (x86_64)

```sh
curl -LO https://github.com/effzett/pytlock/releases/download/v@@VERSION@@/pytlock_@@VERSION@@_amd64.deb
sudo apt install ./pytlock_@@VERSION@@_amd64.deb
```

Start über das Anwendungsmenü oder mit `pytlock`; mit Argumenten ist `pytlock` die
Kommandozeile. Entfernen: `sudo apt remove pytlock`.

Prüfsummen: `SHA256SUMS.txt` (macOS: `shasum -a 256 <datei>`, Linux: `sha256sum <datei>`).

<details>
<summary><b>English</b></summary>

**macOS (Apple Silicon):** the app is not notarized; downloaded with a browser,
macOS will not start it. Download and open it in the **Terminal**:

```sh
curl -L -o ~/Downloads/pytlock.dmg https://github.com/effzett/pytlock/releases/download/v@@VERSION@@/pytlock-macos-arm64.dmg
open ~/Downloads/pytlock.dmg
```

Drag `pytlock.app` to “Applications” (move an older version to the Trash first),
eject the disk image, start pytlock. Command line (optional): run the four
lines from the German section above once, then open a new Terminal window.

**Windows 10/11 (x64):** run `pytlock-windows-x64-setup.exe` (no admin rights
needed). SmartScreen warns because the program is not signed: “More info” →
“Run anyway”. Without installation: unpack `pytlock-windows-x64-portable.zip`
and start `pytlock\pytlock.exe`. Command line: `pytlock-cli.exe` in the
program folder.

**Debian/Ubuntu (x86_64):**

```sh
curl -LO https://github.com/effzett/pytlock/releases/download/v@@VERSION@@/pytlock_@@VERSION@@_amd64.deb
sudo apt install ./pytlock_@@VERSION@@_amd64.deb
```

`pytlock` starts the GUI; with arguments it is the command line.

Checksums: `SHA256SUMS.txt`.

</details>

Verschlüsseln und Entschlüsseln brauchen eine Internetverbindung. ·
Encrypting and decrypting need an internet connection.

Lizenz: MIT. Enthält Qt/PySide6 @@QT_VERSION@@ unter der LGPL-3.0; Quellcode:
[qt-src-@@QT_VERSION@@](https://github.com/effzett/pytlock/releases/tag/qt-src-@@QT_VERSION@@). ·
License: MIT. Contains Qt/PySide6 @@QT_VERSION@@ under the LGPL-3.0; source code at the link above.
