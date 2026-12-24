import json
import sys
from datetime import datetime

import xbmc
import xbmcgui
import xbmcplugin

import iso8601
from models import Album, ItemAsset
from utils import (
    API_KEY,
    RAW_SERVER_URL,
    SHARED_ONLY,
    conn,
    can_download,
    get_asset_name,
    get_playback,
    get_playback_mime,
    set_video_duration,
    get_url,
    getThumbUrl,
)

HANDLE = int(sys.argv[1])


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


def album(id):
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

    for i in res:
        if not i.exifInfo.dateTimeOriginal:
            i.exifInfo.dateTimeOriginal = iso8601.parse_date(
                i.fileModifiedAt
            ).strftime("%Y-%m-%dT%H:%M:%S%z")

    items = [
        (
            f"{RAW_SERVER_URL}/api/assets/{asset.id}/original|x-api-key={API_KEY}"
            if asset.type != "IMAGE" and can_download()
            else get_playback(asset.id, asset.type, asset.originalMimeType),
            xbmcgui.ListItem(get_asset_name(asset)),
            False,
        )
        for asset in res
    ]
    for item, asset in zip(items, res):
        item[1].setArt({"thumb": getThumbUrl(asset.id)})
        item[1].setProperty(
            "MimeType",
            (asset.originalMimeType or "video/mp4")
            if asset.type != "IMAGE" and can_download()
            else get_playback_mime(asset),
        )
        set_video_duration(item[1], asset)
        item[1].setDateTime(asset.exifInfo.dateTimeOriginal)
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.addSortMethod(HANDLE, sortMethod=xbmcplugin.SORT_METHOD_DATE)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
