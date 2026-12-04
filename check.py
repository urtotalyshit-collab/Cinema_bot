import os, re, json, time, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BASE = "https://egy.voxcinemas.com"
CINEMAS = ["city-centre-almaza"]
TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
HEADERS = {"User-Agent": "Mozilla/5.0"}
STATE_FILE = "state.json"

MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"


def fetch(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def send(text):
    requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": "true"},
        timeout=30,
    )


def get_movies():
    html = fetch(BASE + "/movies/whatson")
    slugs = set(re.findall(r'/movies/([a-z0-9\-]+)["#?]', html))
    return sorted(slugs - {"whatson", "comingsoon"})


def showtimes_url(slug):
    q = "&".join(f"c={c}" for c in CINEMAS)
    return f"{BASE}/showtimes?{q}&m={slug}"


def extract_dates(html):
    today = datetime.now(ZoneInfo("Africa/Cairo")).date()
    last = today + timedelta(days=90)
    found = set()
    for d in re.findall(r"\b(20\d\d-\d\d-\d\d)\b", html):
        try:
            dt = datetime.strptime(d, "%Y-%m-%d").date()
        except ValueError:
            continue
        if today <= dt <= last:
            found.add(d)
    for d in re.findall(rf"\b(\d{{1,2}}\s+(?:{MONTHS})[a-z]*)\b", html):
        found.add(d)
    return found


movies = get_movies()
state = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else None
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
            kind = "🎬 فيلم حجزه فتح" if slug not in state else "🎟️ مواعيد حجز جديدة"
            send(f"{kind}\n{slug}\nالأيام: {', '.join(sorted(added))}\n{showtimes_url(slug)}")
    time.sleep(1)

if state is None:
    msg = f"✅ البوت اشتغل. بيراقب {len(movies)} فيلم في سيتي سنتر الماظة، ولقيت {total_dates} تاريخ حجز."
    if total_dates == 0:
        msg += "\n⚠️ مالقيتش أي تواريخ في الصفحة، ابعتي الـ log لـ Claude."
    send(msg)

json.dump(new_state, open(STATE_FILE, "w"), indent=2)
