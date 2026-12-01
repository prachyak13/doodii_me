import json
from pathlib import Path
import re
import requests

NAME_TO_ID = {
    "truesport_1": 1144,
    "truesport_2": 1143,
    "truesport_3": 1142,
    "truesport_5": 1140,
    "truesport_7": 1139,
    "bein_1": 1744,
    "bein_2": 1150,
    "bein_3": 1755,
    "spotv_1": 1131,
    "spotv_2": 1130,
    "premierfootball_3": 1586,
    "trueflim_1": 1505,
    "trueflim_2": 1506,
}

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


def fetch_channel_url(cid: int, session: requests.Session) -> str:
  url = API_URL.format(channel_id=cid)
  try:
    resp = session.get(url, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
      return ""
    links = extract_m3u8(resp.text)
    return links[0] if links else ""
  except requests.RequestException:
    return ""


def main():
  if not W3U_FILE.exists():
    raise FileNotFoundError(f"ไม่พบไฟล์: {W3U_FILE}")

  playlist = json.loads(W3U_FILE.read_text(encoding="utf-8"))
  stations = playlist.get("stations", [])
  updated = 0

  with requests.Session() as session:
    for st in stations:
      name = st.get("name", "")
      cid = NAME_TO_ID.get(name)
      if not cid:
        print(f"[SKIP] {name}: ไม่พบ ID")
        continue

      new_url = fetch_channel_url(cid, session)
      if new_url and new_url != st.get("url"):
        st["url"] = new_url
        updated += 1
        print(f"[OK]   {name} (ID {cid}): อัปเดต url ใหม่แล้ว")
      elif new_url:
        print(f"[SAME] {name} (ID {cid}): url เหมือนเดิม")
      else:
        print(f"[KEEP] {name} (ID {cid}): ดึงไม่สำเร็จ คง url เดิม")

  if updated > 0:
    W3U_FILE.write_text(
        json.dumps(playlist, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

  print(f"\nเสร็จสิ้น! อัปเดต {updated}/{len(stations)} ช่อง")


if __name__ == "__main__":
  main()
