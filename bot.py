import html
import json
import os
import re
import urllib.parse
import urllib.request

CHANNEL = "sanalsepet"
KEYWORDS = ["ofis", "kırtasiye", "TL", "kargo", "düştü", "hepsiburada", "indirim", "ürünlerde", "kupon", "sepette", "premium", "özel"]  # buraya yeni kelime ekleyebilirsin
STATE_FILE = "state.json"
MAX_PAGES = 8  # bir çalışmada en fazla kaç sayfa geriye gidilsin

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


def parse(page: str):
    out = []
    for chunk in page.split("tgme_widget_message_wrap")[1:]:
        m = re.search(r'data-post="%s/(\d+)"' % CHANNEL, chunk)
        if not m:
            continue
        mid = int(m.group(1))
        t = re.search(
            r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', chunk, re.S
        )
        out.append((mid, clean(t.group(1)) if t else ""))
    return out


def load_last():
    try:
        with open(STATE_FILE) as f:
            return json.load(f).get("last_id")
    except FileNotFoundError:
        return None


def save_last(n):
    with open(STATE_FILE, "w") as f:
        json.dump({"last_id": n}, f)


def send(text: str, mid: int):
    body = f"{text[:3800]}\n\nhttps://t.me/{CHANNEL}/{mid}"
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": body}).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", data=data, timeout=30
    )


def main():
    last = load_last()
    msgs = {}
    url = f"https://t.me/s/{CHANNEL}"
    for _ in range(MAX_PAGES):
        items = parse(fetch(url))
        if not items:
            break
        for mid, text in items:
            msgs[mid] = text
        oldest = min(mid for mid, _ in items)
        if last is None or oldest <= last:
            break
        url = f"https://t.me/s/{CHANNEL}?before={oldest}"

    if not msgs:
        return
    newest = max(msgs)
    if last is None:
        # ilk çalışma: eski mesajları gönderme, sadece başlangıç noktasını kaydet
        save_last(newest)
        return

    for mid in sorted(msgs):
        if mid > last and msgs[mid] and matches(msgs[mid]):
            send(msgs[mid], mid)
    save_last(max(newest, last))


if __name__ == "__main__":
    main()
