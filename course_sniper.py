"""Course Sniper: watch registration and sign up as soon as a lecture and every section linked to it have room.

Works with any school whose registration runs on Ellucian Banner 9 Self-Service
(the address contains "StudentRegistrationSsb"). Pass that address with --site.

  python course_sniper.py MUS133 --site URL --check        log in, show seats and what it would register, then exit
  python course_sniper.py MUS133 --site URL --after 12:00  watch, register each course when a seat opens, then exit

Options:
  --site URL               your school's Banner Self-Service address, for example
                           https://banner.apps.uillinois.edu/StudentRegistrationSSB/ssb/registration?mepCode=1UIUC
  --term "Spring 2027"     term to register for; defaults to the newest term open in Self-Service
  --after 12:00            only use sections that start at or after this time (afternoon classes)
  --before 12:00           only use sections that end by this time (morning classes)
  --prefer CRN [CRN ...]   try these lectures first, in this order
  --every 60               seconds between checks

The script picks discussion, lab or quiz sections itself from Banner's linked-section data and skips sections
that clash with classes you are already registered in. Log in once in the Chrome window it opens.
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "playwright"], check=True)
    from playwright.sync_api import sync_playwright

BASE = ""  # set from --site, ends in /ssb/
INSTITUTION = None  # Banner "mepCode", needed by schools that host several campuses on one server
# Stop after a few failed submits so a persistent error never turns into repeated registration attempts.
MAX_SUBMITS = 3
PROFILE = Path(__file__).parent / ".browser-profile"  # holds the login session; never share or commit it


def beep(freq, ms):
    if sys.platform == "win32":
        import winsound
        winsound.Beep(freq, ms)
    else:
        print("\a", end="", flush=True)


def say(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[2:])


def meeting_window(section):
    times = [m["meetingTime"] for m in section.get("meetingsFaculty") or [] if m["meetingTime"]["beginTime"]]
    if not times:
        return None
    return min(minutes(t["beginTime"]) for t in times), max(minutes(t["endTime"]) for t in times)


def usable(section, after, before):
    window = meeting_window(section)
    in_hours = window is None or ((after is None or window[0] >= after) and (before is None or window[1] <= before))
    return section["seatsAvailable"] > 0 and not section["status"]["timeConflict"] and in_hours


def pick(sections, linked, prefer, after, before):
    """Return the CRNs to register together, or None.

    linked(crn) returns Banner's groups of sections that must be added with that lecture.
    """
    # shortcut: treats credit-bearing or unlinked sections as lectures; a variable-credit lecture listed with 0 credit is skipped, check --check output for such courses
    lectures = [s for s in sections if s["creditHours"] or not s["isSectionLinked"]]
    lectures.sort(key=lambda s: prefer.index(s["courseReferenceNumber"]) if s["courseReferenceNumber"] in prefer else len(prefer))
    for lecture in lectures:
        if not usable(lecture, after, before):
            continue
        crn = lecture["courseReferenceNumber"]
        if not lecture["isSectionLinked"]:
            return [crn]
        for group in linked(crn):
            if all(usable(s, after, before) for s in group):
                return [crn] + [s["courseReferenceNumber"] for s in group]
    return None


def find_term(request, name):
    terms = request.get(BASE + "classSearch/getTerms", params={"searchTerm": "", "offset": "1", "max": "30"}).json()
    if not name:
        open_terms = [t for t in terms if "view only" not in t["description"].lower()] or terms
        return open_terms[0]["code"], open_terms[0]["description"]
    for term in terms:
        if term["code"] == name or name.lower() in term["description"].lower():
            return term["code"], term["description"]
    sys.exit(f"No term matches {name!r}. Open terms: " + "; ".join(t["description"] for t in terms[:6]))


def fetch_sections(request, term, subject, number):
    """Return the section list, or None when the session has expired or the course is not offered."""
    request.post(BASE + "classSearch/resetDataForm")  # Banner repeats the previous search without this
    response = request.get(BASE + "searchResults/searchResults", params={
        "txt_subject": subject, "txt_courseNumber": number, "txt_term": term,
        "pageOffset": "0", "pageMaxSize": "200",
    })
    try:
        return response.json().get("data")
    except Exception:
        return None


def linked_lookup(request, term):
    def linked(crn):
        response = request.get(BASE + "searchResults/fetchLinkedSections", params={"term": term, "courseReferenceNumber": crn})
        return response.json().get("linkedData") or []
    return linked


def open_registration(page, term=None):
    """Wait for login, then make sure Self-Service is on the given term (or leave it on the term picker if term is None)."""
    if INSTITUTION:
        page.goto(BASE + f"registration?mepCode={INSTITUTION}")
    page.goto(BASE + "term/termSelection?mode=registration")
    ready = "#enterCRNs-tab, #term-go"
    try:
        page.wait_for_selector(ready, timeout=15000)
    except Exception:
        while True:
            page.bring_to_front()
            beep(800, 500)
            say("LOGIN NEEDED: sign in to your school account (and approve any two-step prompt) in the browser window that just came to the front.")
            try:
                page.wait_for_selector(ready, timeout=120000)
                break
            except Exception:
                continue
        say("LOGGED IN")
    if term and page.locator("#term-go").count():
        page.context.request.post(BASE + "term/search?mode=registration", form={"term": term})
        page.goto(BASE + "classRegistration/classRegistration")
        page.wait_for_selector("#enterCRNs-tab")


def register(page, crns):
    """Submit the CRNs through the Enter CRNs tab; return True when every one shows Registered."""
    page.goto(BASE + "classRegistration/classRegistration")
    page.click("#enterCRNs-tab")
    for i, crn in enumerate(crns, start=1):
        if i > 1:
            page.click("#addAnotherCRN")
        page.fill(f"#txt_crn{i}", crn)
    page.click("#addCRNbutton")
    page.wait_for_timeout(4000)
    page.click("#saveButton")
    page.wait_for_timeout(8000)
    # shortcut: reads CRN and Status by column position (4th and 6th), switch to header lookup if the Summary columns are rearranged
    rows = page.locator("#summaryBody tbody tr").evaluate_all(
        "trs => trs.map(tr => Array.from(tr.querySelectorAll('td')).map(td => (td.getAttribute('title') || td.innerText).trim()))")
    status = {row[3]: row[5] for row in rows if len(row) > 5}
    for crn in crns:
        say(f"  CRN {crn}: {status.get(crn, 'not in Summary')}")
    return all(status.get(crn) == "Registered" for crn in crns)


def show(sections):
    for s in sorted(sections, key=lambda s: s["sequenceNumber"]):
        window = meeting_window(s)
        when = f"{window[0] // 60:02}:{window[0] % 60:02}-{window[1] // 60:02}:{window[1] % 60:02}" if window else "online"
        clash = "  time conflict" if s["status"]["timeConflict"] else ""
        print(f"  {s['sequenceNumber']:4} CRN {s['courseReferenceNumber']}  {when:11} {s['seatsAvailable']:4} of {s['maximumEnrollment']} seats{clash}", flush=True)


def parse_course(text):
    match = re.fullmatch(r"([A-Za-z]+)\s*(\d+[A-Za-z]?)", text)
    if not match:
        sys.exit(f"Write courses like MUS133 or \"MUS 133\", not {text!r}.")
    return match.group(1).upper(), match.group(2).upper()


def parse_time(text):
    hours, mins = text.split(":")
    return int(hours) * 60 + int(mins)


def parse_site(url):
    """Return (base ending in /ssb/, mepCode or None) from any Banner 9 Self-Service address."""
    match = re.search(r"^(https?://[^?#]*?/StudentRegistrationSsb/ssb/)", url if url.endswith("/") else url + "/", re.IGNORECASE)
    if not match:
        sys.exit("--site must be a Banner Self-Service address containing /StudentRegistrationSsb/ssb/. "
                 "Other registration systems need the school-specific functions rewritten; see README.md.")
    mep = parse_qs(urlsplit(url).query).get("mepCode", [None])[0]
    return match.group(1), mep


def launch(p):
    for options in ({"channel": "chrome"}, {}):
        try:
            return p.chromium.launch_persistent_context(str(PROFILE), headless=False, **options)
        except Exception:
            if not options:
                raise
            # Google Chrome is not installed; fall back to Playwright's own Chromium
            subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("courses", nargs="+", help="courses such as MUS133")
    parser.add_argument("--site", required=True)
    parser.add_argument("--term")
    parser.add_argument("--after", type=parse_time)
    parser.add_argument("--before", type=parse_time)
    parser.add_argument("--prefer", nargs="*", default=[])
    parser.add_argument("--every", type=int, default=60)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    pending = [parse_course(c) for c in args.courses]
    global BASE, INSTITUTION
    BASE, INSTITUTION = parse_site(args.site)

    with sync_playwright() as p:
        context = launch(p)
        page = context.pages[0]
        open_registration(page)
        term, term_name = find_term(context.request, args.term)
        say("Term:", term_name)
        open_registration(page, term)
        linked = linked_lookup(context.request, term)
        submits = 0
        while pending:
            for subject, number in list(pending):
                sections = fetch_sections(context.request, term, subject, number)
                if not sections:
                    if args.check:
                        say(f"{subject} {number}: no sections found this term")
                        pending.remove((subject, number))
                        continue
                    beep(600, 800)
                    say(f"No sections for {subject} {number}; the session probably expired.")
                    open_registration(page, term)
                    break
                choice = pick(sections, linked, args.prefer, args.after, args.before)
                if args.check:
                    print(f"{subject} {number}", flush=True)
                    show(sections)
                    print(f"  WOULD REGISTER: {choice}", flush=True)
                    pending.remove((subject, number))
                    continue
                say(subject, number, f"OPEN {choice}" if choice else "full")
                if not choice:
                    continue
                submits += 1
                if register(page, choice):
                    beep(1000, 1500)
                    say(f"REGISTERED {subject} {number}: {choice}")
                    pending.remove((subject, number))
                elif submits >= MAX_SUBMITS:
                    beep(400, 1500)
                    sys.exit("STOPPED after repeated failed submits; read the error in the browser window.")
            if pending and not args.check:
                time.sleep(args.every)
        if not args.check:
            say("DONE: every requested course is registered.")


def _selftest():
    def section(crn, name, seats, credit, linked=True, begin=None, end=None, conflict=False):
        meetings = [{"meetingTime": {"beginTime": begin, "endTime": end}}]
        return {"courseReferenceNumber": crn, "sequenceNumber": name, "seatsAvailable": seats, "creditHours": credit,
                "isSectionLinked": linked, "meetingsFaculty": meetings, "status": {"timeConflict": conflict}}
    morning, afternoon = section("1", "AL1", 5, 3, begin="0900", end="0950"), section("2", "BL1", 5, 3, begin="1500", end="1550")
    groups = {"1": [[section("11", "ADA", 2, 0)]],
              "2": [[section("21", "BDA", 0, 0)], [section("22", "BDB", 1, 0, conflict=True)], [section("23", "BDC", 1, 0)]]}
    sections = [morning, afternoon] + [s for g in groups.values() for grp in g for s in grp]
    linked = groups.get
    assert pick(sections, linked, [], None, None) == ["1", "11"]
    assert pick(sections, linked, ["2"], None, None) == ["2", "23"]  # skips the full and the clashing discussion
    assert pick(sections, linked, [], parse_time("12:00"), None) == ["2", "23"]
    assert pick(sections, linked, [], None, parse_time("12:00")) == ["1", "11"]
    assert pick([section("3", "A", 0, 3, linked=False)], linked, [], None, None) is None
    assert pick([section("3", "A", 1, 3, linked=False)], linked, [], None, None) == ["3"]
    assert parse_site("https://banner.apps.uillinois.edu/StudentRegistrationSSB/ssb/registration?mepCode=1UIUC") == \
        ("https://banner.apps.uillinois.edu/StudentRegistrationSSB/ssb/", "1UIUC")
    assert parse_site("https://ssbstureg.gmu.edu/StudentRegistrationSsb/ssb/classSearch/classSearch") == \
        ("https://ssbstureg.gmu.edu/StudentRegistrationSsb/ssb/", None)


if __name__ == "__main__":
    _selftest()
    main()


