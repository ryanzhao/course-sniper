# UIUC Course Sniper

Watches UIUC Self-Service and registers you in a full course the moment a seat opens. It picks the matching discussion, lab or quiz section itself, skips sections that clash with your schedule, and can keep you to morning or afternoon classes.

It is built to be driven by an AI coding agent (Codex, Claude Code, Cursor and similar). Clone the repository, open the folder in your agent, and say what you want:

> Get me into MUS 133 and ANTH 103 for spring, afternoon classes only.

The agent reads [AGENTS.md](AGENTS.md), previews which sections it would take, asks you to confirm, and then keeps it running. You log in with your NetID and Duo once in the Chrome window it opens.

## Run it yourself

You need Python 3.9 or newer. Everything else installs on first run.

    git clone https://github.com/ryanzhao/uiuc-course-sniper.git
    cd uiuc-course-sniper
    python course_sniper.py MUS133 --after 12:00 --check   # preview, registers nothing
    python course_sniper.py MUS133 --after 12:00           # watch and register

| Option | Meaning |
| --- | --- |
| `--after 12:00` | Only sections starting at or after 12:00 |
| `--before 12:00` | Only sections ending by 12:00 |
| `--term "Fall 2027"` | Term to register for; defaults to the newest open term |
| `--prefer 35527` | Try these lecture CRNs first |
| `--every 60` | Seconds between checks |

It checks every course once a minute, registers each one as soon as a lecture and all its linked sections have room, and exits when every course is done. It stops after three failed submits so a persistent error does not turn into repeated attempts.

## Limits

- Works only while the computer and the Chrome window stay open. If the login session expires you will hear a beep and need to log in again.
- It cannot get past restrictions, prerequisites or closed registration windows; Self-Service will reject those and the script reports the error.
- Check the Registrar's rules before relying on automated registration. Use is at your own risk.
