import html
import json
import os
import re
import urllib.parse
import urllib.request

CHANNELS = ["sanalsepet", "firsatavi"]  # izlenecek kanallar (@ olmadan)
KEYWORDS = ["ofis", "kırtasiye", "TL", "kargo", "düştü", "hepsiburada", "indirim", "ürünlerde", "kupon", "sepette", "premium", "özel"] # bu
STATE_FILE = "state.json"
MAX_PAGES = 20  # bir çalışmada, kanal başına en fazla kaç sayfa geriye gidilsin

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

TR_MAP = str.maketrans("ıçşğöü", "icsgou")


def norm(s: str) -> str:
    s = s.replace("İ", "i").replace("I", "ı").lower()
    return s.translate(TR_MAP)


KW_PATTERNS = [re.compile(r"(?<![a-z0-9])" + re.escape(norm(k))) for k in KEYWORDS]


def matches(text: str) -> bool:
    n = norm(text)
    return any(p.search(n) for p in KW_PATTERNS)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def clean(fragment: str) -> str:
    def link(m):
        href, label = html.unescape(m.group(1)), m.group(2)
        label_plain = re.sub(r"<[^>]+>", "", label)
        if href.startswith("http") and href not in label_plain:
            return f"{label_plain} ({href})"
        return label_plain

    fragment = re.sub(r"<br\s*/?>", "\n", fragment)
    fragment = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', link, fragment, flags=re.S)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return html.unescape(fragment).strip()


def parse(page: str, channel: str):
    out = []
    for chunk in page.split("tgme_widget_message_wrap")[1:]:
        m = re.search(r'data-post="%s/(\d+)"' % re.escape(channel), chunk, re.I)
        if not m:
            continue
        mid = int(m.group(1))
        t = re.search(
            r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', chunk, re.S
        )
        out.append((mid, clean(t.group(1)) if t else ""))
    return out


def load_state():
    try:
        with open(STATE_FILE) as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    if "last_ids" in data:
        return data["last_ids"]
    # eski biçim: {"last_id": n} -> ilk kanala ait
    if data.get("last_id") is not None:
        return {CHANNELS[0]: data["last_id"]}
    return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump({"last_ids": state}, f)


def send(channel: str, text: str, mid: int):
    body = f"[{channel}]\n{text[:3800]}\n\nhttps://t.me/{channel}/{mid}"
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": body}).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", data=data, timeout=30
    )


def process(channel: str, state: dict):
    last = state.get(channel)
    msgs = {}
    url = f"https://t.me/s/{channel}"
    for _ in range(MAX_PAGES):
        items = parse(fetch(url), channel)
        if not items:
            break
        for mid, text in items:
            msgs[mid] = text
        oldest = min(mid for mid, _ in items)
        if last is None or oldest <= last:
            break
        url = f"https://t.me/s/{channel}?before={oldest}"

    if not msgs:
        return
    newest = max(msgs)
    if last is None:
        # bu kanal için ilk çalışma: eski mesajları gönderme, başlangıç noktasını kaydet
        state[channel] = newest
        return

    for mid in sorted(msgs):
        if mid > last and msgs[mid] and matches(msgs[mid]):
            send(channel, msgs[mid], mid)
    state[channel] = max(newest, last)


def main():
    state = load_state()
    for channel in CHANNELS:
        try:
            process(channel, state)
        except Exception as e:  # bir kanal hata verirse diğerleri devam etsin
            print(f"{channel}: hata: {e}")
    save_state(state)


if __name__ == "__main__":
    main()
