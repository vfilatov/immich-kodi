"""Album slideshow, optionally with background music from a folder, file or playlist.

The music is the album's own (chosen from the album menu, kept in album_music.json in
the add-on's data folder) or else the default from the add-on settings.

Run from the album context menu via RunPlugin(...action=slideshow&id=<album>[&music=1]).
Kodi keeps music playing under a picture slideshow, so this starts the music, opens
Kodi's own slideshow over the album's photos, waits until the slideshow is closed and
then stops the music. The music restarts if it runs out before the photos do.
"""
import json

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from utils import get_url

ADDON = xbmcaddon.Addon()
AUDIO_EXTENSIONS = (
    ".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wav", ".wma", ".ape", ".mka",
)
PLAYLIST_EXTENSIONS = (".m3u", ".m3u8", ".pls")
FOLDER_DEPTH = 3  # how deep to look into subfolders of the music folder
OPEN_TIMEOUT = 60  # seconds to wait for the slideshow to appear (a big album lists slowly)
MAX_RESTARTS = 50  # give up on music that keeps failing to play
MUSIC_MASK = "|".join(AUDIO_EXTENSIONS + PLAYLIST_EXTENSIONS)
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ALBUM_MUSIC_FILE = PROFILE.rstrip("/\\") + "/album_music.json"


def log(message):
    xbmc.log(f"[plugin.video.immich] slideshow: {message}", xbmc.LOGINFO)


def audio_files(folder, depth=FOLDER_DEPTH):
    if not folder.endswith(("/", "\\")):
        folder += "/"
    dirs, files = xbmcvfs.listdir(folder)
    result = [folder + f for f in sorted(files, key=str.lower)
              if f.lower().endswith(AUDIO_EXTENSIONS)]
    if depth > 0:
        for d in sorted(dirs, key=str.lower):
            result += audio_files(folder + d, depth - 1)
    return result


def load_album_music():
    try:
        with xbmcvfs.File(ALBUM_MUSIC_FILE) as f:
            data = json.loads(f.read() or "{}")
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_album_music(data):
    xbmcvfs.mkdirs(PROFILE)
    with xbmcvfs.File(ALBUM_MUSIC_FILE, "w") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1))


def is_music_file(path):
    return path.lower().endswith(AUDIO_EXTENSIONS + PLAYLIST_EXTENSIONS)


def music_source(album_id):
    """The album's own music if set, else the file or folder from the settings."""
    return (load_album_music().get(album_id)
            or ADDON.getSetting("music_file") or ADDON.getSetting("music_folder"))


def music_playlist(source):
    """Fill Kodi's music playlist from a file, playlist or folder; returns it."""
    playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
    playlist.clear()
    if source and is_music_file(source):
        if source.lower().endswith(PLAYLIST_EXTENSIONS):
            playlist.load(source)
        else:
            playlist.add(source)
    elif source:
        for path in audio_files(source):
            playlist.add(path)
    if playlist.size() > 1 and ADDON.getSettingBool("music_shuffle"):
        playlist.shuffle()
    log(f"{playlist.size()} track(s) from {source or 'nothing'}")
    return playlist


def now_label(path):
    """ "Now: <path or default music>" (replace, not %, so a translation without %s is safe)"""
    return ADDON.getLocalizedString(30035).replace("%s", path or ADDON.getLocalizedString(30036))


def choose_album_music(album_id, album_name=""):
    """Album menu > Music for this album: pick a folder, file or playlist, or go back
    to the default music from the add-on settings."""
    data = load_album_music()
    current = data.get(album_id, "")
    heading = album_name or ADDON.getLocalizedString(30031)
    now = now_label(current)
    choice = xbmcgui.Dialog().select(f"{heading} - {now}", [
        ADDON.getLocalizedString(30032),
        ADDON.getLocalizedString(30033),
        ADDON.getLocalizedString(30034),
    ])
    if choice == 0:
        default = current if current and not is_music_file(current) else ""
        path = xbmcgui.Dialog().browse(0, heading, "music", "", False, False, default)
    elif choice == 1:
        default = current if is_music_file(current) else ""
        path = xbmcgui.Dialog().browse(1, heading, "music", MUSIC_MASK, False, False, default)
    elif choice == 2:
        path = None
    else:
        return  # cancelled
    if choice in (0, 1) and (not path or path == default):
        return  # browse cancelled or nothing changed
    if path:
        data[album_id] = path
    else:
        data.pop(album_id, None)
    save_album_music(data)
    log(f"album {album_id} music: {path or 'default'}")
    xbmcgui.Dialog().notification(
        heading, now_label(path),
        xbmcgui.NOTIFICATION_INFO, 4000,
    )


def slideshow_active():
    return xbmc.getCondVisibility("Window.IsActive(slideshow)")


def run_slideshow(album_id, music=False):
    monitor = xbmc.Monitor()
    player = xbmc.Player()

    playlist = None
    if music:
        playlist = music_playlist(music_source(album_id))
        if playlist.size():
            player.play(playlist)
        else:
            playlist = None
            xbmcgui.Dialog().notification(
                ADDON.getAddonInfo("name"), ADDON.getLocalizedString(30029),
                xbmcgui.NOTIFICATION_WARNING, 5000,
            )

    album_url = get_url(action="album", id=album_id, images="1")
    xbmc.executebuiltin(f'SlideShow("{album_url}",notrandom)')
    if playlist is None:
        return

    # wait for the slideshow to open, then for it to close
    waited = 0.0
    while not slideshow_active():
        if monitor.waitForAbort(0.2):
            return
        waited += 0.2
        if waited >= OPEN_TIMEOUT:
            log("slideshow did not open, stopping the music")
            player.stop()
            return
    log("slideshow opened")

    silent = 0  # checks in a row with nothing playing; a gap between tracks is shorter
    restarts = 0
    while slideshow_active():
        silent = 0 if player.isPlaying() else silent + 1
        if silent >= 4 and restarts < MAX_RESTARTS:
            log("music ran out, starting it again")
            player.play(playlist)
            silent = 0
            restarts += 1
        if monitor.waitForAbort(0.5):
            return

    log("slideshow closed, stopping the music")
    if player.isPlayingAudio():
        player.stop()
