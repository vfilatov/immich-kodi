import http.client
import json
import sys
from datetime import datetime
from urllib.parse import urlencode, urlparse

import xbmc
import xbmcplugin
from xbmcaddon import Addon
from xbmcvfs import translatePath

import iso8601

HANDLE = int(sys.argv[1])

RAW_SERVER_URL = xbmcplugin.getSetting(HANDLE, "immich_url")
SHARED_ONLY = xbmcplugin.getSetting(HANDLE, "shared_only")
ASSET_NAMETYPE = int(xbmcplugin.getSetting(HANDLE, "asset_name"))
# 1 (default): preview, resized by Immich (size set in its Image Settings; 4K suits 1080p
#    and 4K screens). Immich's downscaling smooths sensor noise; Kodi's makes it grainy.
# 0: full size (original for JPEG/PNG/WebP/AVIF, server-made full-size JPEG for HEIC/RAW)
PHOTO_QUALITY = int(xbmcplugin.getSetting(HANDLE, "photo_quality") or 1)
SERVER_URL = urlparse(RAW_SERVER_URL)
API_KEY = xbmcplugin.getSetting(HANDLE, "api_key")
ADDON_PATH = translatePath(Addon().getAddonInfo("path"))
conn = (
    http.client.HTTPSConnection(SERVER_URL.netloc)
    if SERVER_URL.scheme == "https"
    else http.client.HTTPConnection(SERVER_URL.netloc)
)
datelong = xbmc.getRegion("datelong")
timestamp = xbmc.getRegion("time")


# Thanks
# https://github.com/add-ons/plugin.video.vrt.nu/blob/15c545d16a26c9d601c424cc29e4ff8e0f7b25df/resources/lib/kodiutils.py#L388
def kodi_version():
    """Returns full Kodi version as string"""
    return xbmc.getInfoLabel("System.BuildVersion").split(" ")[0]


def kodi_version_major():
    """Returns major Kodi version as integer"""
    return int(kodi_version().split(".")[0])


workaround = (
    xbmc.getCondVisibility("System.Platform.Android") and kodi_version_major() > 20
)


def strftime_polyfill(dt: datetime, fmt: str):
    if workaround and "%-d" in fmt:
        fmt = fmt.replace("%-d", dt.strftime("%d").lstrip("0"))
    return dt.strftime(fmt)


def duration_seconds(duration):
    """Immich v3 returns milliseconds (int), older versions "H:MM:SS.ffffff"."""
    if duration is None or duration == "":
        return 0
    if isinstance(duration, (int, float)):
        return int(duration / 1000)
    try:
        h, m, sec = str(duration).split(":")
        return int(int(h) * 3600 + int(m) * 60 + float(sec))
    except ValueError:
        return 0


def format_duration(seconds):
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def get_asset_name(asset):
    if ASSET_NAMETYPE == 1:
        name = asset.originalFileName
    else:
        name = strftime_polyfill(
            iso8601.parse_date(asset.localDateTime), datelong + " " + timestamp
        )
    if asset.type == "VIDEO":
        seconds = duration_seconds(asset.duration)
        if seconds:
            name += f" ({format_duration(seconds)})"
    return name


def set_video_duration(list_item, asset):
    """Expose video length to Kodi skins (duration column / info panel)."""
    if asset.type != "VIDEO":
        return
    seconds = duration_seconds(asset.duration)
    if not seconds:
        return
    try:
        list_item.getVideoInfoTag().setDuration(seconds)  # Kodi 20+
    except AttributeError:
        list_item.setInfo("video", {"duration": seconds})


def jsonrpc(*args, **kwargs):
    """Perform JSONRPC calls"""
    from json import dumps, loads

    # We do not accept both args and kwargs
    if args and kwargs:
        return None

    # Process a list of actions
    if args:
        for idx, cmd in enumerate(args):
            if cmd.get("id") is None:
                cmd.update(id=idx)
            if cmd.get("jsonrpc") is None:
                cmd.update(jsonrpc="2.0")
        return loads(xbmc.executeJSONRPC(dumps(args)))

    # Process a single action
    if kwargs.get("id") is None:
        kwargs.update(id=0)
    if kwargs.get("jsonrpc") is None:
        kwargs.update(jsonrpc="2.0")
    return loads(xbmc.executeJSONRPC(dumps(kwargs)))


def get_global_setting(key):
    """Get a Kodi setting"""
    result = jsonrpc(method="Settings.GetSettingValue", params={"setting": key})
    return result.get("result", {}).get("value")


def set_locale():
    """Load the proper locale for date strings, only once"""
    if hasattr(set_locale, "cached"):
        return getattr(set_locale, "cached")
    from locale import LC_ALL, Error, setlocale

    locale_lang = get_global_setting("locale.language").split(".")[-1]
    locale_lang = locale_lang[:-2] + locale_lang[-2:].upper()
    # NOTE: setlocale() only works if the platform supports the Kodi configured locale
    try:
        setlocale(LC_ALL, locale_lang)
    except (Error, ValueError):
        if locale_lang != "en_GB":
            set_locale.cached = False
            return False
    set_locale.cached = True
    return True


# Originals Immich serves as they are for size=fullsize; Kodi can decode these.
WEB_IMAGE_MIME_TYPES = {
    "image/avif", "image/bmp", "image/gif", "image/jpeg", "image/png", "image/apng", "image/webp",
}


def can_download():
    """Whether the API key may fetch originals (/original needs asset.download, not just
    asset.view). Asked once per plugin call; if unknown, assume not, so photos still show."""
    if not hasattr(can_download, "cached"):
        allowed = False
        try:
            conn.request("GET", "/api/api-keys/me", headers={
                "Accept": "application/json",
                "User-agent": xbmc.getUserAgent(),
                "x-api-key": API_KEY,
            })
            response = conn.getresponse()
            body = response.read()
            if response.status == 200:
                permissions = json.loads(body.decode("utf-8")).get("permissions") or []
                allowed = "all" in permissions or "asset.download" in permissions
        except (OSError, http.client.HTTPException, ValueError):
            pass
        if not allowed:
            xbmc.log("[plugin.video.immich] API key has no asset.download permission: "
                     "showing previews instead of full-size photos", xbmc.LOGWARNING)
        can_download.cached = allowed
    return can_download.cached


def full_size_images():
    return PHOTO_QUALITY == 0 and can_download()


def get_playback(id, type=None, mime=None):
    if type == "IMAGE":
        if full_size_images():
            if mime in WEB_IMAGE_MIME_TYPES:
                # what size=fullsize would redirect to, fetched directly
                return f"{RAW_SERVER_URL}/api/assets/{id}/original|x-api-key={API_KEY}"
            # HEIC, RAW etc.: full-size JPEG if enabled on the server, otherwise the preview
            size = "fullsize"
        else:
            size = "preview"
        return f"{RAW_SERVER_URL}/api/assets/{id}/thumbnail?size={size}|x-api-key={API_KEY}"
    else:
        return f"{RAW_SERVER_URL}/api/assets/{id}/video/playback|x-api-key={API_KEY}"


def get_playback_mime(asset):
    """MIME type of what get_playback() returns, for ListItem's MimeType property."""
    mime = asset.originalMimeType or ""
    if asset.type == "IMAGE":
        if mime in WEB_IMAGE_MIME_TYPES and full_size_images():
            return mime
        return "image/jpeg"
    return mime or "video/mp4"



def get_url(**kwargs):
    """
    Create a URL for calling the plugin recursively from the given set of keyword arguments.

    :param kwargs: "argument=value" pairs
    :return: plugin call URL
    :rtype: str
    """
    return "{}?{}".format(sys.argv[0], urlencode(kwargs))


def getThumbUrl(id):
    return f"{RAW_SERVER_URL}/api/assets/{id}/thumbnail|x-api-key={API_KEY}"
