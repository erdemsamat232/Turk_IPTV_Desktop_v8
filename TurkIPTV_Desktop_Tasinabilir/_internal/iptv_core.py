# SPDX-License-Identifier: MIT
"""Çekirdek: M3U ayrıştırma, kanal kimliği/birleştirme ve kalıcı kütüphane.

Veri düzeni (hepsi kalıcıdır, uygulama kapanınca silinmez):
  %APPDATA%/TurkIPDesktop/library.json   -> sistem kanalları + kullanıcı listeleri
  %APPDATA%/TurkIPDesktop/settings.json  -> PIN (hash) + kilitli kanallar
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime

APP_NAME = "TurkIPDesktop"
APP_VERSION = "2.1"
MAX_DOWNLOAD = 25 * 1024 * 1024
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
GITHUB_PLAYLIST_URL = "https://raw.githubusercontent.com/erdemsamat232/Turk_IPTV_Desktop_v8/master/public/tr.m3u"
GITHUB_UPDATE_URL = "https://raw.githubusercontent.com/erdemsamat232/Turk_IPTV_Desktop_v8/master/version.json"
DEFAULT_CATEGORY = "Diğer"

# Her istekte değişen (token/oturum) parametreler: kanal kimliğine katılmaz.
VOLATILE_PARAMS = {
    "token", "st", "ex", "sid", "ce", "tv", "expires", "expire", "e", "t",
    "hash", "md5", "auth", "signature", "sig", "s", "key",
}


# --------------------------------------------------------------------------
# Yardımcılar
# --------------------------------------------------------------------------
def get_resource_path(relative_path):
    try:
        exe_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
        path1 = os.path.join(exe_dir, relative_path)
        if os.path.exists(path1):
            return path1
        path2 = os.path.join(exe_dir, "_internal", relative_path)
        if os.path.exists(path2):
            return path2
    except Exception:
        pass
    try:
        base_path = sys._MEIPASS  # PyInstaller
        path3 = os.path.join(base_path, relative_path)
        if os.path.exists(path3):
            return path3
    except Exception:
        pass
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


def get_data_dir():
    override = os.environ.get("TURKIPTV_DATA")
    if override:
        base = override
    else:
        root = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
        base = os.path.join(root, APP_NAME)
    os.makedirs(base, exist_ok=True)
    return base


def read_json(path):
    """JSON okur. Bozuksa dosyayı kenara alır ve None döner."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError):
        try:
            os.replace(path, f"{path}.bozuk-{int(time.time())}")
        except OSError:
            pass
        return None
    except OSError:
        return None


def write_json_atomic(path, obj):
    """Yarım yazılmış dosya kalmasın diye önce geçici dosyaya yazıp değiştirir."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def decode_bytes(data):
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def channel_key(url):
    """Aynı yayını token'ı değişse bile aynı kabul eden kararlı anahtar."""
    p = urllib.parse.urlsplit(url.strip())
    host = (p.hostname or "").lower()
    try:
        port = f":{p.port}" if p.port else ""
    except ValueError:
        port = ""
    path = p.path.rstrip("/")
    pairs = sorted(
        (k, v)
        for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        if k.lower() not in VOLATILE_PARAMS
    )
    query = ("?" + urllib.parse.urlencode(pairs)) if pairs else ""
    return f"{host}{port}{path}{query}"


def channel_id(key):
    return "c_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def clean_url(url):
    url = url.strip()
    url = re.split(r"\|(?=[A-Za-z-]+=)", url, maxsplit=1)[0]  # |User-Agent=... eklerini at
    return url.split("#")[0].strip()


def is_http_url(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme in ("http", "https") and bool(p.hostname)


def make_channel(name, url, category=None, logo=""):
    url = clean_url(url)
    key = channel_key(url)
    return {
        "id": channel_id(key),
        "key": key,
        "name": (name or "").strip() or (urllib.parse.urlsplit(url).hostname or "Kanal"),
        "url": url,
        "category": (category or "").strip() or DEFAULT_CATEGORY,
        "logo": (logo or "").strip(),
    }


def _split_extinf(line):
    """İlk tırnak dışı virgülden böler: (öznitelikler, başlık)."""
    in_quote = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_quote = not in_quote
        elif ch == "," and not in_quote:
            return line[:i], line[i + 1:].strip()
    return line, ""


def parse_m3u(text):
    channels = []
    title = ""
    group = ""
    logo = ""
    ext_group = ""
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip().lstrip("﻿")
        if not line:
            continue
        up = line.upper()
        if up.startswith("#EXTINF"):
            attrs_part, name = _split_extinf(line)
            attrs = {k.lower(): v for k, v in re.findall(r'([\w-]+)="([^"]*)"', attrs_part)}
            title = name or attrs.get("tvg-name", "")
            group = attrs.get("group-title", "")
            logo = attrs.get("tvg-logo", "")
        elif up.startswith("#EXTGRP:"):
            ext_group = line.split(":", 1)[1].strip()
        elif line.startswith("#"):
            continue
        else:
            url = clean_url(line)
            if is_http_url(url):
                channels.append(make_channel(title, url, group or ext_group, logo))
            title = group = logo = ""
    return channels


def parse_nuvio(data):
    addon = data.get("name") or "Nuvio"
    out = []
    for i, st in enumerate(data.get("streams", []) or []):
        url = st.get("url") or st.get("externalUrl") or ""
        if url and is_http_url(url):
            out.append(make_channel(st.get("title") or st.get("name") or f"Nuvio Yayın {i + 1}",
                                    url, f"Nuvio - {addon}"))
    return out


def parse_source(text):
    """M3U veya Nuvio manifest metnini kanal listesine çevirir."""
    stripped = text.lstrip("﻿ \t\r\n")
    if stripped.startswith("{"):
        try:
            return parse_nuvio(json.loads(stripped))
        except (json.JSONDecodeError, AttributeError):
            return []
    return parse_m3u(text)


def fetch_bytes(url, timeout=12):
    if not is_http_url(url):
        raise ValueError("Geçersiz bağlantı (yalnızca http/https desteklenir)")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("Dosya çok büyük (en fazla 25 MB)")
    return data


_GENERIC_NAME = re.compile(r"^(özel kanal|ozel kanal|chunklist.*|playlist.*|master.*|stream|index|unknown|bilinmeyen.*|\d+)$")


def _row_quality(ch):
    """Aynı yayının tekrar satırları arasında seçim: anlamlı ad > genel ad, gerçek kategori > 'Diğer'."""
    generic = _GENERIC_NAME.match(ch["name"].strip().lower())
    return (0 if generic else 1, 0 if ch["category"] == DEFAULT_CATEGORY else 1)


def collapse_duplicates(items):
    """Aynı bağlantıyı tek kanala indirir: en iyi satırı seçer, ilk görülme sırasını korur."""
    best = {}
    for n, ch in enumerate(items):
        q = _row_quality(ch)
        cur = best.get(ch["key"])
        if cur is None:
            best[ch["key"]] = [q, n, ch]
        elif q > cur[0]:
            cur[0], cur[2] = q, ch
    return [v[2] for v in sorted(best.values(), key=lambda v: v[1])]


_TR_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosucgiosuaiu")


def name_norm(name):
    """Kanal adı karşılaştırma anahtarı: Türkçe harfler sadeleşir, harf/rakam dışı her şey atılır."""
    return re.sub(r"[^a-z0-9]+", "", str(name or "").translate(_TR_FOLD).lower())


def _cat_rank(ch):
    return 0 if ch.get("category") == DEFAULT_CATEGORY else 1


def collapse_names(items):
    """Aynı adlı kanal FARKLI gruplarda tekrar ediyorsa yalnızca bir grupta bırakır (gerçek kategori > 'Diğer',
    eşitse ilk görülen). Aynı grup içindeki aynı adlılara dokunmaz (farklı bölümler olabilir). Elenen
    satırların bağlantıları kalan kanalda `alt_urls` olarak saklanır (onarım ilk onları dener)."""
    items = list(items)
    groups = {}
    for n, ch in enumerate(items):
        nk = name_norm(ch["name"])
        if nk:
            groups.setdefault(nk, []).append(n)
    drop = set()
    for idxs in groups.values():
        cats = {items[n].get("category") for n in idxs}
        if len(cats) < 2:
            continue
        win = max(idxs, key=lambda n: (_cat_rank(items[n]), -n))
        win_cat = items[win].get("category")
        first = next(n for n in idxs if items[n].get("category") == win_cat)
        extra = [items[n]["url"] for n in idxs if items[n].get("category") != win_cat]
        drop.update(n for n in idxs if items[n].get("category") != win_cat)
        keep = dict(items[first])
        keep["alt_urls"] = sorted(set(keep.get("alt_urls", [])) | set(extra))
        items[first] = keep
    return [c for n, c in enumerate(items) if n not in drop]


def dedupe_store(store):
    """Kayıtlı bir listedeki (key->kanal) aynı ad / farklı grup tekrarlarını temizler. Kaldırılan sayısı döner."""
    rows = list(store.values())
    kept = collapse_names(rows)
    if len(kept) == len(rows):
        return 0
    store.clear()
    for c in kept:
        store[c["key"]] = c
    return len(rows) - len(kept)


_EP_PATTERNS = (
    re.compile(r"(?i)\bS(\d{1,2})\s*[ .x-]?\s*E(\d{1,3})\b"),
    re.compile(r"(?i)\b(\d{1,2})\s*x\s*(\d{1,3})\b"),
    re.compile(r"(?i)(\d{1,2})\s*\.?\s*sezon\W{0,3}(\d{1,3})\s*\.?\s*b[öo]l[üu]m"),
    re.compile(r"(?i)sezon\s*(\d{1,2})\W{0,3}b[öo]l[üu]m\s*(\d{1,3})"),
)
_EP_ONLY = (
    re.compile(r"(?i)(\d{1,3})\s*\.?\s*b[öo]l[üu]m"),
    re.compile(r"(?i)b[öo]l[üu]m\s*[:\-]?\s*(\d{1,3})"),
    re.compile(r"(?i)\bE(?:p(?:isode)?)?\s*\.?\s*(\d{1,3})\b"),
)


def parse_episode(name):
    """'Dizi Adı 2. Sezon 5. Bölüm' -> {series, season, episode, label}; bölüm yoksa None."""
    name = str(name or "")
    for rx in _EP_PATTERNS:
        m = rx.search(name)
        if m:
            season, ep = int(m.group(1)), int(m.group(2))
            series = (name[:m.start()] + " " + name[m.end():]).strip(" -–—_.:|[]()")
            return {"series": series or name, "season": season, "episode": ep,
                    "label": f"{season}. Sezon {ep}. Bölüm"}
    for rx in _EP_ONLY:
        m = rx.search(name)
        if m:
            ep = int(m.group(1))
            series = (name[:m.start()] + " " + name[m.end():]).strip(" -–—_.:|[]()")
            return {"series": series or name, "season": 0, "episode": ep, "label": f"{ep}. Bölüm"}
    return None


def merge_channels(store, items):
    """store: key->kanal sözlüğü. Var olanı günceller, olmayanı ekler. (eklenen, güncellenen)"""
    items = collapse_names(collapse_duplicates(list(items)))
    added = updated = 0
    by_name = {}   # kayıtlı kanallar: ad -> kategori kümesi (farklı grupta yeniden eklenmesin)
    for c in store.values():
        by_name.setdefault(name_norm(c.get("name")), []).append(c)
    alias = {}   # onarılmış kanalların eski (ölü) anahtarları -> kanal
    for c in store.values():
        for k in c.get("alt_keys", ()):
            alias.setdefault(k, c)
    for ch in items:
        cur = store.get(ch["key"])
        healed_match = False
        if cur is None and ch["key"] in alias:
            cur, healed_match = alias[ch["key"]], True
        if cur is None:
            twins = by_name.get(name_norm(ch["name"]), []) if name_norm(ch["name"]) else []
            twin = next((t for t in twins if t.get("category") != ch.get("category")), None)
            if twin is not None and not any(t.get("category") == ch.get("category") for t in twins):
                alts = set(twin.get("alt_urls", []))
                if ch["url"] not in alts and ch["url"] != twin.get("url"):
                    twin["alt_urls"] = sorted(alts | {ch["url"]})
                continue
            store[ch["key"]] = dict(ch)
            by_name.setdefault(name_norm(ch["name"]), []).append(store[ch["key"]])
            added += 1
        else:
            changed = False
            # Kaynak hâlâ eski (ölü) linki veriyorsa onarılmış linki ezme.
            fields = ("name", "category", "logo") if healed_match else ("name", "url", "category", "logo")
            for field in fields:
                if ch.get(field) and cur.get(field) != ch[field]:
                    cur[field] = ch[field]
                    changed = True
            if changed:
                updated += 1
    return added, updated


def list_name_from_url(url):
    p = urllib.parse.urlsplit(url)
    last = os.path.basename(p.path.rstrip("/"))
    last = os.path.splitext(last)[0] if last else ""
    return last or p.hostname or "Liste"


def public_channel(ch):
    out = {k: ch.get(k, "") for k in ("id", "name", "url", "category", "logo")}
    out["health"] = ch.get("health", "")          # "", "ok", "dead", "healed"
    out["transcode"] = bool(ch.get("transcode"))  # bu kanal her zaman ffmpeg ile oynatılsın
    out["prev_url"] = ch.get("prev_url", "")
    return out


BOOL_OPTIONS = ("auto_heal", "auto_transcode", "use_default_sources", "auto_update", "timeshift")
AUTO_UPDATE_DAYS = 7
DEFAULT_PLAYLIST = "default_playlist.m3u"   # uygulamayla gelen liste; dosya yoksa uygulama boş açılır
DEFAULT_PLAYLIST_VERSION = 4                 # değiştirirsen bu sayıyı artır: kütüphane bir kez sıfırlanır (yedeği alınır)


# --------------------------------------------------------------------------
# Kalıcı kütüphane
# --------------------------------------------------------------------------
EMBEDDED_DEFAULT_M3U = """#EXTM3U
#EXTINF:-1 tvg-id="TRT1.tr" tvg-logo="https://imgur.com" group-title="Ulusal",TRT 1
https://tv-trt1.live.trt.com.tr/master.m3u8
#EXTINF:-1 tvg-id="TRTHaber.tr" tvg-logo="https://imgur.com" group-title="Haber",TRT Haber
https://tv-trthaber.live.trt.com.tr/master.m3u8
#EXTINF:-1 tvg-id="TRTSpor.tr" tvg-logo="https://imgur.com" group-title="Spor",TRT Spor
https://tv-trtspor1.live.trt.com.tr/master.m3u8
#EXTINF:-1 tvg-id="TRTBelgesel.tr" tvg-logo="https://imgur.com" group-title="Belgesel",TRT Belgesel
https://tv-trtbelgesel.live.trt.com.tr/master.m3u8
#EXTINF:-1 tvg-id="ATV.tr" tvg-logo="https://imgur.com" group-title="Ulusal",ATV
https://trkvz-live.ercdn.net/atvhd/atvhd.m3u8
#EXTINF:-1 tvg-id="AHaber.tr" tvg-logo="https://imgur.com" group-title="Haber",A Haber
https://trkvz-live.ercdn.net/ahaberhd/ahaberhd.m3u8
#EXTINF:-1 tvg-id="ASpor.tr" tvg-logo="https://imgur.com" group-title="Spor",A Spor
https://trkvz-live.ercdn.net/asporhd/asporhd.m3u8
#EXTINF:-1 tvg-id="KanalD.tr" tvg-logo="https://imgur.com" group-title="Ulusal",Kanal D
https://demiroren-live.daioncdn.net/kanald/kanald.m3u8
#EXTINF:-1 tvg-id="CNNTurk.tr" tvg-logo="https://imgur.com" group-title="Haber",CNN Türk
https://demiroren-live.daioncdn.net/cnnturk/cnnturk.m3u8
#EXTINF:-1 tvg-id="ShowTV.tr" tvg-logo="https://imgur.com" group-title="Ulusal",Show TV
https://ciner-live.daioncdn.net/showtv/showtv.m3u8
#EXTINF:-1 tvg-id="HaberturkTV.tr" tvg-logo="https://imgur.com" group-title="Haber",Habertürk TV
https://ciner-live.daioncdn.net/haberturktv/haberturktv.m3u8
#EXTINF:-1 tvg-id="StarTV.tr" tvg-logo="https://imgur.com" group-title="Ulusal",Star TV
https://dogus-live.daioncdn.net/startv/startv.m3u8
#EXTINF:-1 tvg-id="TV8.tr" tvg-logo="https://imgur.com" group-title="Ulusal",TV8
https://tv8-live.daioncdn.net/tv8/tv8.m3u8
#EXTINF:-1 tvg-id="PowerTurk.tr" tvg-logo="https://imgur.com" group-title="Radyolar",PowerTürk FM
https://powerturk.listenpowerapp.com/powerturk/mpeg/icecast.audio
#EXTINF:-1 tvg-id="KralPop.tr" tvg-logo="https://imgur.com" group-title="Radyolar",Kral Pop Radyo
https://radyo.kralmuzik.com.tr/kralpop
"""


class Library:
    def __init__(self, data_dir, seed_default=True):
        self.dir = data_dir
        self._seed_default = seed_default
        self.lock = threading.RLock()
        self.lib_path = os.path.join(data_dir, "library.json")
        self.settings_path = os.path.join(data_dir, "settings.json")
        self.system = {}      # key -> kanal (ana sayfa)
        self.lists = []       # kullanıcı listeleri; "channels": key -> kanal
        self.settings = {
            "pin_salt": "", "pin_hash": "", "locked": [], "legacy_migrated": False,
            "builtin_removed": False, "default_playlist_version": 0,
            "auto_heal": True, "auto_transcode": True,
            "use_default_sources": True, "repair_sources": [],
            "auto_update": True, "timeshift": True, "last_auto_update": 0, "name_dedupe_done": False,
            "disclaimer_accepted": False, "disclaimer_version": 0, "disclaimer_accepted_at": "",
        }
        self.usage_path = os.path.join(data_dir, "usage.json")
        self.usage = {"favorites": [], "progress": {}}
        self._load()
        self._migrate_legacy()
        self._drop_builtin_seed()
        self._seed_default_playlist()
        self._dedupe_names_once()
        self._load_usage()
        self.save()

    # -- yükleme / kaydetme ------------------------------------------------
    def _load(self):
        lib = read_json(self.lib_path) or {}
        for ch in lib.get("system", []):
            if ch.get("key"):
                self.system[ch["key"]] = ch
        for lst in lib.get("lists", []):
            lst["channels"] = {c["key"]: c for c in lst.get("channels", []) if c.get("key")}
            self.lists.append(lst)
        st = read_json(self.settings_path)
        if isinstance(st, dict):
            self.settings.update({k: st[k] for k in self.settings if k in st})
        if not self.settings["pin_hash"]:
            self._set_pin_unlocked("1234")

    def save(self):
        with self.lock:
            write_json_atomic(self.lib_path, {
                "version": 2,
                "system": list(self.system.values()),
                "lists": [dict(l, channels=list(l["channels"].values())) for l in self.lists],
            })
            write_json_atomic(self.settings_path, self.settings)

    # -- ilk açılış / eski sürümden geçiş ----------------------------------
    def _legacy_map(self):
        """v1 dahili kanal kimliği -> kanal anahtarı (yalnızca eski kilitleri taşımak için)."""
        return read_json(get_resource_path("legacy_map.json")) or {}

    def _drop_builtin_seed(self):
        """v2'nin ilk sürümü 64 hazır kanalı kütüphaneye yazmıştı; bir kez temizle."""
        if self.settings.get("builtin_removed"):
            return
        for key in set(self._legacy_map().values()):
            self.system.pop(key, None)
        self.settings["builtin_removed"] = True

    def _seed_default_playlist(self):
        if not self._seed_default:
            return
        total_channels = sum(len(l.get("channels", {})) for l in self.lists)
        if total_channels > 0:
            return
        items = []
        try:
            path = get_resource_path(DEFAULT_PLAYLIST)
            if os.path.exists(path):
                with open(path, "rb") as f:
                    items = parse_m3u(decode_bytes(f.read()))
        except OSError:
            pass
        if not items:
            items = parse_m3u(EMBEDDED_DEFAULT_M3U)
        if items:
            store = {}
            merge_channels(store, items)
            self.lists = [l for l in self.lists if l.get("id") != "l_default"]
            self.lists.insert(0, {
                "id": "l_default", "name": "Türkiye Kanalları (Varsayılan)",
                "kind": "file", "origin": DEFAULT_PLAYLIST,
                "updated": datetime.now().isoformat(timespec="seconds"), "channels": store,
            })
            self.settings["default_playlist_version"] = DEFAULT_PLAYLIST_VERSION

    def _dedupe_names_once(self):
        """Mevcut listelerdeki aynı ad / farklı grup tekrarlarını bir kez temizler."""
        if self.settings.get("name_dedupe_done"):
            return
        for store in self._stores():
            dedupe_store(store)
        self.settings["name_dedupe_done"] = True

    # -- favoriler / izlemeye devam ----------------------------------------
    def _load_usage(self):
        u = read_json(self.usage_path)
        if isinstance(u, dict):
            fav = [str(x) for x in u.get("favorites", []) if isinstance(x, str)]
            prog = {k: v for k, v in (u.get("progress") or {}).items() if isinstance(v, dict)}
            self.usage = {"favorites": fav, "progress": prog}

    def _save_usage(self):
        write_json_atomic(self.usage_path, self.usage)

    def toggle_favorite(self, ch_id):
        with self.lock:
            fav = self.usage["favorites"]
            if ch_id in fav:
                fav.remove(ch_id)
                on = False
            else:
                fav.append(ch_id)
                on = True
            self._save_usage()
            return on

    def find_channel(self, ch_id):
        for store in self._stores():
            for c in store.values():
                if c["id"] == ch_id:
                    return c
        return None

    def save_progress(self, ch_id, pos, dur, list_id=""):
        """Dizi/film konumu. Dizilerde kayıt dizi başına tektir (son izlenen bölüm). Bitmeye yakınsa silinir."""
        with self.lock:
            ch = self.find_channel(ch_id)
            if ch is None:
                return False
            try:
                pos, dur = float(pos), float(dur)
            except (TypeError, ValueError):
                return False
            if not (dur > 0 and dur < 86400 * 2) or pos < 0:
                return False
            ep = parse_episode(ch["name"])
            pid = ("s:" + name_norm(ep["series"])) if ep else ch_id
            if pos < 15 or pos > dur - 30 and pos / dur > 0.97:
                if pos >= 15:                       # bitti: kaydı sil
                    self.usage["progress"].pop(pid, None)
                    self._save_usage()
                return True
            self.usage["progress"][pid] = {
                "pid": pid, "ch_id": ch_id, "list_id": list_id, "name": ch["name"], "logo": ch.get("logo", ""),
                "series": ep["series"] if ep else "", "label": ep["label"] if ep else "",
                "season": ep["season"] if ep else 0, "episode": ep["episode"] if ep else 0,
                "pos": round(pos, 1), "dur": round(dur, 1), "at": int(time.time()),
            }
            if len(self.usage["progress"]) > 200:
                old = sorted(self.usage["progress"].values(), key=lambda v: v.get("at", 0))[:50]
                for v in old:
                    self.usage["progress"].pop(v["pid"], None)
            self._save_usage()
            return True

    def get_progress(self, ch_id):
        with self.lock:
            ch = self.find_channel(ch_id)
            ep = parse_episode(ch["name"]) if ch else None
            pid = ("s:" + name_norm(ep["series"])) if ep else ch_id
            v = self.usage["progress"].get(pid)
            return dict(v) if v and v.get("ch_id") == ch_id else None

    def clear_progress(self, pid):
        with self.lock:
            hit = self.usage["progress"].pop(pid, None) is not None
            if hit:
                self._save_usage()
            return hit

    def _migrate_legacy(self):
        """v1'in custom_channels.json ve settings.json (düz PIN) dosyalarını taşır."""
        if self.settings.get("legacy_migrated"):
            return
        id_map = {}
        for legacy_id, key in self._legacy_map().items():
            id_map[legacy_id] = channel_id(key)

        legacy_path = os.path.join(self.dir, "custom_channels.json")
        legacy = read_json(legacy_path)
        if isinstance(legacy, list) and legacy:
            store = {}
            items = []
            for c in legacy:
                if isinstance(c, dict) and c.get("url") and is_http_url(clean_url(c["url"])):
                    ch = make_channel(c.get("name"), c["url"], c.get("category"))
                    items.append(ch)
                    if c.get("id"):
                        id_map[c["id"]] = ch["id"]
            merge_channels(store, items)
            if store:
                self.lists.append({
                    "id": "l_" + secrets.token_hex(5), "name": "Eski eklenenler",
                    "kind": "legacy", "origin": "legacy:v1",
                    "updated": datetime.now().isoformat(timespec="seconds"), "channels": store,
                })

        old = read_json(self.settings_path)  # _load() zaten okudu; düz pin için ham dosyaya bak
        if isinstance(old, dict):
            if old.get("pin") and not old.get("pin_hash"):
                self._set_pin_unlocked(str(old["pin"]))
            locked = [id_map.get(i, i) for i in old.get("locked_channels", [])]
            self.settings["locked"] = sorted(set(self.settings["locked"]) | set(locked))
        self.settings["legacy_migrated"] = True

    # -- PIN ---------------------------------------------------------------
    @staticmethod
    def _hash_pin(pin, salt_hex):
        return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt_hex), 100_000).hex()

    def _set_pin_unlocked(self, pin):
        salt = secrets.token_hex(16)
        self.settings["pin_salt"] = salt
        self.settings["pin_hash"] = self._hash_pin(pin, salt)

    def verify_pin(self, pin):
        pin = str(pin or "")
        got = self._hash_pin(pin, self.settings["pin_salt"])
        return secrets.compare_digest(got, self.settings["pin_hash"])

    def set_pin(self, new_pin, current_pin):
        with self.lock:
            if not self.verify_pin(current_pin):
                return False, "Mevcut PIN hatalı"
            if not re.fullmatch(r"\d{4}", str(new_pin or "")):
                return False, "PIN 4 haneli rakam olmalıdır"
            self._set_pin_unlocked(str(new_pin))
            self.save()
            return True, ""

    def toggle_lock(self, channel_id_, pin):
        with self.lock:
            if not self.verify_pin(pin):
                return None
            locked = set(self.settings["locked"])
            locked.symmetric_difference_update({channel_id_})
            self.settings["locked"] = sorted(locked)
            self.save()
            return self.settings["locked"]

    # -- liste işlemleri ---------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {
                "channels": [public_channel(c) for c in self.system.values()],
                "lists": [{
                    "id": l["id"], "name": l["name"], "kind": l["kind"],
                    "origin": l.get("origin") or "", "updated": l.get("updated", ""),
                    "checked": l.get("checked", ""), "last_error": l.get("last_error", ""),
                    "channels": [public_channel(c) for c in l["channels"].values()],
                } for l in self.lists],
                "locked": list(self.settings["locked"]),
                "favorites": list(self.usage["favorites"]),
                "progress": sorted(self.usage["progress"].values(), key=lambda v: -v.get("at", 0)),
                "settings": {
                    "auto_update": bool(self.settings["auto_update"]),
                    "timeshift": bool(self.settings["timeshift"]),
                    "last_auto_update": self.settings["last_auto_update"],
                    "auto_heal": bool(self.settings["auto_heal"]),
                    "auto_transcode": bool(self.settings["auto_transcode"]),
                    "use_default_sources": bool(self.settings["use_default_sources"]),
                    "repair_sources": list(self.settings["repair_sources"]),
                },
                "version": APP_VERSION,
            }

    def update_system(self, items):
        with self.lock:
            added, updated = merge_channels(self.system, items)
            self.save()
            return added, updated

    def import_list(self, items, kind, origin, name):
        """Aynı kaynak (link/dosya) tekrar eklenirse yeni liste açmaz, var olanı günceller."""
        with self.lock:
            existing = next((l for l in self.lists if origin and l.get("origin") == origin), None)
            if existing is None:
                existing = {"id": "l_" + secrets.token_hex(5), "name": name, "kind": kind,
                            "origin": origin, "channels": {}}
                self.lists.append(existing)
            elif name and name != existing["name"]:
                existing["name"] = name
            added, updated = merge_channels(existing["channels"], items)
            existing["updated"] = datetime.now().isoformat(timespec="seconds")
            self.save()
            return existing, added, updated

    def mark_checked(self, list_id, error=""):
        with self.lock:
            lst = self.find_list(list_id)
            if lst:
                lst["checked"] = datetime.now().isoformat(timespec="seconds")
                lst["last_error"] = str(error or "")[:200]
                self.save()

    def set_last_auto_update(self, ts):
        with self.lock:
            self.settings["last_auto_update"] = int(ts)
            self.save()

    def find_list(self, list_id):
        return next((l for l in self.lists if l["id"] == list_id), None)

    def delete_list(self, list_id):
        with self.lock:
            before = len(self.lists)
            self.lists = [l for l in self.lists if l["id"] != list_id]
            self.save()
            return len(self.lists) != before

    def remove_channel(self, list_id, ch_id):
        with self.lock:
            lst = self.find_list(list_id)
            if not lst:
                return False
            keys = [k for k, c in lst["channels"].items() if c["id"] == ch_id]
            for k in keys:
                del lst["channels"][k]
            self.save()
            return bool(keys)

    # -- sıralama ----------------------------------------------------------
    def move_list(self, list_id, to_pos):
        """Listeyi 1..N konumuna taşır (ana sayfadaki sıra). Yeni 1 tabanlı konum ya da None."""
        with self.lock:
            i = next((n for n, l in enumerate(self.lists) if l["id"] == list_id), None)
            try:
                target = int(to_pos)
            except (TypeError, ValueError):
                return None
            if i is None:
                return None
            j = max(1, min(len(self.lists), target)) - 1
            self.lists.insert(j, self.lists.pop(i))
            self.save()
            return j + 1

    def rename_list(self, list_id, name):
        name = str(name or "").strip()[:80]
        with self.lock:
            lst = self.find_list(list_id)
            if not lst or not name:
                return False
            lst["name"] = name
            self.save()
            return True

    def move_channel(self, list_id, ch_id, to_pos):
        """Kanalı listedeki 1..N konumuna taşır. Yeni (1 tabanlı) konumu döner, olmazsa None."""
        with self.lock:
            lst = self.find_list(list_id)
            if not lst:
                return None
            items = list(lst["channels"].items())
            i = next((n for n, (_k, c) in enumerate(items) if c["id"] == ch_id), None)
            try:
                target = int(to_pos)
            except (TypeError, ValueError):
                return None
            if i is None:
                return None
            j = max(1, min(len(items), target)) - 1
            items.insert(j, items.pop(i))
            lst["channels"] = dict(items)
            self.save()
            return j + 1

    # -- kanal bayrakları / sağlık / onarım --------------------------------
    def _stores(self):
        yield self.system
        for l in self.lists:
            yield l["channels"]

    def all_channels(self):
        """Her benzersiz bağlantı için bir kanal kopyası (anahtar -> kanal)."""
        out = {}
        with self.lock:
            for store in self._stores():
                for k, c in store.items():
                    out.setdefault(k, dict(c))
        return out

    def set_transcode(self, ch_id, flag):
        with self.lock:
            hit = 0
            for store in self._stores():
                for c in store.values():
                    if c["id"] == ch_id:
                        c["transcode"] = bool(flag)
                        hit += 1
            if hit:
                self.save()
            return hit > 0

    def mark_health(self, key, status):
        """Kanalın sağlık durumunu (ok / dead) tüm listelerde işaretler."""
        with self.lock:
            for store in self._stores():
                c = store.get(key)
                if c is not None:
                    c["health"] = status

    def apply_heal(self, old_key, new_url, source=""):
        """Ölü bağlantıyı çalışan yenisiyle değiştirir; kimlik (kilit/sıra) korunur, eski anahtar
        takma ad olarak saklanır ki kaynak liste yenilenince kanal yeniden eklenmesin."""
        new_url = clean_url(new_url)
        new_key = channel_key(new_url)
        stamp = datetime.now().isoformat(timespec="seconds")
        n = 0
        with self.lock:
            for store in self._stores():
                ch = store.get(old_key)
                if ch is None or (new_key in store and store[new_key] is not ch):
                    continue
                rebuilt = {(new_key if k == old_key else k): v for k, v in store.items()}
                store.clear()
                store.update(rebuilt)
                alt = [a for a in ch.get("alt_keys", []) if a != new_key]
                if old_key not in alt:
                    alt.append(old_key)
                ch.update(prev_url=ch["url"], url=new_url, key=new_key, alt_keys=alt,
                          health="healed", health_at=stamp, heal_source=source)
                n += 1
            if n:
                self.save()
        return n

    # -- seçenekler --------------------------------------------------------
    def set_option(self, name, value):
        if name not in BOOL_OPTIONS:
            return False
        with self.lock:
            self.settings[name] = bool(value)
            self.save()
        return True

    def set_repair_sources(self, text):
        urls = []
        for line in str(text or "").replace(",", "\n").splitlines():
            line = line.strip()
            if line and is_http_url(line) and line not in urls:
                urls.append(line)
        with self.lock:
            self.settings["repair_sources"] = urls[:20]
            self.save()
        return self.settings["repair_sources"]


# --------------------------------------------------------------------------
# EPG (Elektronik Program Rehberi) Yönetimi
# --------------------------------------------------------------------------
EPG_SOURCES = [
    "https://raw.githubusercontent.com/iptv-org/epg/master/guides/tr/tr.xml",
    "https://iptv-org.github.io/epg/guides/tr/tr.xml",
]

class EpgManager:
    def __init__(self, data_dir):
        self.dir = data_dir
        self.epg_path = os.path.join(data_dir, "epg.xml")
        self.cache = {} # channel_name_norm -> [(start, stop, title, desc)]
        self._load_cache()

    def update_epg(self):
        for url in EPG_SOURCES:
            try:
                data = fetch_bytes(url, timeout=20)
                if len(data) > 1000:
                    write_json_atomic(self.epg_path + ".xml", {"raw": data.decode("utf-8", "ignore")}) # basit saklama
                    # Alternatif: xml.etree ile parse edebiliriz
                    return True
            except Exception:
                continue
        return False
