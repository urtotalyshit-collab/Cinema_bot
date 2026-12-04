
import os
import re
import json
import time
import requests

from curl_cffi import requests as cr
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ================= CONFIGURATION =================

BASE = "https://egy.voxcinemas.com"
CINEMAS = ["city-centre-almaza"]

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

HEADERS = {"Accept-Language": "en-US,en;q=0.9"}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE_DIR, "state.json")

MONTHS = (
    "January|February|March|April|May|June|"
    "July|August|September|October|November|December"
)

# ================= FETCH WEBSITE =================

def fetch(url):
    last = None

    for attempt in range(3):
        try:
            r = cr.get(
                url,
                headers=HEADERS,
                impersonate="chrome",
                timeout=60
            )
            r.raise_for_status()
            return r.text

        except Exception as e:
            last = e
            time.sleep(5)

    raise last


# ================= TELEGRAM =================

def send(text):
    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={
            "chat_id": CHAT_ID,
            "text": text,
            "disable_web_page_preview": "true"
        },
        timeout=30,
    )

    response.raise_for_status()


# ================= GET MOVIES =================

def get_movies():
    html = fetch(BASE + "/movies/whatson")

    slugs = set(
        re.findall(r'/movies/([a-z0-9\-]+)["#?]', html)
    )

    return sorted(slugs - {"whatson", "comingsoon"})


# ================= SHOWTIMES =================

def showtimes_url(slug):
    q = "&".join(f"c={c}" for c in CINEMAS)

    return f"{BASE}/showtimes?{q}&m={slug}"


# ================= EXTRACT DATES =================

def extract_dates(html):
    today = datetime.now(
        ZoneInfo("Africa/Cairo")
    ).date()

    last = today + timedelta(days=90)

    found = set()

    # Extract YYYY-MM-DD dates
    for d in re.findall(r"\b(20\d\d-\d\d-\d\d)\b", html):

        try:
            dt = datetime.strptime(
                d, "%Y-%m-%d"
            ).date()

        except ValueError:
            continue

        if today <= dt <= last:
            found.add(d)

    # Extract dates written as Month Day
    for d in re.findall(
        rf"\b(\d{{1,2}}\s+(?:{MONTHS}))\b",
        html,
        re.IGNORECASE
    ):

        try:
            dt = datetime.strptime(
                d.title(), "%d %B"
            ).date()

            dt = dt.replace(year=today.year)

            if dt < today:
                dt = dt.replace(year=today.year + 1)

            if today <= dt <= last:
                found.add(dt.strftime("%Y-%m-%d"))

        except ValueError:
            continue

    return found


# ================= MAIN =================

try:
    movies = get_movies()

except Exception as e:
    print("Could not load site:", e)
    raise SystemExit(0)


# Load previous state safely
if os.path.exists(STATE_FILE):

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)

    except (json.JSONDecodeError, OSError):
        print("Warning: Could not read state.json. Starting fresh.")
        state = None

else:
    state = None


new_state = {}
total_dates = 0


for slug in movies:

    prev = set(state.get(slug, [])) if state else set()

    try:
        html = fetch(showtimes_url(slug))

    except Exception as e:
        print("ERROR", slug, e)
        new_state[slug] = sorted(prev)
        continue

    dates = extract_dates(html)

    print(slug, "dates:", sorted(dates))

    total_dates += len(dates)

    if not dates:

        new_state[slug] = sorted(prev)

    else:

        new_state[slug] = sorted(dates)

        added = dates - prev

        if state is not None and added:

            kind = (
                "🎬 فيلم حجزه فتح"
                if slug not in state
                else "🎟️ مواعيد حجز جديدة"
            )

            send(
                f"{kind}\n"
                f"{slug}\n"
                f"الأيام: {', '.join(sorted(added))}\n"
                f"{showtimes_url(slug)}"
            )

    time.sleep(1)


# ================= FIRST RUN NOTIFICATION =================

if state is None:

    msg = (
        f"✅ البوت اشتغل. بيراقب {len(movies)} فيلم "
        f"في سيتي سنتر الماظة، ولقيت {total_dates} تاريخ حجز."
    )

    if total_dates == 0:
        msg += (
            "\n⚠️ مالقيتش أي تواريخ في الصفحة، "
            "راجعي الـ logs."
        )

    send(msg)


# ================= SAVE STATE =================

with open(STATE_FILE, "w", encoding="utf-8") as f:

    json.dump(
        new_state,
        f,
        indent=2,
        ensure_ascii=False
    )

print("Check completed successfully.")

