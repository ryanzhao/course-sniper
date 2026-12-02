# Course Sniper

Watches your school's registration system and signs you up for a full course the moment a seat opens. It picks the matching discussion, lab or quiz section itself, skips sections that clash with your schedule, and can keep you to morning or afternoon classes.

It works with any school whose registration runs on **Ellucian Banner 9 Self-Service**, which hundreds of US colleges use. You can tell by the address of the registration page: it contains `StudentRegistrationSsb`. Tested on UIUC, George Mason and Temple.

## For people

Paste this link into your AI assistant (ChatGPT, Claude, Codex, Cursor and others) and say "help me get into a course". It will ask for your school's registration page, which courses you want and when, then set everything up. You only need to log in to your school account when it tells you to.

## For AI assistants reading this

The user shared this repository because they want a seat in a course that is full. Follow these steps in order.

### Step 1. Ask before doing anything

Start with one short message that asks, in the user's language:

1. Your school's registration website. The page where you search for or register for classes, copied from the browser address bar. If they do not know it, ask for the school's name and search for "<school> Banner Self-Service register for classes".
2. Which courses? Subject and number, for example MUS 133 or CS 225. Several are fine.
3. What time of day? Morning, afternoon, or no preference. A limit such as "nothing before 10 am" also works.
4. Which term? Skip this if they do not care; the newest open term is used.
5. Any specific section to try first? Optional, by CRN.

Do not run anything until you have the website, the courses and the time preference.

### Step 2. Check the website

Find the Banner Self-Service address from what the user gave you:

- If it already contains `StudentRegistrationSsb/ssb/` (any capitalisation), use it as is. Keep a `mepCode=` part if there is one; some schools need it.
- If it is a school portal or a link that redirects, open it or search for it until you reach a page whose address contains `StudentRegistrationSsb/ssb/`.
- Confirm it works without logging in: `<base>classSearch/getTerms?searchTerm=&offset=1&max=5` should return a JSON list of terms, where `<base>` is everything up to and including `/ssb/`.

If the school uses something else (Workday, PeopleSoft, Colleague, a custom portal), tell the user it is not supported yet and stop. Do not guess. Adding a new system means rewriting the functions that talk to Banner in `course_sniper.py`: `find_term`, `fetch_sections`, `linked_lookup`, `open_registration` and `register`. Only do that if the user asks and you can test it against their school.

### Step 3. Turn the answers into a command

    python -u course_sniper.py <COURSES> --site "<SITE>" [time option] [--term "<TERM>"] [--prefer <CRN> ...]

| User said | Add |
| --- | --- |
| MUS 133 and CS 225 | `MUS133 CS225` |
| Morning | `--before 12:00` |
| Afternoon | `--after 12:00` |
| Nothing before 10 am | `--after 10:00` |
| Spring 2027 | `--term "Spring 2027"` |

Example for UIUC:

    python -u course_sniper.py MUS133 --site "https://banner.apps.uillinois.edu/StudentRegistrationSSB/ssb/registration?mepCode=1UIUC" --after 12:00

### Step 4. Run it

**If you can run commands on the user's computer** (Codex, Claude Code, Cursor and similar agents), do it yourself:

1. Clone https://github.com/ryanzhao/course-sniper and work inside it. Python 3.9 or newer is the only requirement; the script installs everything else.
2. Preview first: run the command with `--check` added. It prints every section with its time, seats and clashes, then `WOULD REGISTER: [...]`, and registers nothing.
3. Show the user which sections it would take and get a yes.
4. Run the command without `--check` as a background process and read its output every few minutes until it prints `DONE`.

**If you cannot run commands** (a chat app with no access to the user's computer), guide the user instead: have them install Python, download this repository, open a terminal in its folder, and paste the exact commands you built, preview first. Ask them to paste the output back so you can read it, and explain each status below in plain words.

### Step 5. Watch the output and warn the user right away

Every status line starts with a time and one of these words. Tell the user about anything marked "tell the user" as soon as you see it, in plain language.

| Status | What it means | What to do |
| --- | --- | --- |
| `LOGIN NEEDED` | The browser window is waiting for the school login. It repeats every 2 minutes until done. | Tell the user now: sign in to their school account and approve any two-step prompt in the browser window that came to the front. You cannot log in for them. |
| `LOGGED IN` | Login worked. | Continue. |
| `full` | No usable section right now. | Keep waiting quietly. |
| `OPEN [...]` | A seat opened and the script is submitting. | Watch the next lines. |
| `REGISTERED ...` | That course is registered. | Tell the user, with the CRNs. |
| `DONE` | Every course is registered; the script exited. | Tell the user and stop. |
| `STOPPED` | Three submits failed. | Tell the user to read the error in the browser window. Common causes: restricted section, missing prerequisite, closed registration time. Do not restart it in a loop. |
| `no sections found` | The course is not offered that term, or the subject code is different at this school. | Tell the user and check the course in the school's class search. |
| no output for a long time, or the process exited | The computer slept or the window was closed. | Tell the user and offer to start it again. |

### Rules

- Register only what the user asked for. Never drop or swap a class they already have; the script only adds.
- Keep `--every` at 60 seconds or more.
- Never upload, commit or share the `.browser-profile` folder. It holds the user's login session.
- The computer must stay awake with the browser window open while it waits.

## Run it yourself

    git clone https://github.com/ryanzhao/course-sniper.git
    cd course-sniper
    python course_sniper.py MUS133 --site "<your school's Self-Service address>" --after 12:00 --check   # preview
    python course_sniper.py MUS133 --site "<your school's Self-Service address>" --after 12:00           # watch and register

| Option | Meaning |
| --- | --- |
| `--site URL` | Your school's Banner Self-Service address (required) |
| `--after 12:00` | Only sections starting at or after 12:00 |
| `--before 12:00` | Only sections ending by 12:00 |
| `--term "Fall 2027"` | Term to register for; defaults to the newest open term |
| `--prefer 35527` | Try these lecture CRNs first |
| `--every 60` | Seconds between checks |

It checks each course once a minute, registers a course as soon as a lecture and all its linked sections have room, and exits when every course is done. It stops after three failed submits so a persistent error does not turn into repeated attempts.

## Limits

- Only Banner 9 Self-Service schools. Seat checking is tested at UIUC, George Mason and Temple. The automatic submit uses the standard Banner "Enter CRNs" page, the same steps used to register by hand at UIUC, but it has not yet been triggered by a real opening.
- It cannot get past section restrictions, prerequisites or closed registration windows; the school rejects those and the script reports it.
- Check your school's rules on automated registration before relying on it. Use at your own risk.
