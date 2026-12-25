"""Timeline: months, then one month as a grid of thumbnails labelled with their date.

Photos: months from /timeline/buckets. Videos: only months that have videos, found
with one paged search for videos. A month's contents come from one /timeline/bucket
request (ids, type, capture time and duration of every asset in it).
"""
import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

import xbmc
import xbmcgui
import xbmcplugin

import iso8601
from utils import (
    API_KEY,
    ASSET_NAMETYPE,
    conn,
    format_duration,
    get_playback,
    get_url,
    getThumbUrl,
)

HANDLE = int(sys.argv[1])
LABEL_DATE_FORMAT = "%Y-%m-%d"


def headers():
    return {
        "Accept": "application/json",
        "User-agent": xbmc.getUserAgent(),
        "x-api-key": API_KEY,
        "Content-Type": "application/json",
    }


def api_get(path):
    conn.request("GET", path, "", headers())
    return json.loads(conn.getresponse().read().decode("utf-8"))


def api_post(path, body):
    conn.request("POST", path, body=json.dumps(body), headers=headers())
    return json.loads(conn.getresponse().read().decode("utf-8"))


def last_day_of_month(any_day):
    next_month = any_day.replace(day=28) + timedelta(days=4)
    return next_month - timedelta(days=next_month.day)


def month_label(year, month, count):
    # Kodi's own month names (strings 21-32), so they follow Kodi's language
    return f"{xbmc.getLocalizedString(20 + month)} {year} ({count})"


def month_item(bucket, year, month, count, video):
    params = {"action": "time", "id": bucket}
    if video:
        params["video"] = "1"
    li = xbmcgui.ListItem(month_label(year, month, count))
    li.setDateTime(last_day_of_month(date(year, month, 1)).strftime("%Y-%m-%dT00:00:00Z"))
    return get_url(**params), li, True


def buckets():
    """[(bucket id as the server names it, year, month, count)], newest first."""
    result = []
    for b in api_get("/api/timeline/buckets?size=MONTH"):
        day = datetime.fromisoformat(b["timeBucket"][:10])
        result.append((b["timeBucket"], day.year, day.month, b.get("count", 0)))
    return result


def video_months():
    """{(year, month): number of videos}, from a search over all videos."""
    # "type" and "page" are deprecated since Immich v3.2 (in favour of "filter" and
    # "cursor") but still work, and older servers know nothing else
    counts = Counter()
    body = {"type": "VIDEO", "visibility": "timeline", "page": 1, "size": 1000}
    for _ in range(1000):  # at most a million videos; guards against a paging loop
        res = api_post("/api/search/metadata", body)["assets"]
        for item in res["items"]:
            local = item.get("localDateTime") or item.get("fileCreatedAt") or ""
            if len(local) >= 7:
                counts[(int(local[:4]), int(local[5:7]))] += 1
        if res.get("nextCursor"):
            body.pop("page", None)
            body["cursor"] = res["nextCursor"]
        elif res.get("nextPage"):
            body["page"] = int(res["nextPage"])
        else:
            break
    return counts


def timeline(video):
    xbmcplugin.setContent(HANDLE, "files")
    all_buckets = buckets()
    if video:
        counts = video_months()
        items = [month_item(b, y, m, counts[(y, m)], True)
                 for b, y, m, _ in all_buckets if counts.get((y, m))]
    else:
        items = [month_item(b, y, m, n, False) for b, y, m, n in all_buckets]
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_UNSORTED)
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_DATE)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


class Entry:
    """One asset of a bucket. local: capture time where it was taken (naive)."""

    def __init__(self, id, is_image, utc, local, duration):
        self.id, self.is_image, self.utc, self.local, self.duration = (
            id, is_image, utc, local, duration)


def bucket_entries(bucket):
    data = api_get("/api/timeline/bucket?" + urlencode({"size": "MONTH", "timeBucket": bucket}))
    n = len(data["id"])

    def column(name, default=None):
        values = data.get(name)
        return values if isinstance(values, list) and len(values) == n else [default] * n

    is_image, created, offset = column("isImage", True), column("fileCreatedAt"), column("localOffsetHours", 0)
    duration, trashed = column("duration"), column("isTrashed", False)
    entries = []
    for i, asset_id in enumerate(data["id"]):
        if trashed[i] or not created[i]:
            continue
        utc = iso8601.parse_date(created[i])
        utc = utc.replace(tzinfo=None) - (utc.utcoffset() or timedelta())
        local = utc + timedelta(hours=offset[i] or 0)
        entries.append(Entry(asset_id, bool(is_image[i]), utc, local, duration[i]))
    entries.sort(key=lambda e: e.local, reverse=True)
    return entries


def original_names(entries):
    """Only for the "original file name" label setting: one request per asset."""
    names = {}
    for e in entries:
        try:
            names[e.id] = api_get("/api/assets/" + e.id).get("originalFileName") or ""
        except (OSError, ValueError):
            names[e.id] = ""
    return names


def asset_item(e, name=None):
    label = name or e.local.strftime(LABEL_DATE_FORMAT)
    seconds = int(e.duration / 1000) if isinstance(e.duration, (int, float)) else 0
    if not e.is_image and seconds:
        label += f" ({format_duration(seconds)})"
    li = xbmcgui.ListItem(label)
    li.setArt({"thumb": getThumbUrl(e.id)})
    li.setProperty("MimeType", "image/jpeg" if e.is_image else "video/mp4")
    li.setDateTime(e.utc.strftime("%Y-%m-%dT%H:%M:%SZ"))
    if not e.is_image and seconds:
        try:
            li.getVideoInfoTag().setDuration(seconds)  # Kodi 20+
        except AttributeError:
            li.setInfo("video", {"duration": seconds})
    return get_playback(e.id, "IMAGE" if e.is_image else "VIDEO"), li, False


def time(bucket, video):
    """One month as a grid of thumbnails, newest first; video: only its videos."""
    xbmcplugin.setContent(HANDLE, "images")
    entries = bucket_entries(bucket)
    if video:
        entries = [e for e in entries if not e.is_image]
    names = original_names(entries) if ASSET_NAMETYPE == 1 else {}
    items = [asset_item(e, names.get(e.id)) for e in entries]

    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_UNSORTED)
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_DATE)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
