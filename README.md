# my-linux-setup

Portable setup for this Fedora KDE Plasma 6 workstation (Wayland, x86-64). It restores the desktop and tools, not a disk image or the contents of your old home directory.

## Restore on a new machine

Install **Fedora KDE Plasma Desktop**, sign in as your regular user, then run:

```bash
sudo dnf install -y git
git clone https://github.com/onlyinfedora/my-linux-setup.git ~/my-linux-setup
cd ~/my-linux-setup
bash install.sh
```

Log out and back in after the install. The script uses `sudo` for DNF, clock/browser defaults and changing the login shell. Plasma's panel may briefly disappear while its layout is restored. Keep the clone on an always-mounted disk: the terminal, shell and VS Code settings use symlinks. Plasma and app files that need to be writable are copied instead. Replaced user files are moved into a timestamped folder under `~/.dotfiles-backup/`.

| Area | Restored |
| --- | --- |
| Desktop | Centered macOS-style dock and hover magnification, pinned launchers, Fedora Launchpad, system tray, two-line clock, bottom-right notifications, FlyingKonqui wallpaper, KWin/WhiteSur decorations, rounded corners, cursor, GTK styling, shortcuts and Dolphin preferences |
| Widgets | Desktop Quote and LifePlanner with Weekly Plans and Pro Notes, including autostart and the quote-to-notes action. Quote starts with a small built-in Vietnamese set; LifePlanner starts empty. |
| Input | IBus Unikey Telex by default; `Ctrl+Shift` or `Super+Space` cycles Vietnamese → English → Russian, `Super+Shift+Space` reverses it. |
| Terminal | Kitty and Konsole, custom Kitty tabs/title bar and `kitty-here`, Zsh with Oh My Zsh and suggestion acceptance on Tab, Fish, tmux, Starship, Powerlevel10k, Fastfetch artwork and weather/power readout (no swap line), btop, bat, LazyGit and shell helpers. |
| Apps and development | VS Code and extensions, KWrite, Firefox and Chrome, Zoom via Flathub, Git/GitHub CLI preferences, Bun, Codex and omp executables, developer fonts and the package manifests in `packages/`. |
| System | Vietnam timezone, NTP, UTC hardware clock, Intel VA-API defaults when only Intel graphics are detected; native browser title bar defaults for fresh profiles. |

### Installer options

```bash
bash install.sh --help
bash install.sh --skip-kde       # Keep the existing desktop, IBus and widgets
bash install.sh --skip-system    # Keep system clock and browser defaults
bash install.sh --skip-packages  # Skip DNF upgrade, repositories, RPMs and npm CLIs
bash install.sh --skip-flatpak --skip-fonts --skip-vscode
bash install.sh --configs-only  # Copy/link HOME files without sudo, downloads or live reloads
```

`--configs-only` writes real files in the chosen `HOME`; it is not a dry run. For an isolated rehearsal, use `HOME="$(mktemp -d)" bash install.sh --configs-only`. The script targets Fedora's default `~/.config`, `~/.local/share` and `~/.local/bin` directories.

## What still needs to move privately

- **Widget data:** On both machines, quit the widgets (or log out of the graphical session) before copying. Back up `~/.local/share/lifeplanner-widget/lifeplanner.db` and its `note_images/` directory, and `~/.local/share/desktop-quote-widget/quotes.db` if you want your full quote library and favorites. If SQLite `-wal` or `-shm` files remain after stopping the widgets, take a consistent SQLite backup instead of copying only the main file. Restore any external attachments separately. Do not put these files in GitHub. The installer only copies widget code and never replaces these databases or attachments.
- **Accounts and profiles:** Sign in again to browsers, Zoom, GitHub (`gh auth login`), Codex and other services. Configure Git name/email and local secrets separately (`~/.zshrc.local` for shell overrides). Existing Chrome profiles ignore Chrome's first-run defaults; use **Settings → Appearance → Use system title bar and borders**. In Firefox, use **Customize Toolbar → Title Bar** if the existing profile overrides the default.
- **Networking:** Tailscale and OpenSSH packages are installed, but the installer does not enable remote access or carry over device identities, firewall rules, SSH keys or VPN profiles. Enable them only if needed and re-enrol the new machine. For dual boot, make Windows use UTC for the hardware clock as well.
- **Machine-specific items:** Monitor scaling and physical arrangement, Wi-Fi/Bluetooth devices, personal documents, per-project icons and local app data are not copied. Reinstall manually distributed apps/projects such as PyCharm, Antigravity, DeskDive and the local flight simulator from their original sources. Proprietary Windows fonts (e.g. Times New Roman) are not redistributed.
