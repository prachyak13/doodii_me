import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import requests

SEED_CHANNEL_ID = 1144  # ตัวล่อ 1 ช่องสำหรับขอ wmsAuthSign
API_URL = "https://doodii.me/api/v1/loadtv/{channel_id}/url/mxplayer"

ROOT_DIR = Path(__file__).resolve().parent.parent
W3U_FILE = ROOT_DIR / "doodii.w3u"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; SM-S928B; wv) AppleWebKit/537.36"
        " (KHTML, like Gecko) Version/4.0 Chrome/124.0.0.0 Mobile"
        " Safari/537.36"
    ),
    "Referer": "https://doodii.me/",
    "Accept": "application/json, text/plain, */*",
}


def decode_payload(raw_text: str) -> str:
  text = raw_text.strip()
  if text.startswith('"') and text.endswith('"'):
    try:
      text = json.loads(text)
    except Exception:
      pass
  text = re.sub(
      r"\\u([0-9a-fA-F]{4})",
      lambda m: chr(int(m.group(1), 16)),
      text,
  )
  text = text.replace('\\"', '"')
  text = re.sub(r"\\+/", "/", text)
  return text


def normalize_url(url: str) -> str:
  u = url.strip().strip('"').strip("'")
  u = re.sub(r"\\+/", "/", u)
  u = u.replace("\\", "")
  if u.startswith("ttps://"):
    u = "h" + u
  return u


def extract_m3u8(raw_text: str) -> list[str]:
  decoded = decode_payload(raw_text)
  href_matches = re.findall(
      r'window\.location\.href\s*=\s*["\']([^"\']+)["\']',
      decoded,
  )
  m3u8_matches = re.findall(
      r'(?:https?://|ttps://|\\+/\\+/doodii-[^\s"\'<>]+|doodii-[^\s"\'<>]+?\.m3u8[^\s"\'<>"]*)',
      decoded,
  )
  urls = []
  for item in href_matches + m3u8_matches:
    clean = normalize_url(item)
    if ".m3u8" in clean and clean.startswith("http"):
      urls.append(clean)
  return list(dict.fromkeys(urls))


def fetch_seed_url(cid: int, session: requests.Session) -> str:
  url = API_URL.format(channel_id=cid)
  try:
    resp = session.get(url, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
      return ""
    links = extract_m3u8(resp.text)
    return links[0] if links else ""
  except requests.RequestException:
    return ""


def get_domain_and_token(url: str) -> tuple[str, str]:
  parts = urlsplit(url)
  domain = parts.netloc.lower()
  query_dict = dict(parse_qsl(parts.query, keep_blank_values=True))
  token = query_dict.get("wmsAuthSign", "")
  return domain, token


def apply_token(url: str, token: str) -> str:
  parts = urlsplit(url)
  query_items = parse_qsl(parts.query, keep_blank_values=True)
  new_items = [(k, v) for k, v in query_items if k != "wmsAuthSign"]
  new_items.append(("wmsAuthSign", token))
  new_query = urlencode(new_items)
  return urlunsplit(
      (parts.scheme, parts.netloc, parts.path, new_query, parts.fragment)
  )


def main():
  if not W3U_FILE.exists():
    raise FileNotFoundError(f"ไม่พบไฟล์: {W3U_FILE}")

  playlist = json.loads(W3U_FILE.read_text(encoding="utf-8"))
  stations = playlist.get("stations", [])
  updated = 0

  with requests.Session() as session:
    seed_url = fetch_seed_url(SEED_CHANNEL_ID, session)
    if not seed_url:
      print(f"[FAIL] ดึง token จากช่องตัวล่อ ID {SEED_CHANNEL_ID} ไม่สำเร็จ")
      return

    token_domain, token = get_domain_and_token(seed_url)
    if not token:
      print(f"[FAIL] ไม่พบ wmsAuthSign ในลิงก์ที่ได้จาก ID {SEED_CHANNEL_ID}")
      return

    print(f"[TOKEN] ได้ token จาก ID {SEED_CHANNEL_ID} (โดเมนต้นทาง: {token_domain})")

    for st in stations:
      name = st.get("name", "")
      old_url = st.get("url", "")
      if not old_url.startswith("http"):
        print(f"[SKIP] {name}: url ไม่ถูกต้อง")
        continue

      domain = urlsplit(old_url).netloc.lower()
      if domain != token_domain:
        print(f"[KEEP] {name}: โดเมนไม่ตรง ({domain} != {token_domain})")
        continue

      new_url = apply_token(old_url, token)
      if new_url != old_url:
        st["url"] = new_url
        updated += 1
        print(f"[OK]   {name}: อัปเดต token แล้ว")
      else:
        print(f"[SAME] {name}: token เหมือนเดิม")

  if updated > 0:
    W3U_FILE.write_text(
        json.dumps(playlist, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

  print(f"\nเสร็จสิ้น! อัปเดต {updated}/{len(stations)} ช่อง")


if __name__ == "__main__":
  main()
