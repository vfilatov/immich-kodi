from dataclasses import dataclass, fields
from typing import List, Optional, Union


class ApiModel:
    """Base for API models: ignores unknown fields, tolerates missing optional ones."""

    @classmethod
    def from_api_response(cls, data: dict):
        known_fields = {f.name for f in fields(cls)}
        filtered_data = {k: v for k, v in data.items() if k in known_fields}
        unknown = {k: v for k, v in data.items() if k not in known_fields}
        if unknown and "unknown_fields" in known_fields:
            filtered_data["unknown_fields"] = unknown
        return cls(**filtered_data)


@dataclass
class User(ApiModel):
    id: str
    email: Optional[str] = None
    name: Optional[str] = None
    profileImagePath: Optional[str] = None
    avatarColor: Optional[str] = None
    profileChangedAt: Optional[str] = None
    unknown_fields: Optional[dict] = None


@dataclass
class AlbumUser(ApiModel):
    user: User
    role: Optional[str] = None
    unknown_fields: Optional[dict] = None

    def __post_init__(self):
        if isinstance(self.user, dict):
            self.user = User.from_api_response(self.user)


@dataclass
class Album(ApiModel):
    id: str
    albumName: str
    description: Optional[str] = None
    albumThumbnailAssetId: Optional[str] = None
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None
    albumUsers: Optional[List[AlbumUser]] = None
    shared: bool = False
    hasSharedLink: bool = False
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    assetCount: int = 0
    isActivityEnabled: bool = False
    order: Optional[str] = None
    lastModifiedAssetTimestamp: Optional[str] = None
    # Removed in Immich v3, kept for older servers
    ownerId: Optional[str] = None
    owner: Optional[User] = None
    assets: Optional[list] = None
    unknown_fields: Optional[dict] = None

    def __post_init__(self):
        if isinstance(self.owner, dict):
            self.owner = User.from_api_response(self.owner)
        if isinstance(self.albumUsers, list):
            self.albumUsers = [
                AlbumUser.from_api_response(u) if isinstance(u, dict) else u
                for u in self.albumUsers
            ]


@dataclass
class ExifInfo(ApiModel):
    make: Optional[str] = None
    model: Optional[str] = None
    exifImageWidth: Optional[int] = None
    exifImageHeight: Optional[int] = None
    fileSizeInByte: Optional[int] = None
    orientation: Optional[str] = None
    dateTimeOriginal: Optional[str] = None
    modifyDate: Optional[str] = None
    timeZone: Optional[str] = None
    lensModel: Optional[str] = None
    fNumber: Optional[float] = None
    focalLength: Optional[float] = None
    iso: Optional[int] = None
    exposureTime: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    description: Optional[str] = None
    projectionType: Optional[str] = None
    rating: Optional[int] = None
    unknown_fields: Optional[dict] = None


@dataclass
class ItemAsset(ApiModel):
    id: str
    type: str
    originalFileName: str
    fileCreatedAt: str
    fileModifiedAt: str
    localDateTime: str
    originalMimeType: Optional[str] = None
    ownerId: Optional[str] = None
    originalPath: Optional[str] = None
    thumbhash: Optional[str] = None
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None
    isFavorite: bool = False
    isArchived: bool = False
    isTrashed: bool = False
    visibility: Optional[str] = None
    duration: Optional[Union[int, str]] = None  # ms (v3+) or "H:MM:SS.ffffff"
    exifInfo: Optional[ExifInfo] = None
    libraryId: Optional[str] = None
    livePhotoVideoId: Optional[str] = None
    checksum: Optional[str] = None
    isOffline: bool = False
    hasMetadata: bool = True
    isEdited: bool = False
    duplicateId: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    # Removed in newer Immich versions, kept for older servers
    deviceAssetId: Optional[str] = None
    deviceId: Optional[str] = None
    unknown_fields: Optional[dict] = None

    def __post_init__(self):
        if isinstance(self.exifInfo, dict):
            self.exifInfo = ExifInfo.from_api_response(self.exifInfo)
        elif self.exifInfo is None:
            self.exifInfo = ExifInfo()


@dataclass
class TimelineBucket(ApiModel):
    timeBucket: str
    count: int = 0
    unknown_fields: Optional[dict] = None
