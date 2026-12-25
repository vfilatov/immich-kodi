### Kodi addon for Immich

How to use:
- Install Immich Server anywhere
- Install this addon from zip file
- Make sure that Immich is accessible from this machine (where you will use addon)
- Open user settings (/user-settings), open API Keys tab and click "New API Key"
Create it and copy to settings of this plugin. Give it "all" permissions, or at least
asset.view, asset.download, album.read and timeline.read: without asset.download the
plugin can only show previews, not original-size photos
- By default photos are shown as Immich previews, which look smoother on a TV than
originals scaled by Kodi. Set the preview size to 4K in Immich
(Administration > Settings > Image Settings > Preview) and run
Generate Thumbnails > All; the default 1440 px looks soft on a 1080p screen
- Paste URL of your server to settings (like http(s)://SERVER:PORT/)

Features:
- Timeline and Videos: months, then a grid of thumbnails labelled with the date
(Videos lists only the months that have videos)
- Albums: in the album menu, "Slideshow", "Slideshow with music" and
"Music for this album..." (a folder, file or playlist; without one the default
music from the add-on settings, Slideshow section, is played)
- Portrait phone videos lying on their side on a Raspberry Pi: set Kodi's
Settings > Player > Videos > PRIME render method to EGL
