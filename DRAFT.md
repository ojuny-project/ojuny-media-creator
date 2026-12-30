

a simple application to create ojuny ISO files, the liveimage usb and flash them to USB drives.


main panel: split into two sections vertically, build and write.

build: 4 buttons, attended, unattended, nix-connect deploytarget (grayed out and disabled if nix-connect is not installed) and live image.

write: lists built targets, allows deleting individual entries (Which unlinks their symlink from cache dir), flashing an entry to a USB (or installing via the install script in the case of the live image), clearing the list etc. 

build: for the ISO's, it will first ask which variant of ojuny the user wants to build (ojuny, pro, obunny, minimal, console, etc), then which variant of the installer (normal, discovery, offline, depending on availability). for unattended, it will then prompt for the settings. 

build happens using nix, and the result is symlinked to a cache directory that the write half of the UI picks up. 

while build is happening, a live log is shown, which uses our version of nix output monitor (nom-cache-discovery)

for deploytarget, it will use the nix-connect command to generate it. 

for the live image, it will prompt the user for the settings, allowing sizing to be auto-detected based on the USB. 


then for write, it needs to auto-detect the type and use the correct write method, for the live image it would use the install applet from the repository, for ISO's it'd use a generic ISO method. 


the goal is for this application to be runnable using `nix run github:ojuny-project/ojuny-media-creator` and to not take long to load, meaning it will need to not be a compiled application, it needs to have full GUI flows for everything. 

optimally, we can also introduce a github workflow that builds a universal appimage so it can be used on any linux distribution. I don't know if this is possible