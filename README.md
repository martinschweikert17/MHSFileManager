# MHSFileManager

**English** · [Deutsch](README.de.md) · German article with screenshot:
[martin-schweikert.de – MHSFileManager](https://www.martin-schweikert.de/de/MHSFileManager_DE.html)

A simple, fast file manager in the tradition of the well-known products with "Commander" in their name.
Written in Python with Qt (PySide6), runs on Linux and Windows (macOS should work as well). The user
interface is available in English and German.

## Download

Always the latest version, directly:

- **Windows:** [Installer](https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/MHSFileManager-setup.exe)
  (`MHSFileManager-setup.exe`, no administrator rights needed) or
  [ZIP to unpack without installation](https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/MHSFileManager-windows.zip)
- **Linux (x86_64):** [Executable](https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/MHSFileManager-linux-x86_64)
  – a single file, runs on Ubuntu 22.04 / Debian 12 / Linux Mint 21 and later. After downloading:

  ```bash
  mkdir -p ~/bin
  mv ~/Downloads/MHSFileManager-linux-x86_64 ~/bin/MHSFileManager
  chmod +x ~/bin/MHSFileManager
  ~/bin/MHSFileManager --install-desktop   # entry in the application menu
  ```

  Instead of `~/bin` any folder in `$PATH` works, e.g. `~/.local/bin` or (with `sudo`)
  `/usr/local/bin`. Then `MHSFileManager` starts without a path as well. If `~/bin` is not in `$PATH` yet
  (check with `echo $PATH`), add it in `~/.profile` and log in again:

  ```bash
  echo 'export PATH="$HOME/bin:$PATH"' >> ~/.profile
  ```

  Ubuntu and Linux Mint add `~/bin` to `$PATH` by themselves at the next login once it exists (via
  `~/.profile`). The entry in the application menu works regardless.

  If `libxcb-cursor0` is missing at start (message “Could not load the Qt platform plugin "xcb"”):
  `sudo apt install libxcb-cursor0`.

All files and earlier versions: [Releases](https://github.com/martinschweikert17/MHSFileManager/releases).
Building it yourself: see [Installation](#installation).

## Features

- **User interface language**: English or German, set under *Options → Settings → Language*:
  *System language* (default; German if the system is set to German, otherwise English), *Deutsch* or
  *English*. The new language takes effect on the next start. Dates, numbers and file types follow it,
  e.g. `12/7/26 9:40 AM` and `1.05 KiB` or `07.12.26 09:40` and `1,05 KiB`. For a single start, use the
  environment variable `MHSFM_LANG` (`de` or `en`), on Linux e.g. `MHSFM_LANG=de MHSFileManager`, on
  Windows in the command prompt first `set MHSFM_LANG=de`, then `MHSFileManager.exe`.
- **Two file panes**, optionally with a **tree view** to their left (Ctrl+B or *View → Tree view*,
  always off at start)
- **Arrangement of the file lists**: side by side (default) or stacked. Switch with Ctrl+Shift+L or via
  *View → File lists stacked*. Permanently set under *Options → Settings → Arrange file lists*. The choice
  is saved and applies at the next start. Stacked is handy for very long file names or a portrait screen.
- **Favorites**:
  - Ctrl+D shows them as a pick list at the active pane. The first nine can be chosen there with 1…9,
    Ctrl+1…9 opens them directly. Below them are the folder pairs, chosen with a, b, c …
  - Add them via the *Favorites* menu, the pick list or the context menu of a folder
  - *Favorites → Edit favorites …*: change the order (by dragging or Ctrl+↑/↓), rename, change the path,
    remove
  - Can be shown as a bar above the folder tree via *View → Favorites bar* or Ctrl+F (default: off). It
    can be sorted by dragging there too; context menu for renaming and removing.
- **Folder pairs** (saved pairs for both panes at once):
  - *Favorites → Folder pairs → Save current folder pair …* remembers the two folders currently shown
    under a name.
  - Ctrl+Shift+F shows the saved pairs as a pick list, 1…9 choose directly. A pair sets the first pane
    (left or top) and the second (right or bottom) at the same time. Ctrl+D offers them as well, below
    the favorites (there with a, b, c …).
  - *Edit folder pairs …*: change order, name, first or second folder, remove
  - Example: pair “Back up photos” with `~/Pictures/Import` on the left and `/media/<drive>/Photos` on
    the right. Ctrl+Shift+F, 1, and F5 copies right away.
- **External terminal** (F9) in the current folder.
- **Claude Code** (Shift+F9, Shift+click on the *F9 Terminal* button, *File* or context menu): opens a
  terminal in the current folder and starts `claude` in it right away. When `claude` ends, the window
  stays open with a normal shell in the same folder. The command can be set under
  *Options → Settings → Programs → Command in terminal (Shift+F9)*, e.g. `claude --continue` (continue
  the last conversation) or `htop`. If `claude` is not installed, the terminal reports
  “command not found” and stays open.
- **Web server** (Ctrl+F9, *File* or context menu): opens a terminal in the current folder and starts
  Python's built-in web server in it, which serves that folder. Open it in the browser at
  `http://localhost:8000/`, from other devices on the network (e.g. a phone) at
  `http://<hostname>:8000/` or `http://<IP address>:8000/`. Stop it with Ctrl+C or by closing the
  terminal. Requires an installed Python (on Windows `py` or `python`). Default command:
  ```
  python3 -m http.server
  ```
  While it runs, everyone on the network can read the whole folder, including subfolders and hidden
  files. If the folder contains an `index.html`, it shows that instead of the file list. Configurable
  under *Options → Settings → Programs → Web server (Ctrl+F9)*, e.g.:
  - `python3 -m http.server 8080` – other port
  - `python3 -m http.server --bind 127.0.0.1` – reachable from your own computer only

  If the browser still shows the content of a server started earlier (e.g. the start page of another
  folder), the page comes from its cache: Ctrl+Shift+R reloads it.
- **Shell pane** (F12) in the current folder, `cd` also changes the active file pane.
  **Off** by default, turn it on under *Options → Settings*.
- **Hidden files**: show and hide them quickly with Ctrl+H or the eye in the toolbar. When the button is
  pressed (open eye) they are shown; crossed out, they are hidden. Menu and tooltip say what a click
  does: *Show hidden* or *Hide hidden*. On Linux these are files starting with a dot (`.bashrc`), on
  Windows files with the “hidden” attribute. For dot files on Windows there is a separate setting
  (*Options → Settings → General → Treat files starting with a dot (.foo) as hidden*):
  - off (default): `.foo` is always shown, even if Windows marks it as hidden. Samba servers do that, for
    example (`hide dot files`, enabled by default there), and Git for `.git`.
  - on: as on Linux, `.foo` only appears with Ctrl+H.

  Other files on Windows still follow the attribute. If you go into a hidden folder (e.g. via the path
  bar), it is shown even when hidden files are hidden.
- **Context menu** by right-click: it stays open even if the mouse slips a little while clicking or the button
  fires twice. Example: a slightly shaky right-click on `report.txt` shows the menu instead of opening the
  file at once. Holding the right button longer, dragging to an entry and releasing selects it.
- **Menus and mouse wheel after suspend** (Linux/X11, experimental): after suspend, Qt 6 programs sometimes
  ignore the mouse wheel and close menus at once. The file manager therefore reads the mouse without XInput2.
  If touchpad scrolling becomes too coarse, `MHSFM_XI2=1 MHSFileManager` turns this off.
- **Automatic refresh** when the folder contents change (default: on). Can be turned off via the context
  menu, *View* or the settings. When it is off, Ctrl+R refreshes the view.
- **Drive selector** above each path bar: shows the file system of the current folder with free and total
  space. A click opens the list of all file systems (on Windows: drives) and goes there. On Linux, real
  disks as well as network and FUSE drives appear; system entries like tmpfs or snap images are hidden.
- **Unmount** (Linux): right-click an entry of the drive selector → *Unmount*, or the *Unmount* submenu at
  the end of the list (also by keyboard). The context menu of the file list and the folder tree has the
  same entries when the clicked folder is a mount point, e.g. a USB stick in `/media/<user>` or
  `GoogleDrive` in the home folder. Offered are USB sticks and disks under `/media`, `/run/media` and
  `/mnt`, FUSE drives such as Google Drive (google-drive-ocamlfuse, rclone) or sshfs, NFS/CIFS shares and
  network drives (there it says *Disconnect*). What the system needs is locked, and the reason is shown in
  the right-click menu, e.g. *Unmount – needed by the system* for `/`, `/boot/efi` or a file system that
  contains the home folder.
  - Unmounting works as from the desktop: FUSE with `fusermount -u`, disks with `udisksctl unmount`
    (asks for the administrator password by itself if needed), fstab entries with option `user` with
    `umount`.
  - **Unmount and power off device** (like “Safely remove”): in the right-click menu and the submenu for
    USB sticks, disks and SD cards under `/media` or `/run/media`. After unmounting, `udisksctl power-off`
    switches the device off, after which it can be unplugged. If other partitions of the same stick are
    still mounted, udisks refuses and the message says so; the stick stays unmounted then.
  - Programs that the file manager starts with a file (double-click, *Open with*) run in the home folder,
    not in the folder of the file. An editor that opened a file from the USB stick therefore does not
    prevent unmounting, as long as the file is not currently open. Executable programs and scripts still
    start in their own folder, a terminal (F9) in the current one; *Who is using it?* shows such
    terminals.
  - **Who is using it? …** (right-click, for every mount point except `/`): shows the same process list
    without unmounting, with *Terminate*, *Kill* and *Refresh* – like `fuser -kvim -TERM <folder>`, just
    without a console. Meant for file systems that another program unmounts and gets “target is busy”.
    *Who is using it?* then shows e.g.
    `bash  12001  works in it  bash (started by GNOME Terminal)`, i.e. a terminal tab still sitting in the
    folder. After *Terminate* it can be unmounted. Programs that only watch a file in it for changes
    (inotify, like many editors) are not in the list: that does not prevent unmounting.
  - Panes showing the file system switch to the home folder first. If unmounting fails, they return.
  - If the file system is busy, a window shows the error message and the processes that work in it, have
    files open or have loaded programs from it, with command and origin:

    ```
    /media/<user>/STICK could not be unmounted:
    umount: /media/<user>/STICK: target is busy.

    ☑ vlc     12345  has a file open in it   vlc /media/<user>/STICK/movie.mp4
    ☑ bash    12001  works in it             bash   (started by xfce4-terminal)
    ```

    *Terminate and unmount* sends SIGTERM to the checked processes (programs can still save; shells in a
    terminal that ignore SIGTERM additionally get SIGHUP, as when closing the window), waits up to 3
    seconds and unmounts again. *Kill and unmount* (SIGKILL) ends stubborn processes immediately, unsaved
    data is lost. The window never ends the file manager itself. Processes of other users and of the
    system are not visible without administrator rights; then the window says so and only offers
    *Try again*.
- **One level up**: button ▲ to the right of the drive selector (like Alt+↑ or Backspace)
- **Marking mode**: the toggle to the right of the drive selector (box with mouse pointer, filled orange =
  on) applies per file pane. Marked entries then have an orange instead of a blue background. When it
  is on, a click marks an entry or unmarks it without changing the other marks. Shift+click adds a range. This way contiguous ranges and single entries can be combined freely.
  The arrow keys only move the cursor, Space marks, a right-click adds the entry. The mode is off at
  start.
  If entries are still marked when you turn it off, the file manager asks whether to clear the marks.
  *Yes* clears them, *No* keeps them – they are then blue again instead of orange.
  Example: in marking mode mark `a.txt` and `c.txt`, turn the toggle off → *No* → both stay marked
  (blue), F5 copies them as usual.

  > ⚠️ **Marking mode is dangerous!** It is easy to lose track of all the marked files and delete or move
  > something you did not mean to. Always compare the number of selected files. Always switch it off
  > again as soon as you no longer need marking mode!

- **Descriptions** of files and folders (as with 4DOS in the old days), without a database:
  - *Description …* (Ctrl+Z, context menu, *File*) edits the description of the marked entries or of the
    entry under the cursor; with several, all get the same. Leaving it empty removes it.
  - *View → Description column* shows a column for it (default: off). It is as wide as the longest
    description in the folder; if that does not fit in the pane, a scrollbar appears at the bottom.
    Independently of that, the tooltip over the name shows an existing description, as does the
    properties dialog.
  - It is stored **on the item itself**: on Linux as the extended attribute `user.xdg.comment`
    (freedesktop standard, also shown by Dolphin, for example), on Windows as the NTFS data stream
    `file:comment`. This way the description travels with the file even when another program moves or
    renames it.
  - If the file system cannot do that (FAT/exFAT USB sticks, SFTP and some network drives, symbolic
    links), it goes into **`descript.ion`** in the same folder – the format of 4DOS, Total Commander and
    Double Commander, which show these descriptions too. Both are read; the attribute takes precedence.
    When one place is written, the other is cleared for this entry.
  - Set under *Options → Settings → Store descriptions*: automatic (default), only on the item, only
    `descript.ion`.
  - Copy, move, rename (also *Rename marked*), delete and trash take the descriptions along or clean up
    `descript.ion` – also between the storage types, e.g. from the hard disk (attribute) to a USB stick
    (`descript.ion`). If an existing destination is skipped, it keeps its own description.
  - If *another* program renames a file whose description is in `descript.ion`, it is just missing
    afterwards; orphaned lines are removed the next time something is saved in this folder.
  - Archives, e-mail attachments and cloud uploads do not take descriptions along; when packing, the
    status bar points this out. `cp -a` and `rsync -X` keep attributes, a plain `cp` does not.
  - The “Description” column cannot be sorted.
  - Examples:

    ```
    project-v2.zip     Version 2.1, sent to customer on 03/14
    quote.pdf          Draft – check prices
    photos-rome/       Holiday 2025, not sorted yet
    ```

    On the command line (Linux):

    ```bash
    getfattr -n user.xdg.comment --only-values quote.pdf     # read
    setfattr -n user.xdg.comment -v "Draft" quote.pdf         # set
    cat descript.ion                                         # fallback file (if present)
    ```

- **Rename** (F2, context menu, *File*): if one entry is marked (or none), a small window asks for the
  new name; the name without extension is already selected. If several are marked, the same command
  opens the **Rename marked** dialog – there is no separate menu item for it any more. In marking mode
  the marks count, not the row the cursor is on.
- **Rename marked** (F2 with at least two marked entries):
  - List with old and new name; a green check mark means “will be renamed”, a red icon shows a conflict
    (duplicate name, file exists already, invalid characters) – then *Rename* is disabled, and the reason
    is in the tooltip and below the preview.
  - **Warning when the file extension changes**: if the extension would change (`.jpg` → `.png`, the
    extension is dropped, a file without extension gets one), a yellow warning icon appears in front,
    the new name is orange and the bottom line says for how many. Renaming is still possible in case it is
    intended. Changing only the case (`.JPG` → `.jpg`) does not count as a change.
  - On the right a **preview** of the selected entry: for images a thumbnail (rotated correctly according
    to EXIF), plus date, size and pixel dimensions.
  - *Order*: as in the view (e.g. sorted by date), name (purely lexical as in the file list, see below),
    modification date or size – determines the numbering.
  - *Numbering* tab: prefix, start, step, digits (auto = as many as needed), suffix; keep the extension
    or set a new one.
  - *Find & Replace* tab: text or regular expression, optionally case sensitive and including the
    extension; plus the case (lower, UPPER, First letter upper case).
  - The settings (start, step, digits, options, order, tab) are remembered, the names are not: prefix,
    suffix, new extension, find and replace are empty each time. Afterwards the renamed entries are
    marked.
  - Swapping works too (`a.txt` ↔ `b.txt`): renaming happens in two steps via temporary names; on an
    error everything is rolled back.
  - Examples:

    | Goal | Setting | Result |
    |---|---|---|
    | Number holiday photos | Numbering, order *Modification date*, prefix `Rome_2025_`, digits 3 | `Rome_2025_001.jpg`, `Rome_2025_002.jpg`, … |
    | Replace the camera prefix | Find `IMG_`, replace `Rome_` | `IMG_4711.JPG` → `Rome_4711.JPG` |
    | Remove additions | Find `_.*`, regular expression, replace empty | `Aby05_Sewande.jpg` → `Aby05.jpg` |
    | Swap parts | Find `(\d+)-(\d+)-(\d+)`, regular expression, replace `\3.\2.\1` | `2025-03-14 note.txt` → `14.03.2025 note.txt` |
    | Unify extensions | Find `.JPEG`, *Change the extension too*, replace `.jpg` | `a.JPEG` → `a.jpg` |
    | All lower case | Find empty, case *lower* | `Report FINAL.PDF` → `report final.PDF` |

- **Clear all marks** (Ctrl+Shift+A): in the context menu of the file pane and under *Edit*; with marking
  mode on, also Ctrl+click on its toggle (the mode stays on). Example: marked scattered files in marking
  mode, copied with F5 → Ctrl+click on the toggle, start the next selection.
- **Path bar** above each file pane:
  - A click on a part of the path goes directly to that folder. Example: the pane shows
    `/home/<user>/Projects/web/css`, a click on `Projects` goes to `/home/<user>/Projects`, and the folder
    `web` you came from is selected. The part under the mouse is underlined.
  - Only a click after the path (on the empty area to the right) or Ctrl+L makes it editable.
  - If the path is too long, it is shortened at the front with `…`; a click on `…` leads to the last
    hidden folder.

  While editing:
  - While typing, the first matching folder is completed and selected (`~/dow` → `~/Downloads`), with the
    list of all matching ones below. Case does not have to match.
  - Tab or → accepts the suggestion including `/` and shows the subfolders, Enter goes there.
  - Hidden folders appear as soon as you start with `.`, even when hidden files are hidden
    (e.g. `~/.co` → `~/.config`).
  - `~` and environment variables are expanded.
- **Back / Forward**: the buttons ◀ ▶ at the top of each file list (next to ▲) go one step back or
  forward in the history of this pane, like Alt+← / Alt+→ and the arrows in the toolbar. The tooltip
  names the destination (e.g. “Back to /home/<user>/Projects”); without a previous or later folder the
  button is greyed out. Example: `~/Projects` → `~/Projects/web` → `~/Projects/web/css`, ◀ twice leads to
  `~/Projects`, ▶ back to `~/Projects/web`.
- **Swap**: the ⇄ button (⇅ with stacked lists) in the toolbar or Ctrl+U swaps the folders of the two
  file lists.
- **Display** per file list, via *View → Display*, the context menu of an empty area or Ctrl+F1 … Ctrl+F4.
  It applies to the active pane and is saved separately for each pane.

  | Display | Shortcut | Contents |
  |---|---|---|
  | Details (default) | Ctrl+F1 | name, size, type, date, optionally description |
  | Long | Ctrl+F2 | name, size, date, permissions, owner, group like `ls -l` (`-rw-r--r--  <user>  <group>`); on Windows attributes (`R` read-only, `H` hidden, `S` system, `A` archive, `C` compressed, `E` encrypted) and owner |
  | Brief | Ctrl+F3 | names only, column by column from top to bottom (column width after the longest name, at most 60 characters); ←/→ change the column |
  | Tiles | Ctrl+F4 | large icon, next to it name, type, size and date |

  Selection, marking mode, shortcuts, drag & drop and context menu work the same in all displays.
  Sorting works via the column headers of Details/Long (by name, size, type, date); the order applies to
  Brief and Tiles as well.

  Names are sorted purely lexically, numbers are not evaluated. Umlauts sort with their base letter
  (`Äpfel` with `Apfel`). Example:

  ```
  Lucia001.png
  Lucia002.png
  …
  Lucia008.png
  Lucia2.png
  Lucia3.png
  ```

  If you want numbers in the right order, number them with leading zeros (*Rename marked*, digits = 3).
  The folder tree sorts the same way.

  Two settings under *Options → Settings → General*, they take effect immediately:
  - *Case-sensitive sorting by name* – on by default on Linux (like `ls`: upper case before all lower
    case), off on Windows.
  - *Show folders before files* – on by default: folders first, by every column and also descending.
    Turned off, folders and files are mixed (like `ls`).

  ```
  case-sens., folders 1st  case-insens., folders 1st  case-sensitive, mixed (like ls)
  Pictures/                Pictures/                  Pictures/
  notes/                   notes/                     Zebra.txt
  Zebra.txt                apple.txt                  apple.txt
  apple.txt                Zebra.txt                  notes/
  ```

  Sorted by size, type or date, equal values are ordered by name.
- **Scrollbar in long lists:** dragging the handle slowly scrolls the list line by line, even with very
  many files. Dragging fast moves the list as far as a normal scrollbar would. Between slow and fast the
  speed changes smoothly. At the end of the track the end of the list is always reached, even after
  dragging slowly before. Example with 50,000 files and an 800 pixel track:

  ```
  slow (below 200 pixels/s)   drag 10 pixels → 10 lines further
  fast (from 800 pixels/s)    drag 10 pixels → about 650 lines further
  ```

  The threshold is set under *Options → Settings → General → Normal scrollbar from* (default 800
  pixels/s). A quarter of it is the limit for line-by-line dragging. 0 turns the feature off. With short
  lists the scrollbar behaves as always, as does the mouse wheel (3 lines per notch).
- **Font and icon size** under *Options → Settings → Font and icons of the file lists*: custom font and
  size (e.g. “DejaVu Sans Mono, 12 pt”), icons in lists 16 … 48 pixels, for tiles 32 … 128 pixels.
  Applies to both file lists, the folder tree and the favorites bar; menus and dialogs keep the system
  font. When the font size changes, the columns grow or shrink in the same proportion.
- **Appearance** under *Options → Appearance*: System, Light (FlatLaf Light) or Dark (FlatLaf Dark, with
  brighter text and darker lists for more contrast). All menus (menu bar, context menus, pick lists like
  Ctrl+D) have a colored border and a softly tinted background so that they stand out from the file list.
- **Archives**: view, extract, create and modify:
  - ZIP and TAR (`.tar`, `.tar.gz`/`.tgz`, `.tar.bz2`, `.tar.xz`) built in, 7z via the program `7z`
    (package `p7zip-full` or 7-Zip). RAR, ISO and CAB can be viewed and extracted with `7z`, but not
    modified. Single compressed files (`.gz`, `.bz2`, `.xz`) can be extracted.
  - Enter, double-click or F3 on an archive opens the **archive window** (a matching “Open with” rule
    takes precedence): contents as a tree, *Extract …* (selection or everything), open a file by
    double-click, *Add …* (also by drag & drop from the panes onto a folder in the archive), *Rename*
    (F2), *Delete* (Del)
  - **Extract** (Alt+E or Alt+F9, context menu): destination selectable, the folder of the other pane is
    suggested; optionally into a new folder named after the archive. *Extract here* only creates this
    folder if the archive does not already contain exactly one folder.
  - **Create archive** (Alt+P or Alt+F5, context menu) from the selection: name, format, destination
    folder and
    - *Compression*: none (fastest), fast, normal, small (slow). TAR only bundles.
    - *Password* (ZIP and 7z only, needs 7z): AES-256. With 7z the file names are encrypted as well, with
      ZIP they remain readable. Leave empty = unencrypted.
    - Format and compression are remembered for next time, the password is not.
  - Encrypted ZIP and 7z archives: the password is asked for when opening, extracting or modifying. When
    adding, it is checked first, and the new files are encrypted as well.
  - Examples: see [Archives: examples](#archives-examples)
- **Network**: access to NAS (e.g. Synology) and servers, *Network* menu (differences on Windows: see
  [Windows](#windows)):
  - *Connections …* creates connections: SMB/Windows share, SFTP, FTP, FTPS, WebDAV (also HTTPS) and NFS,
    each with server, port, share or start path and user. List and menu show the type after the name,
    e.g. “Homepage (SFTP)”. The order (also in the menu) can be changed with *Move up* / *Move down*,
    Ctrl+↑/↓ or by dragging with the mouse, e.g. to put the most used connection at the top.
  - Type *SSH* does not mount anything but opens an external terminal with a shell on the server (`ssh`,
    optionally right in the start folder). `ssh` asks for the password or passphrase there itself; the
    command appears in the output pane. The terminal window carries the name of the connection as its
    title, e.g. “Webserver (SSH)”, instead of the changing “user@host:folder” of the shell on the server.
  - A click on a saved connection connects and opens it in the active pane. The connection stays until
    you disconnect or log out. While connecting, the mouse pointer shows an hourglass (not during
    password prompts).
  - Password: asked for when connecting, or optionally saved in the system keyring (GNOME Keyring/KWallet,
    on Windows the Credential Manager), never in the configuration file. Connections to the same server
    with the same user share the password. If a saved password no longer works, you are asked and the
    new one is saved afterwards.
  - Connected network drives also appear in the drive selector. *Network → Disconnect* disconnects them,
    as does a right-click in the drive selector. If a connection cannot be disconnected (“file system is
    busy”), the window shows, as with *Unmount* (see drive selector), the programs that work in it or have
    files open in it, and where they were started from (Linux), e.g.:

    ```
    <user>@raspi (SFTP) could not be disconnected:
    gio: sftp://<user>@raspi/: File system is busy

    ☑ bfs   252966   has 53 924 files/folders open in it   find / -name Merge.rc …   (started by claude in PyCharm)
    ```

    Here a `find /` was searching all folders, including the network drives under
    `/run/user/1000/gvfs/`. *Terminate and disconnect* ends it and disconnects. For a search across the
    whole system, `find / -xdev …` keeps it out of the network drives.
  - Upload and download = copy/move between the panes (F5/F6, drag & drop)
  - Examples for NAS, web server and SSH hosts: see
    [Network connections: examples](#network-connections-examples)

  Technically `gio` (gvfs) mounts the connection, and the files then appear under
  `/run/user/<uid>/gvfs/`. Changes others make on the server are shown with Ctrl+R, because they are not
  reported automatically there.

  If the session to the server breaks without gvfs noticing, the connection remains but its folder is
  broken: `ls /run/user/1000/gvfs/` shows it with `??????????`, every access ends with “input/output
  error”. When connecting, the file manager detects this, disconnects once and reconnects. The output
  pane then shows e.g.:

  ```
  20:31:12 [Homepage] Connected, but its folder is not readable (session dropped?) – disconnecting and reconnecting
  20:31:12 [Homepage] gio mount sftp://<user>@<server>:2222/
  20:31:14 [Homepage] Connected: /run/user/1000/gvfs/sftp:host=<server>,port=2222,user=<user>
  ```

  If the folder is still unreadable after reconnecting, gvfsd-fuse (the service behind
  `/run/user/<uid>/gvfs/`) still points to the old, broken connection. The new connection itself works
  (`gio list sftp://…` succeeds), only the folder does not; the system log (`journalctl --user`) then
  repeatedly shows
  `gvfsd-fuse: The peer-to-peer connection failed: The name :1.600 was not provided by any .service files`.
  Disconnecting and reconnecting does not help, only restarting the gvfs services or logging out and in.
  The file manager offers the restart (button *Restart gvfs and connect*) and reconnects afterwards:

  ```
  11:09:40 [Homepage] Folder still not readable after reconnecting – gvfsd-fuse probably still points to an old connection
  11:09:45 [Homepage] gvfs services restarted (systemctl --user restart gvfs-daemon) – reconnecting
  11:09:47 [Homepage] Connected: /run/user/1000/gvfs/sftp:host=<server>,port=2222,user=<user>
  ```

  By hand: `systemctl --user restart gvfs-daemon` – without `sudo`, because these are the services of
  the logged-in user. The restart disconnects all network connections; transfers running over them are
  aborted.
- **Copy/move**, also for several files:
  - Drag & drop asks: *Move here*, *Copy here*, *Copy here (new and changed only)*, *Link here* (symbolic
    link) or *Cancel*. With Shift held down, “Move” is preselected. The question can be turned off in the
    settings. Then drag & drop copies directly, with Shift it moves.
  - F5 / F6 copies or moves to the other pane. The question for F5 offers *Copy*, *New and changed only*
    and *Cancel*.
  - Ctrl+C / Ctrl+X / Ctrl+V via the clipboard (compatible with KDE/GNOME file managers)
  - **Copy new and changed only**: *Copy here (new and changed only)* with drag & drop, *New and changed
    only* in the F5 question, *Copy to the other pane (new and changed only)* in the context menu and in
    the *File* menu. Meant e.g. for uploading homepage files. It starts without a question. Missing files
    are added. An existing file is only replaced if the new one is younger or, with the same date (±2 s,
    because of FAT/exFAT), has a different size; unchanged ones are skipped. Only files are compared:
    folders are always looked into, even if the folder itself is old or unchanged, because its date says
    nothing about the files in it. The modification time is kept when copying, also to network drives
    (SFTP via gvfs). You are only asked when a file in the destination **is newer and has different
    contents**, i.e. was probably changed there. If it is just younger but the same (e.g. uploaded
    earlier with another program that does not keep the time), it is skipped silently. The contents are
    only read for such younger files of equal size. The *Destination is newer* window (resizable) lists
    them with the path relative to the destination (e.g. `/de/Softwareprojekte_DE.html`), date and size
    on both sides. A check mark decides for each file: checked = replace by the older source, otherwise
    the newer one stays in the destination. *Replace all* / *Replace none* set all check marks. For text
    files, *Differences …* shows a diff (destination ↔ source, see *Compare marked*). *Copy* starts,
    *Cancel* copies nothing at all.

    Example: drag the folder `Homepage` onto the server via an SFTP connection → *Copy here (new and
    changed only)*. Locally changed pages, even deep in `de/`, are uploaded, unchanged ones skipped. If a
    page was changed on the server, it appears in *Destination is newer*; *Differences …* shows what is
    different there.
  - **Destination already exists** (applies to drag & drop, F5/F6 and paste): for each affected item a
    question appears that shows the existing and the new version side by side. For images these are
    thumbnails with dimensions (e.g. “4032 × 3024 pixels”), otherwise icons. Below are size and
    modification date with a comparison, e.g. “2.4 MB (larger)” and “modified 11/12/26 6:03 PM (newer)”.
    - Files: *Replace*, *Keep both* (the new one is then called e.g. `photo (2).jpg`), *Skip*, *Cancel*
    - Folders: *Merge, replace files with the same name*, *Merge, keep existing files*, *Keep both*
      (`photos (2)`), *Skip*, *Cancel*
    - *Skip* is preselected, Esc cancels without copying anything.
    - With *Apply to all … further …* the answer applies to all remaining files or folders with an
      existing destination in this operation.
  - **Compare marked** (context menu, *File*): appears in the context menu when exactly two text files are
    marked, in one list or one in each list. The comparison program can be set under
    *Options → Settings → Programs → Compare (diff)*. Default on Linux is `diff -u`, on Windows empty:
    then the file manager compares itself (same output as `diff -u`). The two files are appended or
    inserted at `{a}` and `{b}`. Text output appears in color in its own window (red = left only, green =
    right only), graphical programs show their own. Identical files are reported by a message without
    starting the program. Examples: `diff -u`, `meld`, `kdiff3`,
    `C:\Program Files\WinMerge\WinMergeU.exe /u {a} {b}`.

    Program paths with spaces do not need quotes; this applies to all programs under
    *Options → Settings → Programs* and to *Open with*. The file manager looks for the longest beginning
    of the command that exists as a file; on Windows `.exe` may be omitted. If there is none, the command
    is split at every space as usual. Quotes do no harm, though; both work:

    ```
    C:\Program Files\WinMerge\WinMergeU.exe /e /u {a} {b}
    "C:\Program Files\WinMerge\WinMergeU.exe" /e /u {a} {b}
    ```

    This does not apply to arguments with spaces, they still need quotes; file names inserted for `{a}`,
    `{b}` or `{file}` do not.
  - **Duplicate** (Ctrl+Shift+D, context menu, *File*, *Edit*): creates a copy of the marked entries
    (otherwise of the entry under the cursor) in the same folder, like copy and paste in one step. Folders
    are copied with their contents, descriptions come along. Afterwards the copies are marked. Example:
    `report.odt` → `report (copy).odt`; if that exists already, `report (copy 2).odt`.
  - Progress display with cancel; for existing destinations you are asked whether to overwrite or skip
  - When copying and moving it also shows how much has been transferred, the rate and the estimated
    remaining time (min:sec, from one hour h:mm:ss), e.g. when downloading from a server:

    ```
    Copying: /run/user/1000/gvfs/sftp:host=<server>/data/backup.tar
    31.4 GB of 96.0 GB · 42.7 MB/s · 25:47 left
    ```

    The rate applies to the last 20 seconds, so the remaining time adapts when the connection gets faster
    or slower. It appears after 3 seconds of transfer. Skipped files (existing, not newer) do not count
    towards the rate, otherwise it would seem to jump. If no data arrives for 20 seconds, it says
    *transfer stalled*.
- **File type from the contents** (*Type* column, properties, *Open with*): the type is determined from
  the signatures at the beginning of the file, not from the extension. An extension that does not match
  the contents can disguise malware (e.g. a Windows program called `invoice.pdf`).
  - The extension may only refine the type if it matches the contents: text + `.csv` → CSV document,
    ZIP + `.docx` → Word document. Only when the contents reveal nothing at all does the extension alone
    count.
  - **Text files may have any extension** (`.conf`, `.bak`, `.cfg`, `.old`, extensions of programs or
    users). Text is only suspicious when the extension pretends a binary format: image, audio, video,
    font, PDF, archive, office, program (e.g. a script called `photo.jpg`).
  - If the extension does not match, the column shows the real type in orange with ⚠, the tooltip
    explains it. When opening (Enter, double-click, *Open with*) you are asked first, with *Cancel*
    preselected. The internal viewer (F3) and a custom editor (F4) only display and do not ask.
  - On Windows, scripts (`.bat`, `.ps1`, `.vbs`, `.js` …) are additionally marked as “gets executed” and
    you are asked before opening, because Windows runs them because of their extension.

  | File | Contents | *Type* column |
  |---|---|---|
  | `report.pdf` | PDF | PDF document |
  | `invoice.pdf` | Windows program | ⚠ DOS/Windows executable (extension .pdf does not match) |
  | `photo.txt` | PNG | ⚠ PNG image (extension .txt does not match) |
  | `data.csv` | text | CSV document |
  | `settings.bak`, `note.myformat` | text | plain text document |
  | `holiday.jpg` | text | ⚠ plain text document (extension .jpg does not match) |
  | `notes` (no extension) | text | plain text document |

  The type names follow the user interface language. In English they come from Qt's type database; in
  German, on Linux from the system database, on Windows (Qt only brings English ones there) from a
  built-in list of about 130 common types, rare types appear in English there.

  Sorting by *Type* still follows Qt's own type name (from the extension). On network drives the display
  reads the beginning of every visible file over the network.
- **Symbolic links** (on Windows also junctions) can be recognized by the arrow in front of the type:
  `→ PDF document`, `→ Folder`. The tooltip of the *Type* column names the target, e.g. *Symbolic link to
  /home/<user>/Downloads/report.pdf*. The original itself has no arrow.
- **Broken symbolic links** (the target was deleted, moved or is not mounted) appear in red, without a
  size, with the type *→ Symbolic link to deleted file* and the date of the link itself; the tooltip
  names the missing target. Example: `ln -s ~/Downloads/report.pdf ~/Desktop/report.pdf`, then delete
  `report.pdf` in Downloads → the link on the desktop turns red.
- **Context menu** with the usual file operations, the most frequent first: copy, cut, paste, duplicate,
  rename, trash, delete permanently; below that *Copy name*, *Copy name with path*, *Copy path*, then copy/move to
  the other pane, new folder …
  Example: right-click on `report.pdf` → *Copy name with path* → `/home/user/Documents/report.pdf`
- **Properties** (Alt+Enter or context menu): type, location, size (for folders including contents,
  counted in the background), timestamps, owner. On Linux/macOS the **permissions** can be changed as with
  `chmod`: with check boxes for owner/group/others, special permissions (Set-UID, Set-GID, Sticky) or as
  an octal number, optionally recursively for the folder contents. With several selected items, mixed
  permissions (“partially” checked) stay unchanged. On Windows there is the *Read-only* attribute
  instead.
- **Function key bar** at the bottom as in Double Commander: F2 Rename, F3 View, F4 Edit, F5 Copy, F6
  Move, F7 New folder, F8 Delete, F9 Terminal (with Shift: Claude Code; can be hidden via *View*)
- **Internal viewer** (F3) for text, hex and images:
  - detects UTF-8, UTF-16 and Windows-1252
  - find with Ctrl+F, find next with F3
  - word wrap with W, zoom with + / - / 0
  - Browse with the buttons *◀ Previous* / *Next ▶*, forward with → / ↓ / Space / N / Alt+→, back with
    ← / ↑ / Backspace / P / Alt+← (in the search field the keys belong to the search text; scroll the
    text with Page Up/Page Down, mouse wheel or scrollbar), in the order of the file list (its sorting,
    without hidden files; folders are skipped). Next to it is the position, e.g. “4 / 27 files”.
  - If at least two files are marked in the file list, the viewer only browses through the marked ones
    (“2 / 5 marked files”). Example: mark photos `IMG_0012.jpg`, `IMG_0040.jpg` and `IMG_0107.jpg` with
    Ctrl+click, press F3 on the first, browse through exactly these three with N. If the displayed file
    itself is not marked, it goes to the next marked one before or after it.
  - Which file F3 (and F4) opens: the one under the cursor if it is marked or nothing is marked;
    otherwise the first marked one. If the cursor is on a folder after marking, for example, F3 still
    opens the marked file.
  - Esc closes
- **Starting programs**: a double-click or Enter on an executable program file (e.g. a built executable
  or an AppImage) starts it in its folder. For executable scripts (first line starts with `#!`,
  e.g. `#!/bin/bash`) you are asked: *Run*, *Open* or *Cancel*. Other files with the executable bit set –
  e.g. a PDF on a FAT/NTFS drive, where every file is executable – open normally without asking.
  - For Java archives (`.jar`) you are asked: *Run* (with `java -jar` in the file's folder, the output
    appears in the output pane), *Open as archive* (archive window) or *Cancel*. Java is looked up in
    `PATH` (on Windows `javaw` is preferred, without a console window), otherwise under `JAVA_HOME`. If
    there is an *Open with* rule for `*.jar`, it applies without asking. Example – equivalent to *Run*
    for `/path/to/program.jar`:

    ```bash
    cd /path/to && java -jar program.jar
    ```
- **Output pane** at the bottom (*View → Output pane*, Ctrl+Shift+O), with scrollbar:
  - shows what started programs output (double-click on a program or script, *Open with*), including
    error output, plus “exited with code …” when a program ends with an error, and start errors
  - Installed desktop applications from *Open with* (browsers, image editors …) start quietly: their output
    appears only if they end with an error (the last 20 lines). Example: opening an HTML file in a browser
    no longer shows `Gtk-Message: Failed to load module "xapp-gtk3-module"`. Commands you entered yourself
    still show everything.
  - The left button in the title bar detaches the pane as a separate window (e.g. for a second monitor)
    and docks it again; the same goes for the shell window.
  - shows the connection setup to network drives: the `gio mount` command and its messages (on Windows
    the API call and the result), *Connected* or the error, as well as disconnecting. Passwords never
    appear.
  - Every line has the time and origin, e.g. `14:02:11 [NAS] gio mount smb://admin@diskstation/home`.
  - logs every file when copying and moving to or from a network drive (SFTP, SMB, FTP, WebDAV …):
    uploaded, downloaded or skipped, with the reason, and a total at the end. Errors appear here too.
    Example of an upload with *Copy here (new and changed only)*:

    ```
    14:20:03 [<user>@<server>:2222 (SFTP)] Copying to /run/user/1000/gvfs/sftp:host=<server>,…/htdocs
    14:20:04 [<user>@<server>:2222 (SFTP)] skipped (not newer): Homepage/index.html
    14:20:04 [<user>@<server>:2222 (SFTP)] uploaded: Homepage/de/Page_DE.html
    14:20:05 [<user>@<server>:2222 (SFTP)] Done: 1 uploaded, 1 skipped
    ```

    Without that option, existing files you did not want to replace show up as *skipped (exists)*. Local
    copy operations are not logged.
  - **Detach as a separate window:** double-click the *Output* title bar or the small window icon on its
    right, or drag the title bar out of the main window. The window can be moved freely, e.g. to a second
    screen. Another double-click on its title bar puts it back; dragging it to the top or bottom edge of
    the main window docks it there. The shell pane (F12) can be detached the same way.
  - At program start it is always closed and only opens when something is output. Opening automatically
    can be turned off in the pane's context menu (*Show automatically on new output*), which also has
    *Clear*. Height and position (bottom or top, also as a separate window) are saved. The last 5000 lines
    are kept.
  - Started programs keep running when the file manager is closed; their output is then no longer shown.
- **Find files** (*Search → Find files …*, Alt+F7): searches from the folder of the active pane
  (changeable). The hits appear continuously in a list in the search window, *Cancel* or Esc stops a long
  search. All chosen conditions must apply.
  - **Always starts empty:** after closing, the window opens without the entries and hits of the last search;
    only *Search in* is filled with the current folder. *Clear fields* does the same in the open window,
    keeping *Search in* and the list of hits. Example: after searching for `*.pdf` older than 30 days, one
    click on *Clear fields* is enough to search for `invoice` in the same folder.
  - **Name:** without wildcards, part of the name is enough (can be turned off with *Part of the name is
    enough*), with `*` `?` `[…]` a pattern as in the shell applies, plus regular expressions. If the input
    contains typical characters like `\` `^` `$` `|` `(` `+` or `.*`, *Regular expression* is checked by
    itself while typing. If you set or cleared the check mark by hand, it stays that way.

    ```
    invoice             Invoice_2026.pdf, old-invoice.txt
    *.pdf               all PDF files
    ^IMG_\d+\.jpg$      IMG_1234.jpg, not IMG_1234 (2).jpg
    ```

  - **Case sensitive** (for name and contents): on by default on Linux, off on Windows.
  - **Include subfolders** and **Follow symbolic links**: on by default. Loops are detected. The search
    does not follow a link to a folder above the start folder, otherwise it would search everything above
    it too. An example is Wine's `~/.wine/dosdevices/z:`, which points to `/`.
  - **On Windows** these rules apply to symbolic links *and* junctions (folder links); that is what the
    options are called there. The compatibility junctions in the user profile (`Application Data`,
    `My Documents`, `C:\Documents and Settings` …) are hidden and marked as system files. Their contents
    deliberately cannot be listed; the search skips them silently instead of reporting them as “not
    readable”.
  - **Exclude folders**, separated by `;`. With `/` or `~` at the start it is exactly this folder and its
    contents, without `/` every folder with this name, also with `*` and `?`. The *…*
    button next to it appends a folder chosen in a file dialog (below the home folder as `~/…`); the list
    can still be edited by hand.

    ```
    /timeshift; .git; node_modules; ~/tmp
    ```

  - **Search mounted file systems**: off by default, like `find -xdev`. The search then stays in the file
    system of the start folder; a Google Drive or network drive mounted in `~` does not slow it down.
  - **File types:** groups (Images, Documents, Audio, Video, Archives, Source code) and/or own extensions,
    e.g. `pdf, odt`.
  - **Folders** count as hits as long as only name, age or date apply; with a file type, search text, a
    size or duplicates the search only finds files. **Folders only** (at the bottom of the *File types*
    choice), on the other hand, finds no files, like `find -type d`. Name, age, date and *Exclude folders*
    still apply; extensions, contents, size and duplicates are greyed out meanwhile, as is the special
    search. Example: name `node_modules`, *Part of the name is enough* off, *Folders only* → all
    `node_modules` under `~/src`.
  - **Search in files:** words, `"phrases in quotes"`; any of the words (or) or all (and), optionally
    whole words only. The file's text is searched as UTF-8.
  - **Advanced:** age by modification date (*older than* and/or *not older than*, seconds to years; both
    together make a range, e.g. older than 7 and not older than 30 days), size (larger than / smaller
    than), creation and modification date (after / before). If a range is empty, such as “older than 30”
    and “not older than 7 days”, the window says so instead of finding nothing. Linux only knows the
    creation date on some file systems (ext4, btrfs yes; network drives, FAT often not). Files without
    this date then do not count as hits; the status bar gives their number. *Reset all filters* turns
    age, size, date and duplicates off again and sets the default values.
  - **Find duplicates:** files with the same name, the same size and/or the same contents (checksum, only
    calculated for files of the same size). The list shows them in numbered groups. Symlinks and hard
    links to the same file do not count as duplicates.
  - **Special → Only search for symbolic links that point nowhere:** finds links whose target no longer
    exists. The list shows the target as well (`old.txt  →  /media/usb/old.txt`). Name, file type and date
    still apply; contents, size and duplicates are turned off meanwhile. While this applies, the tab is
    called *Special ●*, and the other tabs say “turned off because of the special search”.
  - **Using hits:** double-click or Enter shows the file in the active pane. Otherwise the same keys
    apply in the hit list as in the file pane:

    | Key | Effect |
    |---|---|
    | F3 | view in the internal viewer; N / P (or Alt+→ / Alt+←) browses through the hits there (with several selected only through those) |
    | F4 | edit |
    | F5 / F6 | copy / move to the folder of the active pane (with confirmation) |
    | Del / F8 | move to trash |
    | Alt+Del | delete permanently (with confirmation), e.g. broken links from the special search |
    | Ctrl+Shift+N / C / P | copy name / name with path / folder |
    | Alt+Enter | properties |

    The context menu also offers *Open*, *Open with*, *Compare* (two selected text files) and
    *Remove from the list*. Example: search for `*.log`, select all hits, press F3 and look at one log
    after the other with N.
- **New version**: on program start MHSFileManager asks GitHub in the background whether there is a newer
  version and offers it. Without internet nothing happens; starting does not get slower.
  - Turn on/off: *Options → Settings → General → Check for a new version on program start* (default: on).
    Manually at any time: *Help → Check for updates …*
  - Example: “MHSFileManager 0.22 is available, 0.21 is installed.” → *Update now* downloads and installs
    it and offers a restart, *View changes* opens the release page, *Skip this version* stays quiet until
    the next one, *Later* asks again on the next start.
  - What *Update now* does:

    | Installation | Steps |
    |---|---|
    | Linux, executable (e.g. `~/bin/MHSFileManager`) | download, compare checksum (SHA-256), trial start, then replace |
    | Windows, installer | download installer, compare checksum, run silently; the program then starts again |
    | Windows ZIP, source code, folder without write permission (e.g. `/usr/local/bin`) | only *Open download page* |

    While file operations are running, there is no restart.
  - This reads the file `update.json` of the latest release. That also works with a VPN: the GitHub API (used
    up to version 0.20) allows only 60 requests per hour and IP address, which you share with others in a
    VPN. If GitHub still refuses (“rate limit reached”), try again later or without the VPN. To check:
    `curl -L https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/update.json`
  - Show the installed version without a window (Linux): `MHSFileManager --version`
- **Start folders**: by default both panes start in the home folder. Under
  *Options → Settings → Open the last shown folders on start* you can choose to reopen the folders from
  the last exit. If one of them no longer exists (e.g. an unplugged USB stick), that pane starts in the
  home folder. When started with folders (`MHSFileManager <folder1> <folder2>`), those apply.
- **Open with …**: Enter or double-click uses the system default application by default. This can be
  changed per file type:
  - context menu → *Open with* → *Set as default for \*.ext*
  - *Other program …* with “Always use”
  - in the settings as a rule table (pattern → command, `intern` = internal viewer)

  On Linux the menu lists the matching installed applications. On Windows there is additionally the
  Windows chooser dialog.
- **Already open? Switch to it** (Linux/BSD with X11): if the file is already open in a window,
  double-click/Enter, F4 or *Open with* switch to that window's workspace and raise it (also when
  minimized) instead of opening the file again. The status bar names the window and workspace, e.g.
  ““plan.mm” is already open: plan - Freeplane … (Workspace 2)”.
  - A window is recognized if its title contains the full path (e.g. Freeplane), its program was started
    with the file (e.g. `okular plan.pdf`) or currently holds the file open (e.g. LibreOffice). The bare
    file name in the title is not enough, otherwise a file of the same name from another folder would match.
  - A file that a program opened later via its own menu and does not keep open is not recognized – it then
    opens as before.
  - Starting programs and scripts (also `java -jar`) is not checked: they can be started several times.
    Running scripts (`python3 script.py`) do not count as “a window with script.py”.
  - On Wayland and Windows there is no window list for programs; files open as before.
  - To check what the window manager reports (window, workspace from 0, process, title):

    ```bash
    wmctrl -lp
    ```
- **History** of visited folders and opened files:
  - *History* menu and the ▾ button next to the path bar
  - on by default; can be turned off under *Options → Settings* (this deletes the saved history)
  - **Excluding folders:** if there is a file `.nohistory` in a folder or one of its parents, neither this
    folder nor its subfolders nor the files opened in them go into the history. An entry remembered
    earlier below it disappears at the next visit. Back/Forward (Alt+←/→) still work. Example:

    ```bash
    touch ~/Private/.nohistory      # ~/Private and everything below: no history
    rm ~/Private/.nohistory         # back to normal
    ```

    It is more convenient via the *History* menu, based on the folder of the active pane:
    - *Exclude this folder* creates an empty `.nohistory` there (on Windows additionally with the “hidden”
      attribute) and immediately removes existing history entries below it.
    - *Include this folder again* appears when there is a `.nohistory` there, and deletes it. If it is not
      empty (e.g. a renamed file), you are asked first.
    - If the folder is excluded via a parent, it says *Excluded via …* (greyed out). Including it again
      then works in that folder.
  - the number of entries can be set

## Network connections: examples

Create them under *Network → Connections … → New*. Fields not mentioned here stay empty or on
“Default”. The *Address* line in the dialog shows what they result in.

**Synology NAS via SMB** (enabled by default on Synology)

| Field | Entry |
|---|---|
| Type | SMB / Windows share |
| Server | `diskstation` or the IP address, e.g. `192.168.1.20` |
| Share/path | `home` (your own files) or e.g. `photo`, `home/Photos`; leave empty or *Fetch shares …* shows the choice |
| User | DSM user, e.g. `<user>` |
| Password | enter it and check *Save password in the keyring*, or leave it empty (asked for when connecting) |

→ Address `smb://<user>@diskstation/home`

**Host from `~/.ssh/config` via SFTP** – e.g. with this entry in `~/.ssh/config`:

```
Host myserver
    HostName 203.0.113.10
    User ubuntu
    IdentityFile ~/.ssh/id_ed25519
```

| Field | Entry |
|---|---|
| Type | SFTP (SSH) |
| Server | `myserver` (the name after `Host`) |
| Port, user, password | leave **empty** – `ssh` takes address, user, port and key from `~/.ssh/config` |
| Path | optional, e.g. `home/ubuntu` as start folder |

→ Address `sftp://myserver/`. With a key without passphrase (or in the ssh-agent) this connects without a
question. A user or port entered here would override the values from `~/.ssh/config`.

**Web server via SFTP with password**

| Field | Entry |
|---|---|
| Type | SFTP (SSH) |
| Server | `www.example.com` |
| Port | only if different, e.g. `2222` |
| Path | e.g. `var/www/html` |
| User / password | credentials from the hosting provider |

→ Address `sftp://deploy@www.example.com:2222/var/www/html`. Uploading: open the local folder in one
pane and the web server in the other, mark files and press F5.

**Shell on the web server via SSH** – opens a terminal, not a network drive

| Field | Entry |
|---|---|
| Type | SSH (terminal on the server) |
| Server | `www.example.com` or a name from `~/.ssh/config` |
| Port | only if different, e.g. `2222` |
| Path | optional: start folder, e.g. `/var/www/html` or `~/htdocs`; empty = home folder |
| User | e.g. `deploy`; empty = from `~/.ssh/config` or the local user name |

→ Address `ssh -p 2222 deploy@www.example.com, start folder /var/www/html`. *Connect* (in the dialog:
*Open terminal*) starts `ssh -p 2222 -t deploy@www.example.com …` in the terminal; on the server the
shell changes to the start folder. If it is a Bash, it loads the profile as usual (`~/.profile`,
`~/.bashrc`) but keeps the window title on the name of the connection; other shells start unchanged. A
password cannot be saved here – use an SSH key for that (`ssh-copy-id deploy@www.example.com`).

**Nextcloud via WebDAV**

| Field | Entry |
|---|---|
| Type | WebDAV over HTTPS |
| Server | `cloud.example.com` |
| Path | `remote.php/dav/files/USER` |
| User / password | Nextcloud user and an app password (*Settings → Security*) |

## Archives: examples

**Send a folder as ZIP:** mark the folder `holiday-photos`, Alt+P, format *ZIP*, destination e.g.
`~/Desktop` → `~/Desktop/holiday-photos.zip`. With several marked items the dialog suggests the name of
the folder they are in.

**Pack a backup small:** mark the folder, Alt+P, format *TAR with xz*, compression *Small* →
`project.tar.xz` (permissions and symbolic links are kept, unlike with ZIP).

**Pack a lot quickly:** e.g. already compressed photos or videos – format *ZIP*, compression *None* or
*Fast*: hardly larger than *Normal*, but much faster.

| Compression | ZIP / gzip | xz | bzip2 | 7z |
|---|---|---|---|---|
| None | stored / level 0 | preset 0 | – | -mx0 |
| Fast | level 1 | preset 1 | level 1 | -mx1 |
| Normal | level 6 | preset 6 | level 9 | -mx5 |
| Small | level 9 | preset 9 | level 9 | -mx9 |

**Send something confidential:** mark the folder `taxes-2025`, Alt+P, format *7z*, enter the password
twice → `taxes-2025.7z`; without the password you cannot even see the file names. If the recipient is
going to extract it with Windows Explorer, better not choose an encrypted ZIP: Explorer cannot handle
AES-256, 7-Zip or WinRAR can.

**Extract a download:** open `~/Downloads` with `program-1.2.tar.gz` on the left and the destination
folder on the right, mark the archive, Alt+E → the destination is already the right pane; *Extract into
the new folder “program-1.2”* is only checked if the archive does not contain exactly one folder anyway.

**Get a single file out of an archive:** Enter on the archive, mark the file, *Extract …* – or just view
it with a double-click (it is extracted to a temporary folder for that; changes to it do not end up in
the archive).

**Add to an archive:** open the archive window and drag files from a pane onto the destination folder in
the tree – entries with the same name are replaced. With ZIP and TAR the whole archive is rewritten (into
a temporary file; the old one is only replaced at the end).

**Several archives at once:** mark them all, Alt+E → each one ends up in its own folder in the
destination.

Shortcuts: Cinnamon uses Alt+F5 itself (restore window), that is why there are Alt+P and Alt+E as well.

## Installation

Requires Python 3.9 or newer.

```bash
git clone https://github.com/martinschweikert17/MHSFileManager.git
cd MHSFileManager
python -m venv .venv
# Linux:   source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py            # or: python -m mhsfm
```

Start folders can be passed optionally: `python main.py /path/left /path/right`

### Start menu entry and default file manager

*Options → Start menu entry*:

- *Create / update*: entry in the application menu (Linux: under *Accessories*, Windows: in the start
  menu). It starts what is currently running: the executable or – when started from source – Python with
  `main.py`. *Remove* takes it out again.
- *Set as default file manager* (Linux): folders then open in MHSFileManager, e.g. from the desktop, via
  “Open folder” in a browser download or with `xdg-open ~/Documents`. The previous default (on Cinnamon
  `nemo.desktop`) is remembered, *Reset default file manager to …* restores it. This corresponds to
  *System Settings → Preferred Applications → File manager*. On Windows, Explorer cannot be replaced.

Installing with one command – build, copy to `~/bin/MHSFileManager` (also while the old version is
running) and let the start menu entry point to it:

```bash
python build.py --install
~/bin/MHSFileManager --set-default      # once: default file manager
```

A default that is already set stays with later `--install` runs. More switches without a window:

```bash
~/bin/MHSFileManager --install-desktop     # only create/update the start menu entry
~/bin/MHSFileManager --unset-default       # restore the previous default file manager
~/bin/MHSFileManager --uninstall-desktop   # remove the entry (restores the previous default if needed)
xdg-mime query default inode/directory     # check who is the default
```

On Linux this creates `~/.local/share/applications/MHSFileManager.desktop` and the icon in
`~/.local/share/icons/hicolor/<size>/apps/`; the default is in `~/.config/mimeapps.list`. On Windows,
`--install` installs to `%LOCALAPPDATA%\Programs\MHSFileManager\` and creates `MHSFileManager.lnk` in the
user's start menu folder.

### Building the executable

```bash
pip install -r requirements-dev.txt
python build.py           # a single file: dist/MHSFileManager or dist\MHSFileManager.exe
python build.py --dir     # folder dist/MHSFileManager/ (starts faster)
python build.py --install # build, copy to ~/bin, update the start menu entry
python build.py --dir --package  # Windows only: plus ZIP and installer (needs Inno Setup 6)
```

*Help → About* shows version, author, contact address and the link to the GitHub project. The version
consists of the version number and the Git commit, e.g. `0.1 (6fff446)`. A `-dirty` after it means:
there were uncommitted changes at start or build time. For a clean executable, commit first, then build.

In PyCharm there is the run configuration **Build Binary** for this. It uses the project interpreter,
which therefore has to be set to `.venv`. PyInstaller always builds for the running system, so build a
Windows `.exe` on Windows – or let GitHub build it:

### Letting GitHub build the Windows executable

The workflow `.github/workflows/windows-build.yml` runs on a Windows machine at GitHub:

1. Translation check `ci/i18n_check.py`: every text has an English translation with the same
   placeholders.
2. Functional test `ci/smoke_test.py`: main window without a screen, all archive formats and levels,
   encryption (7-Zip is installed there), invalid file names, keyring (Credential Manager) and the
   Windows network functions. For the network test, a share is created on the test machine itself,
   connected, read and disconnected again.
3. PyInstaller is reinstalled with a **self-compiled bootloader** (see below).
4. `python build.py --dir --package` → program folder `dist\MHSFileManager\`, from it
   `MHSFileManager-<version>-windows.zip` and with Inno Setup `MHSFileManager-<version>-setup.exe`
5. Start test: the `.exe` is started and must exit cleanly by itself after 5 s (environment variable
   `MHSFM_QUIT_AFTER=5000`). An error dialog at start is noticed this way. The version information of
   the `.exe` is checked as well. This happens twice (first start, second start with a warm file cache).
   The program logs when it reaches which step (environment variable `MHSFM_TIMING` = file, `MHSFM_T0` =
   start time). Result of a run on GitHub (first start; the step names are internal and German):

   ```
      0.48 s  main() erreicht (Python und Module geladen)
      0.56 s  QApplication
      0.56 s  Erscheinungsbild
      3.48 s  Hauptfenster aufgebaut
      3.59 s  Fenster angezeigt, Sanduhr aus
   ```

   At the second start the window is up after 1.2 s.

   Until the window is up, the mouse pointer shows an hourglass.
6. Installer test: install silently, start the installed program, uninstall again; program folder and
   start menu entry must be gone afterwards.

Every release contains the installer twice: with version number and as `MHSFileManager-setup.exe`. The
second name always stays the same, so a fixed link always leads to the latest installer:
`https://github.com/<user>/MHSFileManager/releases/latest/download/MHSFileManager-setup.exe`
(the release page of the latest version: `…/releases/latest`).

**Installer** (`…-setup.exe`): installs without administrator rights to
`%LOCALAPPDATA%\Programs\MHSFileManager` (optionally for all users to *Program Files*), creates the start
menu entry, optionally a desktop icon, and registers itself under *Settings → Apps* for uninstalling. Its
language follows Windows (German or English). To update, just install a newer version over it. **ZIP**:
the same program folder to unpack anywhere, without installation (start menu entry then via
*Options → Start menu entry*).

**Fewer false alarms from virus scanners** (e.g. Trend Micro, which likes to classify unknown programs as
suspicious):

| Measure | Why |
|---|---|
| Self-compiled PyInstaller bootloader | The supplied one is also found in malware and is in detection patterns |
| Program folder instead of a single file | The single file unpacks itself into a temporary folder at every start, a typical behavior of malware |
| Version information in the `.exe` (company, product, version) | Programs without information look anonymous |
| No UPX | Packed programs are considered particularly suspicious |

The warnings only disappear completely with a digital signature (e.g. free for open source projects via
the SignPath Foundation). Until then: add the program folder as an exception in the virus scanner or
report the file to the vendor as a false alarm.

When it runs and where the files end up:

| Trigger | Result |
|---|---|
| Push to `main` (not for README-only changes), pull request | *Actions* → click the run → at the bottom under *Artifacts* `MHSFileManager-windows-<commit>` (installer, ZIP and `licenses/`, 30 days) |
| by hand: *Actions → Windows-Build → Run workflow* | as above |
| push a tag `v…` | additionally a release with installer, ZIP and the license texts under *Releases* |

Example release:

```bash
git tag v0.22
git push origin v0.22
```

The functional test can also be run locally (`python ci/smoke_test.py`). It uses its own settings and
does not change the real ones. It always runs in German (`MHSFM_LANG=de`), even on GitHub's English
Windows.

## Windows

The program also runs on Windows (build the executable with `python build.py` on Windows). Differences:

| Area | Linux | Windows |
|---|---|---|
| Network: SMB (e.g. Synology) | via gvfs | via the Windows API (like “Map network drive”, without a drive letter) |
| Network: WebDAV | via gvfs | via the Windows service “WebClient” |
| Network: SFTP | via gvfs | via SSHFS-Win (free, install with WinFsp) |
| Network: FTP, FTPS, NFS | via gvfs | not available (Windows cannot mount them itself) |
| Network: SSH (terminal) | `ssh` in the external terminal | Windows OpenSSH client in Windows Terminal or `cmd` |
| Passwords | GNOME Keyring / KWallet | Windows Credential Manager |
| Properties | permissions like `chmod` | “Read-only” attribute |
| Archives 7z/RAR/ISO | package `p7zip-full` | install 7-Zip (found under `C:\Program Files\7-Zip`) |
| Starting programs (double-click) | ELF files and scripts (with confirmation) | handled by Windows (`.exe`, `.bat` …) |
| Java archives (double-click) | asks: `java -jar` or archive | same, with `javaw` |
| External terminal (F9) | konsole, gnome-terminal … | Windows Terminal, otherwise `cmd` |
| Hidden files | dot at the start | “hidden” attribute; dot files configurable |
| Compare marked | `diff -u` (configurable) | built-in comparison, or enter e.g. WinMerge |

**Example: Synology on Windows.** *Network → Connections … → New*, type *SMB*, server `diskstation`, share
`home` (or leave it empty and *Fetch shares …*), user `<user>`, save the password in the keyring →
address `\\diskstation\home`. The pane then shows the UNC path; it can be copied into Explorer with
Ctrl+Shift+C.

- **Without a user**, Windows logs in with your own account (fits if the same user with the same password
  exists on the NAS).
- **“There is already a connection with different credentials”**: Windows allows only one login per
  server. Disconnect the other connection first, e.g. in Explorer or with
  `net use \\diskstation\home /delete`.
- **Shares without a connection**: SMB paths can also be typed directly into the path bar, e.g.
  `\\diskstation\photo` – then with the login of the Windows account.
- **WebDAV (e.g. Nextcloud)**: type *WebDAV over HTTPS*, server `cloud.example.com`, path
  `remote.php/dav/files/USER` → address `\\cloud.example.com@SSL\DavWWWRoot\remote.php\dav\files\USER`.
  The service “WebClient” must be running; by default Windows limits WebDAV files to 50 MB.
- **SFTP to a web server** works via the free [SSHFS-Win](https://github.com/winfsp/sshfs-win), which
  mounts SFTP servers like a network drive. It needs [WinFsp](https://winfsp.dev/rel/); both can also be
  installed in the command prompt:

  ```
  winget install -e --id WinFsp.WinFsp
  winget install -e --id SSHFS-Win.SSHFS-Win
  ```

  Then as on Linux: type *SFTP*, server `<server>`, port `2222`, user `<user>`, path e.g. `htdocs`
  → address `\\sshfs.r\<user>@<server>!2222\htdocs`. The path starts at the root `/` of the server
  (`sshfs.r`), as on Linux; a user is required. Connecting works as with SMB, without a drive letter, and
  the password optionally goes into the Windows Credential Manager. If SSHFS-Win is not installed, the
  file manager says where to get it when connecting.
- **Archives**: file names with characters not allowed on Windows (`: ? * " < > |`) are written with `_`
  when extracting.

## Keyboard shortcuts

| Key | Function |
|---|---|
| Tab | switch between the file panes |
| Enter / double-click | open (enter folder, archive in the archive window, otherwise file with the default program) |
| Backspace, Alt+↑ | parent folder |
| Alt+← / Alt+→ | back / forward |
| Alt+Home | home folder |
| Ctrl+L, click after the path | edit path |
| Click on a part of the path | go to that folder |
| Ctrl+F1 / F2 / F3 / F4 | display Details / Long / Brief / Tiles |
| Ctrl+H | hidden files on/off |
| F5 / F6 | copy / move to the other pane |
| Ctrl+C / Ctrl+X / Ctrl+V | clipboard |
| F2 (also Shift+F2) | rename; if several are marked, all together (*Rename marked*) |
| Alt+Enter | properties |
| Alt+P (Alt+F5) | create archive from the selection |
| Alt+E (Alt+F9) | extract archive |
| F3 | internal viewer |
| F4 | edit (editor configurable, otherwise system default) |
| F7 | new folder |
| Del, F8 / Alt+Del | trash / delete permanently |
| Ctrl+Shift+N / C / P | copy name / name with path / path |
| Ctrl+D | favorites menu (1…9 there), folder pairs below (a, b, c … there) |
| Ctrl+1…9 | open favorites directly |
| F9 | external terminal |
| Shift+F9, Shift+click on *F9 Terminal* | terminal with Claude Code (`claude`, configurable) |
| Ctrl+F9 | web server in the current folder (`python3 -m http.server`, configurable) |
| F12 | shell pane on/off (if enabled in the settings) |
| Ctrl+Shift+A | clear all marks |
| Ctrl+Shift+D | duplicate marked entries |
| Ctrl+Z | edit description |
| Ctrl+Shift+O | output pane on/off |
| Ctrl+B | tree view on/off |
| Alt+F7 | find files |
| Ctrl+F | favorites bar on/off |
| Ctrl+U | swap panes |
| Ctrl+Shift+L | file lists stacked / side by side |
| Ctrl+Shift+F | folder pair menu (1…9 there) |
| Ctrl+= | same folder in the other pane |
| Ctrl+R | refresh |
| Ctrl+, | settings |

## Notes

- **Shell pane:** every command runs via the system shell (`$SHELL -c …` or `cmd /c …`). Normal commands
  work well. Interactive full-screen programs (vim, top, less …) need a real terminal, that is what F9 is
  for. While a command is running, input goes to its standard input. Ctrl+C or “Stop” aborts it.
- **External terminal:** found automatically (Windows Terminal/cmd, on Linux e.g. konsole,
  gnome-terminal, xfce4-terminal, xterm). Under *Options → Settings → Programs* a custom command can be
  entered, e.g. `konsole --workdir {path}`. For Shift+F9, `{cmd}` inserts the command that should run in
  the terminal, e.g. `konsole --workdir {path} -e {cmd}` (with F9 it is the normal shell). If `{cmd}` is
  missing, Shift+F9 appends the right switch itself (`-e`, `-x` or `--`, depending on the terminal). On
  Linux the command runs in an interactive shell (`$SHELL -ic …`), so that PATH additions from
  `~/.bashrc` like `~/.local/bin` apply.
- **Environment of started programs:** at start, the executable (PyInstaller) sets `_PYI_*` variables
  for itself and, on Linux, `LD_LIBRARY_PATH` to its program folder (`/tmp/_MEI…`). MHSFileManager
  removes them right away or restores `LD_LIBRARY_PATH` to what it was, so that terminal, shell pane,
  “Open with” etc. do not inherit any of it. Otherwise other programs would load libraries from the
  package, and an MHSFileManager started in such a terminal would abort after the old instance ended with
  `Failed to load Python shared library '/tmp/_MEI…/libpython3.10.so.1.0'`. A terminal opened by an older
  version still has the variables. There this helps:

  ```bash
  env | grep -E '^_PYI|^LD_LIBRARY_PATH'      # check
  unset ${!_PYI_*} LD_LIBRARY_PATH            # remove (bash)
  ```

- **Commands for “Open with” and the editor:** the placeholder for the file is `{file}`. If it is
  missing, the file path is appended. Example: `kate {file}` or
  `"C:\Program Files\Notepad++\notepad++.exe"`.
- **Linking on Windows:** symbolic links need administrator rights or developer mode there. For folders
  a junction is created instead.
- **Viewer:** for text files at most 32 MB are loaded, in the hex view at most the first 2 MB.
- **Very large folders** (tested with 50,000 files): reading including sorting takes about 3 seconds (a
  folder with 2000 files a good 0.1 seconds). The purely lexical sorting compares in Python; Qt's own,
  faster sorting evaluates numbers (`Image2` before `Image10`) and cannot be switched. Moving the cursor
  and *Select all* work without delay. Copying or deleting all 50,000 files took about 7 or 4 seconds
  before the change. The view may stall briefly while the many changed rows are sorted in. On network
  drives reading is considerably slower, because every entry is queried over the network.
- **Translations:** the texts in the source code are German and wrapped in `_()` or `ngettext()`;
  `mhsfm/lang_en.py` maps them to the English ones. `python ci/i18n_check.py` checks that every text is
  translated and the placeholders (`{name}`) match; `--missing` prints the missing ones as a template.
  The GitHub build runs the check on every run.
- **Settings** (favorites, window size, folders, appearance, language) are saved via `QSettings`, on
  Linux in `~/.config/MHSFileManager/`, on Windows in the registry.

## Known problem: PySide6 6.12.0

PySide6 **6.12.0** has a bug that leads to crashes (`free(): invalid pointer`): if a Python signal is
emitted while `QFileSystemModel` reports changes in the displayed folder, memory gets corrupted. Versions
6.9, 6.10 and 6.11 are not affected. `requirements.txt` therefore restricts PySide6 to `<6.12`. If you
already have 6.12 installed:

```bash
pip uninstall -y PySide6 PySide6_Addons PySide6_Essentials shiboken6
pip install -r requirements.txt
```

## License

MHSFileManager is free software under the **MIT License** (see [LICENSE](LICENSE)): anyone may use, copy,
modify, distribute and sell the program and the source code, also in their own (closed) programs. The
only condition: the copyright and license notice stays with it. There is no warranty.

Software used:

| Part | License | Note |
|---|---|---|
| Qt and Qt for Python (PySide6, Shiboken6) | LGPL-3.0 | used unmodified; see [licenses/QT-NOTICE.txt](licenses/QT-NOTICE.txt) |
| Python | PSF License | included in the executable |
| keyring and dependencies | MIT / BSD / Apache-2.0 | |
| PyInstaller (only for building) | GPL-2.0+ with exception | the exception allows distributing built programs |
| 7-Zip, gio, xdg-mime | their own | only called, not included |

Qt is under the LGPL-3.0. Anyone distributing an executable must therefore include the license notice
and make it possible to replace Qt. Both are fulfilled:

- **Notice:** the executable contains all license texts. They can be seen under *Help → Licenses*
  (tabs: MHSFileManager, Qt/PySide6 with LGPL-3.0, GPL-3.0, other libraries), plus *Help → About Qt*.
  `build.py` also puts them as files into `dist/licenses/`; the GitHub build attaches them to the
  artifact and the release.
- **Replacing Qt:** the source code is completely public. You can start directly from source with any
  PySide6 (`python main.py`) or rebuild (`python build.py`). With `python build.py --dir` the Qt libraries
  are separate files in the program folder.

If you distribute an executable you built yourself, just include `dist/licenses/` (or refer to
*Help → Licenses*).

## Project structure

```
main.py              start script
build.py             builds the executable (PyInstaller)
ci/smoke_test.py     functional test for CI (window, archives, keyring, Windows network)
ci/i18n_check.py     checks the translations: complete, same placeholders (--missing: template for missing ones)
.github/workflows/windows-build.yml  builds and tests the Windows installer and ZIP on GitHub
packaging/windows/MHSFileManager.iss  Inno Setup script for the Windows installer
mhsfm/app.py         main window, menus, actions, favorites
mhsfm/panel.py       file pane, path bar, folder tree, drag & drop
mhsfm/fileops.py     copy/move/delete in the background, external terminal
mhsfm/conflict.py    question for an existing destination (preview, replace/keep/skip)
mhsfm/shell.py       embedded shell pane
mhsfm/viewer.py      internal viewer (text/hex/image)
mhsfm/openwith.py    open with: rules, desktop applications, starting commands
mhsfm/openwindows.py find an already opened file and switch to its window (X11)
mhsfm/licenses.py    license texts: own, Qt notice, bundled libraries (from the package data)
mhsfm/license_dialog.py  Help → Licenses
LICENSE              MIT License
licenses/            Qt notice (QT-NOTICE.txt), LGPL-3.0, GPL-3.0
mhsfm/filetype.py    file type from the contents, warning for a mismatching extension
mhsfm/descriptions.py  descriptions: file attribute/NTFS data stream, descript.ion
mhsfm/desktop_entry.py  start menu entry (Linux .desktop, Windows .lnk), default file manager
mhsfm/multirename.py rename marked: dialog, building names, renaming in two steps
mhsfm/output.py      output pane: output of started programs and network connections
mhsfm/update.py      find, download, verify and install a new version
mhsfm/update_ui.py   updating: notice, progress, restart
mhsfm/history.py     history
mhsfm/properties.py  properties dialog with permissions
mhsfm/remote.py      network connections: Linux via gio/gvfs, chooses remote_win on Windows
mhsfm/remote_win.py  network connections on Windows (WNetAddConnection2, NetShareEnum)
mhsfm/connections.py dialog for network connections
mhsfm/mounts.py      unmounting file systems (fusermount, udisksctl, umount), locking system file systems
mhsfm/unmount_ui.py  “busy” window: show processes, terminate them, unmount again
mhsfm/archive.py     archives: list, extract, create, modify (zipfile/tarfile, 7z)
mhsfm/archive_ui.py  archive window, extract/create dialogs, background run with progress
mhsfm/qtutil.py      run_modal(): delete modal dialogs/menus after use
mhsfm/childenv.py    clean up the environment of started programs (PyInstaller variables)
mhsfm/icon.py        program icon (drawn at runtime)
mhsfm/settings_dialog.py  settings dialog
mhsfm/theme.py       appearance (System / FlatLaf Light / FlatLaf Dark)
mhsfm/i18n.py        user interface language: _() and ngettext(), choice from setting or MHSFM_LANG
mhsfm/lang_en.py     English texts (key: the German text in the source code)
```
