#!/usr/bin/env bash
# ==============================================================================
# my-linux-setup — Automated Fedora Linux (KDE Plasma) Workstation Installer
# ==============================================================================
# Restores packages, Flatpaks, Nerd Fonts, Zsh/Oh My Zsh/Starship/P10k,
# Kitty, Fastfetch, Btop, VS Code settings & extensions, and KDE Plasma tweaks.
#
# Usage:
#   ./install.sh [OPTIONS]
#
# Options:
#   --skip-packages   Skip DNF system upgrade, repos, and DNF package installs
#   --skip-flatpak    Skip Flatpak remote & app installations
#   --skip-fonts      Skip Nerd Fonts downloads
#   --skip-vscode     Skip VS Code extension installations
#   --skip-kde        Skip KDE Plasma desktop config restoration
#   -h, --help        Show this help message
# ==============================================================================

set -euo pipefail

# ------------------------------------------------------------------------------
# Configuration & Paths
# ------------------------------------------------------------------------------
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$HOME/.dotfiles-backup/$TIMESTAMP"
BACKUP_CREATED=0

SKIP_PACKAGES=0
SKIP_FLATPAK=0
SKIP_FONTS=0
SKIP_VSCODE=0
SKIP_KDE=0

# ------------------------------------------------------------------------------
# Logging Helpers
# ------------------------------------------------------------------------------
if [[ -t 1 ]]; then
    C_RESET=$'\033[0m'
    C_BOLD=$'\033[1m'
    C_BLUE=$'\033[1;34m'
    C_GREEN=$'\033[1;32m'
    C_YELLOW=$'\033[1;33m'
    C_RED=$'\033[1;31m'
    C_MAUVE=$'\033[1;35m'
    C_DIM=$'\033[0;90m'
else
    C_RESET="" C_BOLD="" C_BLUE="" C_GREEN="" C_YELLOW="" C_RED="" C_MAUVE="" C_DIM=""
fi

log_step() {
    printf "\n%s==>%s %s%s%s\n" "$C_MAUVE" "$C_RESET" "$C_BOLD" "$1" "$C_RESET"
}

log_info() {
    printf "  %s[INFO]%s %s\n" "$C_BLUE" "$C_RESET" "$1"
}

log_ok() {
    printf "  %s[ OK ]%s %s\n" "$C_GREEN" "$C_RESET" "$1"
}

log_warn() {
    printf "  %s[WARN]%s %s\n" "$C_YELLOW" "$C_RESET" "$1" >&2
}

log_err() {
    printf "  %s[ERR ]%s %s\n" "$C_RED" "$C_RESET" "$1" >&2
}

# ------------------------------------------------------------------------------
# Argument Parsing
# ------------------------------------------------------------------------------
usage() {
    sed -n '2,18p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

for arg in "$@"; do
    case "$arg" in
        --skip-packages) SKIP_PACKAGES=1 ;;
        --skip-flatpak)  SKIP_FLATPAK=1 ;;
        --skip-fonts)    SKIP_FONTS=1 ;;
        --skip-vscode)   SKIP_VSCODE=1 ;;
        --skip-kde)      SKIP_KDE=1 ;;
        -h|--help)       usage; exit 0 ;;
        *)
            log_err "Unknown option: $arg"
            usage
            exit 1
            ;;
    esac
done

# ------------------------------------------------------------------------------
# Pre-flight Checks
# ------------------------------------------------------------------------------
if [[ "$EUID" -eq 0 ]]; then
    log_err "Do NOT run this script as root. Run it as your regular user (sudo will be prompted when needed)."
    exit 1
fi

if [[ ! -f /etc/fedora-release ]]; then
    log_warn "This script is designed for Fedora Linux. Proceeding carefully anyway..."
fi

is_kde() {
    [[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* ]] || command -v kwin_wayland >/dev/null 2>&1 || command -v plasmashell >/dev/null 2>&1
}

read_list_file() {
    local file="$1"
    [[ -f "$file" ]] || return 0
    sed -e 's/#.*$//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e '/^$/d' "$file"
}

backup_path() {
    local target="$1"
    if [[ -e "$target" || -L "$target" ]]; then
        local rel="${target#"$HOME"/}"
        local dest="$BACKUP_DIR/$rel"
        mkdir -p "$(dirname "$dest")"
        mv "$target" "$dest"
        BACKUP_CREATED=1
        log_info "Backed up existing $target -> $dest"
    fi
}

link_item() {
    local src="$1"
    local dst="$2"

    if [[ ! -e "$src" ]]; then
        log_warn "Source missing, skipping symlink: $src"
        return 0
    fi

    mkdir -p "$(dirname "$dst")"

    if [[ -L "$dst" && "$(readlink -f "$dst" 2>/dev/null || true)" == "$(readlink -f "$src" 2>/dev/null || true)" ]]; then
        log_ok "Already linked: $dst"
        return 0
    fi

    backup_path "$dst"
    ln -s "$src" "$dst"
    log_ok "Linked: $dst -> $src"
}

render_file() {
    local src="$1"
    local dst="$2"

    if [[ ! -f "$src" ]]; then
        log_warn "Source missing, skipping copy: $src"
        return 0
    fi

    mkdir -p "$(dirname "$dst")"
    backup_path "$dst"
    sed "s|__HOME__|$HOME|g" "$src" > "$dst"
    log_ok "Installed: $dst"
}

# ------------------------------------------------------------------------------
# Step 1: System Upgrade & Repositories
# ------------------------------------------------------------------------------
setup_repos_and_packages() {
    log_step "1/8 Updating Fedora system & configuring repositories"

    sudo -v

    log_info "Running dnf upgrade..."
    sudo dnf upgrade -y

    # Enable RPM Fusion (Free & Nonfree)
    local fedora_ver
    fedora_ver="$(rpm -E %fedora)"
    if ! rpm -q rpmfusion-free-release >/dev/null 2>&1; then
        log_info "Enabling RPM Fusion Free & Nonfree for Fedora ${fedora_ver}..."
        sudo dnf install -y \
            "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-${fedora_ver}.noarch.rpm" \
            "https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-${fedora_ver}.noarch.rpm" || \
            log_warn "Could not enable RPM Fusion (may not be published yet for this Fedora release)."
    else
        log_ok "RPM Fusion already enabled."
    fi

    # Enable Fedora Workstation third-party repos (includes google-chrome)
    sudo dnf install -y dnf5-plugins fedora-workstation-repositories 2>/dev/null || \
        sudo dnf install -y dnf-plugins-core fedora-workstation-repositories || true

    if [[ ! -f /etc/yum.repos.d/google-chrome.repo ]]; then
        log_info "Configuring Google Chrome repository..."
        sudo tee /etc/yum.repos.d/google-chrome.repo >/dev/null <<'EOF'
[google-chrome]
name=google-chrome
baseurl=https://dl.google.com/linux/chrome/rpm/stable/x86_64
enabled=1
gpgcheck=1
gpgkey=https://dl.google.com/linux/linux_signing_key.pub
EOF
    else
        sudo dnf config-manager setopt google-chrome.enabled=1 2>/dev/null || \
            sudo dnf config-manager --set-enabled google-chrome 2>/dev/null || true
    fi

    # Microsoft VS Code repo
    if [[ ! -f /etc/yum.repos.d/vscode.repo ]]; then
        log_info "Configuring Visual Studio Code repository..."
        sudo rpm --import https://packages.microsoft.com/keys/microsoft.asc
        sudo tee /etc/yum.repos.d/vscode.repo >/dev/null <<'EOF'
[code]
name=Visual Studio Code
baseurl=https://packages.microsoft.com/yumrepos/vscode
enabled=1
gpgcheck=1
gpgkey=https://packages.microsoft.com/keys/microsoft.asc
EOF
    else
        log_ok "VS Code repository already configured."
    fi

    # COPR repositories
    log_info "Enabling COPR repositories (starship, lazygit)..."
    sudo dnf copr enable -y atim/starship || log_warn "Could not enable COPR atim/starship"
    sudo dnf copr enable -y dejan/lazygit || log_warn "Could not enable COPR dejan/lazygit"

    if is_kde; then
        log_info "KDE Plasma detected — enabling COPR matinlotfali/KDE-Rounded-Corners..."
        sudo dnf copr enable -y matinlotfali/KDE-Rounded-Corners || \
            log_warn "Could not enable COPR matinlotfali/KDE-Rounded-Corners"
    fi

    log_step "2/8 Installing DNF packages from packages/dnf.txt"
    local pkgs=()
    while IFS= read -r pkg; do
        if [[ "$pkg" == "kwin-effect-roundcorners" ]] && ! is_kde; then
            log_info "Skipping $pkg (non-KDE desktop)"
            continue
        fi
        pkgs+=("$pkg")
    done < <(read_list_file "$REPO_DIR/packages/dnf.txt")

    if [[ "${#pkgs[@]}" -gt 0 ]]; then
        log_info "Installing ${#pkgs[@]} packages..."
        sudo dnf install -y --skip-unavailable "${pkgs[@]}" 2>/dev/null || \
            sudo dnf install -y --skip-broken "${pkgs[@]}"
        log_ok "DNF packages installed."
    else
        log_warn "No packages listed in packages/dnf.txt"
    fi
}

# ------------------------------------------------------------------------------
# Step 3: Flatpak Apps
# ------------------------------------------------------------------------------
setup_flatpak() {
    log_step "3/8 Installing Flatpak applications from packages/flatpak.txt"

    if ! command -v flatpak >/dev/null 2>&1; then
        log_info "Installing flatpak..."
        sudo dnf install -y flatpak
    fi

    flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo

    local apps=()
    while IFS= read -r app; do
        apps+=("$app")
    done < <(read_list_file "$REPO_DIR/packages/flatpak.txt")

    if [[ "${#apps[@]}" -eq 0 ]]; then
        log_info "No Flatpak apps listed."
        return 0
    fi

    for app in "${apps[@]}"; do
        if flatpak info "$app" >/dev/null 2>&1; then
            log_ok "Flatpak already installed: $app"
        else
            log_info "Installing Flatpak: $app"
            flatpak install -y flathub "$app" || log_warn "Failed to install Flatpak: $app"
        fi
    done
}

# ------------------------------------------------------------------------------
# Step 4: Nerd Fonts & Developer Fonts
# ------------------------------------------------------------------------------
setup_fonts() {
    log_step "4/8 Downloading & installing Nerd Fonts from packages/fonts.txt"

    local font_root="$HOME/.local/share/fonts"
    mkdir -p "$font_root"

    local updated=0
    while IFS= read -r font; do
        local dest="$font_root/$font"
        if [[ -d "$dest" ]] && find "$dest" -type f \( -iname '*.ttf' -o -iname '*.otf' \) | grep -q .; then
            log_ok "Font already installed: $font"
            continue
        fi

        mkdir -p "$dest"
        local tmp_dir
        tmp_dir="$(mktemp -d)"
        local url_xz="https://github.com/ryanoasis/nerd-fonts/releases/latest/download/${font}.tar.xz"
        local url_zip="https://github.com/ryanoasis/nerd-fonts/releases/latest/download/${font}.zip"

        log_info "Downloading Nerd Font: $font..."
        if curl -fsSL "$url_xz" -o "$tmp_dir/${font}.tar.xz"; then
            tar -xf "$tmp_dir/${font}.tar.xz" -C "$dest"
            log_ok "Installed Nerd Font: $font"
            updated=1
        elif curl -fsSL "$url_zip" -o "$tmp_dir/${font}.zip"; then
            unzip -oq "$tmp_dir/${font}.zip" -d "$dest"
            log_ok "Installed Nerd Font: $font"
            updated=1
        else
            log_warn "Failed to download Nerd Font '$font' from GitHub."
        fi
        rm -rf "$tmp_dir"
    done < <(read_list_file "$REPO_DIR/packages/fonts.txt")

    if [[ "$updated" -eq 1 ]]; then
        log_info "Refreshing font cache..."
        fc-cache -f "$font_root"
        log_ok "Font cache refreshed."
    fi
}

# ------------------------------------------------------------------------------
# Step 5: Oh My Zsh, Powerlevel10k & Zsh Plugins
# ------------------------------------------------------------------------------
setup_zsh_framework() {
    log_step "5/8 Setting up Oh My Zsh, Powerlevel10k & Zsh plugins"

    local omz_dir="$HOME/.oh-my-zsh"
    local zsh_custom="${ZSH_CUSTOM:-$omz_dir/custom}"

    if [[ ! -d "$omz_dir" || ! -f "$omz_dir/oh-my-zsh.sh" ]]; then
        log_info "Installing Oh My Zsh (unattended, keeping existing .zshrc)..."
        # If partial ~/.oh-my-zsh/custom exists without oh-my-zsh.sh, back it up cleanly
        if [[ -d "$omz_dir" && ! -f "$omz_dir/oh-my-zsh.sh" ]]; then
            backup_path "$omz_dir"
        fi
        RUNZSH=no CHSH=no KEEP_ZSHRC=yes \
            sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" "" --unattended --keep-zshrc
        log_ok "Oh My Zsh installed."
    else
        log_ok "Oh My Zsh already installed."
    fi

    mkdir -p "$zsh_custom/themes" "$zsh_custom/plugins"

    # Powerlevel10k theme
    if [[ ! -d "$zsh_custom/themes/powerlevel10k" ]]; then
        log_info "Cloning Powerlevel10k theme..."
        git clone --depth=1 https://github.com/romkatv/powerlevel10k.git "$zsh_custom/themes/powerlevel10k"
        log_ok "Powerlevel10k installed."
    else
        log_ok "Powerlevel10k already installed."
    fi

    # Zsh plugins in OMZ custom dir (system DNF plugins are also installed for direct sourcing)
    if [[ ! -d "$zsh_custom/plugins/zsh-autosuggestions" ]]; then
        log_info "Cloning zsh-autosuggestions..."
        git clone --depth=1 https://github.com/zsh-users/zsh-autosuggestions.git "$zsh_custom/plugins/zsh-autosuggestions"
        log_ok "zsh-autosuggestions installed."
    else
        log_ok "zsh-autosuggestions already installed."
    fi

    if [[ ! -d "$zsh_custom/plugins/zsh-syntax-highlighting" ]]; then
        log_info "Cloning zsh-syntax-highlighting..."
        git clone --depth=1 https://github.com/zsh-users/zsh-syntax-highlighting.git "$zsh_custom/plugins/zsh-syntax-highlighting"
        log_ok "zsh-syntax-highlighting installed."
    else
        log_ok "zsh-syntax-highlighting already installed."
    fi
}

# ------------------------------------------------------------------------------
# Step 6: Backup & Symlink Configs + Helper Scripts
# ------------------------------------------------------------------------------
setup_symlinks() {
    log_step "6/8 Linking configuration files & companion scripts"

    # Ensure helper scripts are executable
    chmod +x \
        "$REPO_DIR/configs/fastfetch/power.sh" \
        "$REPO_DIR/configs/fastfetch/weather.sh" \
        "$REPO_DIR/configs/scripts/"* 2>/dev/null || true

    # Terminal, Shell, System Monitor, Prompt
    link_item "$REPO_DIR/configs/kitty"                 "$HOME/.config/kitty"
    link_item "$REPO_DIR/configs/fastfetch"             "$HOME/.config/fastfetch"
    link_item "$REPO_DIR/configs/btop/btop.conf"        "$HOME/.config/btop/btop.conf"
    link_item "$REPO_DIR/configs/starship/starship.toml" "$HOME/.config/starship.toml"
    link_item "$REPO_DIR/configs/zsh/.zshrc"            "$HOME/.zshrc"
    link_item "$REPO_DIR/configs/zsh/.p10k.zsh"         "$HOME/.p10k.zsh"
    link_item "$REPO_DIR/configs/zsh/chill-env.zsh"     "$HOME/.config/chill-env.zsh"

    # VS Code settings
    link_item "$REPO_DIR/configs/vscode/settings.json"  "$HOME/.config/Code/User/settings.json"
    if [[ -f "$REPO_DIR/configs/vscode/keybindings.json" ]]; then
        link_item "$REPO_DIR/configs/vscode/keybindings.json" "$HOME/.config/Code/User/keybindings.json"
    fi

    # Companion scripts (~/.local/bin)
    mkdir -p "$HOME/.local/bin"
    for script in "$REPO_DIR/configs/scripts/"*; do
        [[ -f "$script" ]] || continue
        local name
        name="$(basename "$script")"
        link_item "$script" "$HOME/.local/bin/$name"
    done
}

# ------------------------------------------------------------------------------
# Step 7: KDE Plasma Desktop Tweaks
# ------------------------------------------------------------------------------
setup_kde_desktop() {
    log_step "7/8 Restoring KDE Plasma desktop settings (KWin, blur, rules, WhiteSur)"

    if ! is_kde; then
        log_info "KDE Plasma not detected — skipping KDE desktop restoration."
        return 0
    fi

    local kde_dir="$REPO_DIR/configs/desktop/kde"

    # Aurorae window decoration themes (WhiteSur)
    if [[ -d "$kde_dir/aurorae" ]]; then
        mkdir -p "$HOME/.local/share/aurorae/themes"
        cp -rf "$kde_dir/aurorae/"* "$HOME/.local/share/aurorae/themes/"
        log_ok "Installed Aurorae window decoration themes (WhiteSur)."
    fi

    # Kitty tab launcher desktop entry
    render_file "$kde_dir/applications/kitty-here.desktop" "$HOME/.local/share/applications/kitty-here.desktop"

    # KDE rc files (copied & rendered instead of symlinked because KDE atomically rewrites rc files)
    render_file "$kde_dir/kwinrc"      "$HOME/.config/kwinrc"
    render_file "$kde_dir/kwinrulesrc" "$HOME/.config/kwinrulesrc"
    render_file "$kde_dir/kdeglobals"  "$HOME/.config/kdeglobals"

    # Reload KWin if running in an active KDE session
    if command -v qdbus6 >/dev/null 2>&1; then
        qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 && log_ok "Reloaded KWin configuration." || true
    elif command -v qdbus-qt6 >/dev/null 2>&1; then
        qdbus-qt6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 && log_ok "Reloaded KWin configuration." || true
    fi
}

# ------------------------------------------------------------------------------
# Step 8: VS Code Extensions & Default Shell
# ------------------------------------------------------------------------------
setup_vscode_extensions() {
    log_step "8/8 Installing VS Code extensions & configuring default shell"

    if [[ "$SKIP_VSCODE" -eq 0 ]]; then
        local ext_file="$REPO_DIR/configs/vscode/extensions.txt"
        if command -v code >/dev/null 2>&1 && [[ -f "$ext_file" ]]; then
            local installed_exts
            installed_exts="$(code --list-extensions 2>/dev/null | tr '[:upper:]' '[:lower:]' || true)"

            while IFS= read -r ext; do
                local ext_lower
                ext_lower="$(printf '%s' "$ext" | tr '[:upper:]' '[:lower:]')"
                if printf '%s\n' "$installed_exts" | grep -qx "$ext_lower"; then
                    log_ok "Extension already installed: $ext"
                else
                    log_info "Installing VS Code extension: $ext"
                    code --install-extension "$ext" --force >/dev/null 2>&1 || \
                        log_warn "Failed to install extension: $ext"
                fi
            done < <(read_list_file "$ext_file")
        else
            log_warn "VS Code CLI ('code') not found or extensions.txt missing — skipping extensions."
        fi
    else
        log_info "Skipping VS Code extensions (--skip-vscode)."
    fi

    # Switch default login shell to Zsh
    local zsh_path
    zsh_path="$(command -v zsh || true)"
    if [[ -n "$zsh_path" ]]; then
        local current_shell
        current_shell="$(getent passwd "$USER" | cut -d: -f7)"
        if [[ "$current_shell" != "$zsh_path" ]]; then
            log_info "Changing default shell to $zsh_path..."
            sudo chsh -s "$zsh_path" "$USER" && log_ok "Default shell changed to $zsh_path." || \
                log_warn "Could not change shell automatically. Run manually: chsh -s $zsh_path"
        else
            log_ok "Default shell is already Zsh ($zsh_path)."
        fi
    else
        log_warn "Zsh not found in PATH — cannot change default shell."
    fi
}

# ------------------------------------------------------------------------------
# Main Execution
# ------------------------------------------------------------------------------
main() {
    printf "%s" "$C_MAUVE"
    cat <<'BANNER'
╭───────────────────────────────────────────────────────────────╮
│  my-linux-setup — Fedora Linux Workstation Restore Script     │
╰───────────────────────────────────────────────────────────────╯
BANNER
    printf "%s" "$C_RESET"
    log_info "Repository: $REPO_DIR"

    [[ "$SKIP_PACKAGES" -eq 0 ]] && setup_repos_and_packages || log_info "Skipping DNF packages (--skip-packages)."
    [[ "$SKIP_FLATPAK"  -eq 0 ]] && setup_flatpak            || log_info "Skipping Flatpak apps (--skip-flatpak)."
    [[ "$SKIP_FONTS"    -eq 0 ]] && setup_fonts              || log_info "Skipping Nerd Fonts (--skip-fonts)."
    setup_zsh_framework
    setup_symlinks
    [[ "$SKIP_KDE"      -eq 0 ]] && setup_kde_desktop        || log_info "Skipping KDE desktop configs (--skip-kde)."
    setup_vscode_extensions

    printf "\n%s===============================================================%s\n" "$C_GREEN" "$C_RESET"
    printf "%s✓ Setup complete!%s\n" "$C_GREEN" "$C_RESET"
    if [[ "$BACKUP_CREATED" -eq 1 ]]; then
        printf "  • Backed up previous configs to: %s%s%s\n" "$C_BOLD" "$BACKUP_DIR" "$C_RESET"
    fi
    printf "  • Log out and log back in (or reboot) for Zsh & KDE Plasma changes to take full effect.\n"
    printf "  • Put private API keys / GCP project IDs in %s~/.zshrc.local%s (never committed to git).\n" "$C_BOLD" "$C_RESET"
    printf "  • If using Tailscale, run: %ssudo systemctl enable --now tailscaled && sudo tailscale up%s\n" "$C_BOLD" "$C_RESET"
    printf "%s===============================================================%s\n" "$C_GREEN" "$C_RESET"
}

main "$@"
