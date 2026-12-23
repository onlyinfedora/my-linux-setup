# 🐧 my-linux-setup

My personal **Fedora Linux (KDE Plasma)** workstation dotfiles and automated 1-command restore script.
Designed so that after a fresh Fedora install (e.g., Fedora 44 / 45+ or a new laptop), a single command restores the entire terminal, shell, editor, fonts, packages, and desktop aesthetics.

---

## ✨ Stack Overview

| Component | Setup |
| :--- | :--- |
| **OS** | Fedora Linux (KDE Plasma Desktop Edition · Wayland) |
| **Desktop / WM** | KDE Plasma 6 + KWin (`Blur`, `Translucency`, `Magic Lamp`, `KDE-Rounded-Corners`, `WhiteSur` Aurorae) |
| **Terminal** | [Kitty](https://sw.kovidgoyal.net/kitty/) — Catppuccin Mocha × Lo-Fi theme, custom clickable `tab_bar.py` & `window_title_bar.py`, `kitty-here` tab opener |
| **Shell** | [Zsh](https://www.zsh.org/) + Oh My Zsh + `zsh-autosuggestions` (smart Tab accept) + `zsh-syntax-highlighting` |
| **Prompt** | [Starship](https://starship.rs/) + custom Powerline `smartart-prompt` (Catppuccin Mocha) · Powerlevel10k (`.p10k.zsh`) included |
| **CLI Suite** | `fastfetch` (multi-art scene + weather/power scripts), `btop` (`ayu` theme), `eza`, `bat`, `zoxide`, `fzf`, `lazygit`, `ripgrep`, `tmux`, `chill-cmds` TUI cheatsheet (`Alt+/`, `F1`) |
| **Editor** | Visual Studio Code — `Noctis Lilac` theme, `vscode-icons`, JetBrains Mono ligatures + curated extensions |
| **Fonts** | `JetBrainsMono Nerd Font` & `Source Code Pro` |

---

## 🚀 Quick Restore (One-Liner)

On a fresh Fedora Linux installation, run:

```bash
git clone https://github.com/onlyinfedora/my-linux-setup.git ~/my-linux-setup && cd ~/my-linux-setup && bash install.sh
```

> **Tip:** Keep the cloned `~/my-linux-setup` directory in place because `install.sh` uses **symlinks** for your dotfiles (so `git pull` updates your configs instantly!).

### Script Options

You can skip specific stages when re-running the script:

```bash
./install.sh --skip-packages   # Skip DNF upgrade, repos, and package installs
./install.sh --skip-flatpak    # Skip Flatpak apps
./install.sh --skip-fonts      # Skip Nerd Fonts downloads
./install.sh --skip-vscode     # Skip VS Code extensions
./install.sh --skip-kde        # Skip KDE Plasma desktop configs
```

---

## 📂 Repository Structure

```text
my-linux-setup/
├── install.sh                    # Automated Fedora restore script
├── .gitignore                    # Blocks secrets, SSH keys, histories, caches
├── README.md
├── configs/
│   ├── btop/                     # btop.conf (ayu theme, braille graphs)
│   ├── desktop/kde/              # KWin blur/rules, kdeglobals, WhiteSur Aurorae, kitty-here.desktop
│   ├── fastfetch/                # config.jsonc, ASCII logos/friends, power.sh & weather.sh
│   ├── kitty/                    # kitty.conf, catppuccin-mocha.conf, tab_bar.py, window_title_bar.py
│   ├── scripts/                  # ~/.local/bin helpers (chill-cmds, chill-card, kitty-here, smartart-prompt)
│   ├── starship/                 # starship.toml
│   ├── vscode/                   # settings.json & extensions.txt
│   └── zsh/                      # .zshrc, .p10k.zsh, chill-env.zsh, plugins.txt
└── packages/
    ├── dnf.txt                   # Curated user-installed Fedora DNF packages
    ├── flatpak.txt               # Flatpak applications
    └── fonts.txt                 # Nerd Fonts auto-downloaded by install.sh
```

---

## 🔒 Security & Post-Install

This repository is public and intentionally **contains zero secrets, tokens, SSH keys, or shell histories**.

After running `install.sh`, log out and log back in (or reboot) to activate Zsh as your login shell and apply KDE Plasma KWin/Aurorae settings.
