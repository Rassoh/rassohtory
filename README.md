# Aegis Quant

A learning game about Python, trading and finance, in that order. You read or
watch, answer a few questions, write Python in the built-in editor, then put your
code to work on a made-up trading desk.

## Play

The game opens in its own window, with its own icon. It uses Python 3.11 to 3.15 and
sets itself up the first time. No Terminal needed.

- **On a Mac**, double-click **Aegis Quant** in this folder.
- **On Windows**, double-click **Aegis Quant for Windows**. [Set up and update on
  Windows](docs/WINDOWS.md) has every step.

Good to know:

- To keep it in the Dock or the taskbar, right-click its icon there while it's open and
  choose Options > Keep in Dock, or Pin to taskbar. Don't move the app out of this folder.
- Closing the window stops everything. Your code is saved as you type.
- After an update, close the window and open the app again. If it needs something new
  installed, that first open takes about a minute.
- Cmd (Ctrl on Windows) with + and - changes the size of everything. With 0 it goes back.
- If macOS says it can't check the app, open System Settings > Privacy & Security,
  scroll down and choose Open Anyway. You only do this once.
- Everything works offline except the video and web links.

## How it works

There are two tabs. **Training** is where you learn. The **Desk** is where the code
you wrote trades.

1. Training shows a map of topics. Finishing one opens the ones that build on it. If
   you already know a topic, say so on the map and move on.
2. Each topic goes from reading and videos to quizzes, then warm-ups, then easier
   and harder problems.
3. In a problem, **Run tests** tries the samples and **Submit** runs every test.
   Type a dot after a name, such as `queue.`, to see what you can call on it. The
   arrow keys choose, Tab or Return puts it in, and Escape closes the list. Control and
   Space together list names anywhere else.
4. Problems marked **Powers the Desk** put your code on the trading desk. Until then
   you can watch the market, or write your own strategy there.
5. Passing a problem opens its **Solutions** and all its hints, free, for the rest of
   that day. Each solution has the idea, the steps, the code and its time and space
   cost, beside your own passing code.
6. On a later day the problem starts blank again. Pass it again to reopen everything,
   and for bonus XP the first time. Or pay a little XP to peek, which
   gives up that bonus for the day. Your old code, XP,
   credits and Desk upgrades stay as they were. A new day starts at 4 am.

Training is split into skill trees, each leading to a role. Pick a tree at the top of
the map to see its topics.

**Your path** is a recommended order through the trees, such as AI engineer. It shows
what comes next, and Training opens there. **Change path** switches to another one
without losing anything, and you can still open any topic on the map yourself.

### Mastery and reviews

- The game records whether you solved a problem alone, with hints, or after peeking at
  its solution. Reading solutions after you pass is free and counts for nothing.
- Solving a problem alone on two different days makes it **Mastered**. Using a hint on
  a later try takes that back until you've done it alone on two more days.
- Each solved problem comes back after 1, 3, 7, 14 and then 30 days, counted from the
  last review. **Due today** on the Training page lists them. You can replay any
  problem at any time, but an early replay doesn't move its review.
- After a peek, you also need to solve a **variation** without help, which is a new
  problem on the same idea.
- **Know this already?** on a topic lists the problems that prove it. Solve them
  without hints and the whole topic is done.

The first visit to the Desk starts a two-minute walkthrough that follows one trade.
**How this works** at the top of the Desk plays it again.

### XP, hints and credits

| Action | XP |
| --- | --- |
| Reading or videos | +10 |
| Quiz question, first try | +10 |
| Quiz question, later try | +4 |
| Warm-up, easy, medium, hard problem | +25, +50, +90, +140 |
| Speed trial | half the problem's XP again |
| Solving again from blank on a later day, first time only | half the problem's XP again |
| Hints on one problem, before you pass | −5, −10, −15 |
| Peeking on a later day: warm-up, easy, medium, hard | −5, −10, −18, −28 |
| Showing a quiz answer | −5 |

XP sets your rank and never goes below zero. Each XP earned also pays one credit.
Hints don't touch credits, and buying upgrades doesn't touch XP.

### Desk upgrades

Some upgrades are code you write in Training. They show as coming soon until their
problem is ready.

| You write | On the Desk |
| --- | --- |
| Fee calculator | Takes the exchange's fee off every trade. You can switch it off |
| Duplicate filter | Two price feeds at once, which opens CQX, a busy stock |
| Order limiter | On CQX, sends orders as soon as the exchange's limit allows |
| Gap scanner | Opens the page Two exchanges, where you buy on one and sell on the other |

There are more, such as an order plan and an option pricer. **Upgrades** on the Desk lists them all.

You buy the others with credits. The first two are:

| Upgrade | Learn first | Benefit | Opens |
| --- | --- | --- | --- |
| BRZ market licence, 100 | Pass Moving average of a live price | A second stock | Bids, asks and the spread |
| Server rack, 200 | Finish Sliding windows | Orders arrive 1 ms sooner | NumPy and pandas |

Orders take 2 ms to reach the exchange plus 3 ms while your code is slow. Passing a
speed trial removes the 3 ms. The rack only shortens the trip, so faster code still
matters most.

### What opens on the Desk, and when

| Page or panel | Opens |
| --- | --- |
| Results, and your best and worst trips on Trade | After your first real day |
| Side deals: short money puzzles that pay credits | After your first real day, one by one as you finish topics |
| Rounds: your code against other firms | After three real days |
| Which window is best? | After five real days |
| Two exchanges | When your gap scanner passes its tests |
| Which broker is behind each trade | When you buy Trades with names in Upgrades |
| Quotes, Clients and Options | When you buy them in Upgrades |

## Your work

Your code saves as you type. Every version you run is kept, and none is ever
overwritten:

    player/game/code/<topic>/<problem>/    draft.py, 0001.py, 0002.py and so on
    player/game/progress.json              finished steps and quiz answers

To back up your work, copy the `player` folder. It stays on your own computer: updates
never touch it, and it's never uploaded. If there's a `player/mission_01.py`, it belongs
to the first version of Crossed wires, which is now a topic in Training.

**Spoiler warning:** `aegis/accounting.py` is close to the answer for Crossed wires.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| Nothing opens | Open it once more: it then uses your browser instead. `logs/app.log` says what went wrong, so send that file to whoever looks after your copy |
| It opened in the browser | Its own window couldn't open. Close it and open the app again to retry |
| "Aegis Quant has stopped running" | Open the app again. Your typing is kept |
| "Your code ran out of time" | Look for a loop that never ends |

## For developers

    source .venv/bin/activate            on Windows: .venv\Scripts\activate
    python -m aegis --port 8777          run the server by hand
    python -m pytest -q -m "not exercise"    test the game
    python -m aegis.content              check the lesson files

| Path | Contents |
| --- | --- |
| `content/` | Lessons, quizzes and problems, described in `docs/LESSON_FORMAT.md` |
| `aegis/game.py`, `game_web.py`, `journal.py` | Rules, routes and saving |
| `aegis/judge.py`, `_judge_worker.py` | Runs your code against tests |
| `aegis/suggest.py`, `calls.py`, `static/js/suggest.js` | Suggestions in the code editor |
| `aegis/desk.py` | The market, the house rule and how orders fill |
| `aegis/launch.py`, `Aegis Quant.app`, `Aegis Quant for Windows.bat` | Opens the game without Terminal |
| `aegis/clock.py` | Stops code that runs too long, on a Mac and on Windows |
| `aegis/window.py`, `static/js/window.js` | The game's own window |
| `static/vendor/codemirror/` | The code editor, CodeMirror 5, MIT licence |
| `static/fonts/` | Geist and Geist Mono, SIL Open Font Licence |

The code runner stops endless loops, but it is not a security sandbox. Only run
code you wrote or trust.
