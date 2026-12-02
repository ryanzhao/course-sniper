# Instructions for AI agents

This repository registers a University of Illinois Urbana-Champaign student into full courses as seats open.
Use it when the user asks you to get them into a UIUC course, watch for a seat, or "grab" a class.

## 1. Collect the request

You need three things. Ask only for what the user did not say.

- **Courses**: subject and number, such as MUS 133 or CS 225. Several courses are fine.
- **Time of day**: morning, afternoon or no preference.
  Morning becomes `--before 12:00`; afternoon becomes `--after 12:00`. A specific limit such as "nothing before 10" becomes `--after 10:00`.
- **Term**, only if they name one. Otherwise the script uses the newest term open in Self-Service.

## 2. Set up (first run on a new computer)

The only requirement is Python 3.9 or newer. Check with `python --version` (or `python3` on macOS and Linux) and install it from python.org if missing.
The script installs Playwright and, if Google Chrome is missing, a Chromium browser by itself on first run.

## 3. Preview without registering

Run from this folder, with unbuffered output so you can read it while it runs:

    python -u course_sniper.py MUS133 --after 12:00 --check

A Chrome window opens. Tell the user to log in with their NetID and approve Duo in that window; you cannot do it for them.
When login finishes the script prints every section with its time, seats and clashes, then `WOULD REGISTER: [...]` and exits.
Show the user the CRNs it would register and their times, and confirm they want those sections registered automatically.

## 4. Watch and register

    python -u course_sniper.py MUS133 --after 12:00

Run it as a long-lived background process and check its output every few minutes. Do not kill it while it waits.

| Output | Meaning and what to do |
| --- | --- |
| `full` | No usable lecture and linked-section combination. Keep waiting. |
| `OPEN [...]` | A combination opened; the script is submitting it. |
| `REGISTERED ...` | Done for that course. Tell the user right away. |
| `DONE` | Every course is registered and the script exited. Report the CRNs. |
| `Waiting for the registration page` | The session expired. Ask the user to log in again in the Chrome window. |
| `STOPPED` | Three submits failed. Read the error in the browser and tell the user; do not restart it in a loop. |

## Rules

- Register only the courses the user asked for. Never drop or swap a class the user already holds.
- The script skips sections that clash with the user's current schedule, so freeing time means the user drops something themselves.
- Keep `--every` at 60 seconds or more so the school's system is not flooded.
- Never commit or share the `.browser-profile` folder; it contains the user's login session.
- Restricted sections, missing prerequisites and closed time tickets cause registration errors the script cannot fix.
  Report the error text and point the user to the department or their advisor.
