import json
import sys
from datetime import datetime

import xbmc
import xbmcgui
import xbmcplugin

import iso8601
import xbmcaddon
from models import Album, ItemAsset
from utils import (
    API_KEY,
    RAW_SERVER_URL,
    SHARED_ONLY,
    conn,
    get_asset_name,
    get_playback,
    get_playback_mime,
    set_video_duration,
    get_url,
    getThumbUrl,
)

HANDLE = int(sys.argv[1])
ADDON = xbmcaddon.Addon()


def list_albums():
    headers = {
        "Accept": "application/json",
        "User-agent": xbmc.getUserAgent(),
        "x-api-key": API_KEY,
    }
    conn.request("GET", "/api/albums", "", headers)
    res = json.loads(conn.getresponse().read().decode("utf-8"))
    res = [Album.from_api_response(i) for i in res]

    items = [
        (get_url(action="album", id=album.id), xbmcgui.ListItem(album.albumName), True)
        for album in res
    ]
    for item, album in zip(items, res):
        if album.startDate:
            item[1].setDateTime(
                iso8601.parse_date(album.startDate).strftime("%Y-%m-%dT%H:%M:%SZ")
            )
        if album.albumThumbnailAssetId:
            item[1].setArt({"thumb": getThumbUrl(album.albumThumbnailAssetId)})
        item[1].addContextMenuItems([
            (ADDON.getLocalizedString(30023),
             f"RunPlugin({get_url(action='slideshow', id=album.id)})"),
            (ADDON.getLocalizedString(30024),
             f"RunPlugin({get_url(action='slideshow', id=album.id, music='1')})"),
            (ADDON.getLocalizedString(30031),
             f"RunPlugin({get_url(action='album_music', id=album.id, name=album.albumName)})"),
        ])
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_DATE)
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_LABEL)
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def get_album_assets(album_id):
    headers = {
        "Accept": "application/json",
        "User-agent": xbmc.getUserAgent(),
        "x-api-key": API_KEY,
        "Content-Type": "application/json",
    }
    assets = []
    page = 1
    while page:
        conn.request(
            "POST",
            "/api/search/metadata",
            body=json.dumps(
                {
                    "albumIds": [album_id],
                    "page": page,
                    "size": 1000,
                    "withExif": True,
                }
            ),
            headers=headers,
        )
        res = json.loads(conn.getresponse().read().decode("utf-8"))["assets"]
        assets.extend(res["items"])
        page = int(res["nextPage"]) if res.get("nextPage") else None
    return assets


def album(id, images_only=False):
    """List an album. images_only: the listing Kodi's SlideShow() runs over - photos only
    (a video would stop the music) with sortable labels, as SlideShow() sorts by label."""
    xbmcplugin.setContent(HANDLE, "images")

    headers = {
        "Accept": "application/json",
        "User-agent": xbmc.getUserAgent(),
        "x-api-key": API_KEY,
    }
    conn.request("GET", f"/api/albums/{id}", "", headers)
    res = json.loads(conn.getresponse().read().decode("utf-8")).get("assets")
    if res is None:
        # Immich v3+ no longer returns assets with the album
        res = get_album_assets(id)
    res = [ItemAsset.from_api_response(i) for i in res]
    if images_only:
        res = [i for i in res if i.type == "IMAGE"]

    for i in res:
        if not i.exifInfo.dateTimeOriginal:
            i.exifInfo.dateTimeOriginal = iso8601.parse_date(
                i.fileModifiedAt
            ).strftime("%Y-%m-%dT%H:%M:%S%z")

    items = [
        (
            # videos via /video/playback, as in the timeline: it serves Immich's transcoded
            # copy when there is one (upright even if the original only has a rotation
            # flag, which Kodi on a Raspberry Pi ignores), else the original
            get_playback(asset.id, asset.type, asset.originalMimeType),
            xbmcgui.ListItem(
                asset.localDateTime if images_only else get_asset_name(asset)
            ),
            False,
        )
        for asset in res
    ]
    for item, asset in zip(items, res):
        item[1].setArt({"thumb": getThumbUrl(asset.id)})
        item[1].setProperty("MimeType", get_playback_mime(asset))
        if images_only:
            # the URL has no file extension: tell Kodi it is a picture without asking the server
            item[1].setMimeType(get_playback_mime(asset))
            item[1].setContentLookup(False)
        set_video_duration(item[1], asset)
        item[1].setDateTime(asset.exifInfo.dateTimeOriginal)
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_DATE)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
