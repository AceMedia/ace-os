# Contributing to Ace AIO OS

I want people to be able to change Ace from the machine they already use. Start with a fork and a live preview. Keep build output and VM disks outside the Git checkout.

## Get the code

Fork [AceMedia/ace-os](https://github.com/AceMedia/ace-os), then use your fork URL in the clone command.

```sh
git clone https://github.com/YOUR-GITHUB-NAME/ace-os.git
cd ace-os
git remote add upstream https://github.com/AceMedia/ace-os.git
git switch -c my-ace-change
python3 -m compileall -q prototype
git diff --check
```

The desktop modules are in `prototype/desktop`, the desktop entry point is `prototype/shell.py` and the image recipes are in `scripts`. I use a Linux preview for changes involving Tk, X11, device detection or boot.

## Preview without installing Ace

Use an AMD64 UEFI preview image from a maintainer, checking it against its supplied SHA-256 file with `sha256sum -c SHA256SUMS`, or build an image on the Linux VM host. From an AMD64 Debian build environment with the build tools installed, run the following in a checkout.

```sh
sudo apt install live-build debootstrap squashfs-tools xorriso grub-common grub-efi-amd64-bin \
  mtools gdisk dosfstools cpio initramfs-tools-core dpkg-dev imagemagick
sudo bash scripts/build-preview-release.sh "$HOME/ace-dev-preview"
```

Choose a fresh output directory for every build. The image is `Ace-AIO-OS-x64-UEFI-Preview.iso` in that folder. [Build and validation details](docs/vm-build-results.md)

### Linux PC or Windows PC with WSL 2

On Windows, install Ubuntu 24.04 under WSL 2 from an administrator PowerShell if you do not have it already. Run the remaining shell commands inside Ubuntu and keep the checkout under your Linux home folder. [Microsoft WSL setup](https://learn.microsoft.com/windows/wsl/install)

```powershell
wsl --install -d Ubuntu-24.04
```

On x86-64 Debian or Ubuntu, install the VM tools and check KVM access under your normal Linux account. If KVM is unavailable, use the remote host route below.

```sh
sudo apt update
sudo apt install git python3 qemu-system-x86 ovmf novnc websockify
test -r /dev/kvm && test -w /dev/kvm
ACE_VM_DIR="$HOME/ace-contrib-vm" ACE_VM_WEB_PORT=6088 ACE_VM_RAM_MIB=3072 \
  ACE_VM_GPU=virtio-vga,edid=on,xres=1920,yres=1080 \
  bash scripts/preview-vm.sh "$HOME/ace-dev-preview/Ace-AIO-OS-x64-UEFI-Preview.iso"
```

Open `http://127.0.0.1:6088/vnc.html#autoconnect=1&resize=scale` in your regular browser. Pick **Live - full desktop** or **Live - lightweight launcher** in GRUB. The live preview needs no guest disk. Shut down Ace from inside the guest when you finish. Use a new VM directory and a different port for a second concurrent preview.

### MacBook or any machine with a remote Linux VM host

Run the previous Linux commands on an x86-64 Linux host with KVM access. Leave noVNC on loopback. On your own Mac, Windows or Linux machine, run the SSH tunnel, leave that terminal open, and open the same browser URL.

```sh
ssh -N -L 127.0.0.1:6088:127.0.0.1:6088 your-user@your-linux-host
```

On a Mac you can also try UTM with a new **Emulate** VM, x86-64, UEFI enabled, around 3 GiB RAM and the ISO attached as the optical drive. Boot the live entry in UTM's own viewer. This route is unverified for Ace and x86-64 emulation on Apple Silicon will be slower than KVM. [UTM documentation](https://docs.getutm.app/)

## Work with a coding agent, LLM or MCP

1. Open the checkout in your coding agent or editor. Give it the issue, expected behaviour and the files it is allowed to change. A local model or hosted model can both work with this layout. You can also use the commands directly.
2. If your client supports Model Context Protocol, connect a trusted MCP server through the client's settings. For example, use a GitHub server with read access to retrieve an issue and related pull requests, or a local server scoped to the checkout for repo context. The repo currently supplies no MCP server. Use the shell for builds and the browser VNC preview for GUI checks. [MCP architecture](https://modelcontextprotocol.io/docs/learn/architecture)
3. With several agents, give each a separate task and branch or worktree. One can implement a module while another reviews the diff or tests a candidate image. Give every concurrently running VM its own `ACE_VM_DIR` and port. Reconcile all changes in one branch and rerun the integrated checks.
4. Use disposable data for drive tests. Keep credentials, signed-in Steam sessions and private paths out of prompts, screenshots and commits. The install-to-drive VM test needs an explicitly designated empty virtual disk. [Installer and recovery targets](docs/install-and-recovery-targets.md)

## Send a pull request

Run the syntax and whitespace checks again. Boot the part you changed and record the host, guest mode, steps, result and any remaining gaps. If it is a visible change, include a screenshot. Push your branch to your fork and open a pull request against `AceMedia/ace-os:main`. Link the issue and state what you tested so someone else can repeat it in VNC.

## Licence of contributions

Ace OS is licensed under the [GNU General Public License, version 3 or later](LICENSE). By opening a pull request you agree that your contribution is released under the same licence. Only add third-party code or assets whose licence is compatible with it, and record them in the [third-party notices](THIRD-PARTY-NOTICES.md).
