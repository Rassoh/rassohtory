# Aegis Quant on Windows

You need Windows 10 or 11, about 1 GB of free space, and roughly ten minutes the first
time.

## Set up, once

1. **Install Python** from [python.org/downloads](https://www.python.org/downloads/).
   Open the file you downloaded and choose Install. Any version from 3.11 to 3.15 works.
2. **Install GitHub Desktop** from [desktop.github.com](https://desktop.github.com/). It
   asks you to sign in to GitHub, but you can skip that.
3. **Download the game.** In GitHub Desktop choose File > Clone repository, open the URL
   tab and paste `https://github.com/Rassoh/rassohtory`. Keep the Local path outside
   OneDrive, for example `C:\Games\rassohtory`, because OneDrive slows the game down.
   Then press Clone.
4. **Open it.** In GitHub Desktop choose Repository > Show in Explorer, then double-click
   **Aegis Quant for Windows**. The first time, a black window installs what the game
   needs. That takes a few minutes, then it closes and the game opens.

To open it faster next time, right-click the game's icon in the taskbar while it's open
and choose Pin to taskbar.

## Update

1. Close the game.
2. In GitHub Desktop press **Fetch origin**. If there's something new, the button changes
   to **Pull origin**: press it again.
3. Open the game as usual. If the update needs something new installed, the black window
   comes back for a minute.

Your code, XP and progress are in the `player` folder on your own PC. Updates never touch
that folder, and GitHub never gets a copy. To back it up, copy the folder somewhere safe.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "Aegis Quant needs Python" | Do step 1, then open the game again |
| "Windows protected your PC" | Choose More info, then Run anyway. It appears when the folder came from a zip file |
| "Setup didn't finish" | Check your internet connection, then open the game again |
| Nothing opens | Open it once more: it then uses Microsoft Edge instead of its own window |
| Pull origin complains about changed files | You changed one of the game's own files. In GitHub Desktop, right-click it under Changes, choose Discard changes, and pull again |
| Anything else | Send `logs\app.log` from the game's folder to whoever gave you the game |
