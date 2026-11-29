"""Configuração de desenvolvimento local da API REST."""

from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
from os import environ
from typing import TYPE_CHECKING, Self
from urllib.parse import urlsplit

from src.api.contracts import AnalysisMode

if TYPE_CHECKING:
    from src.models.temporal_grid import TemporalMode

MAX_UPLOAD_BYTES = 100 * 1024**2
MAX_VIDEO_SECONDS = 30
LOCAL_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173")
LAN_NETWORKS = tuple(IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def local_host(value: str) -> bool:
    if value == "localhost":
        return True
    try:
        address = IPv4Address(value)
    except ValueError:
        return False
    return address.is_loopback or any(address in network for network in LAN_NETWORKS)


def local_origin(value: str) -> bool:
    try:
        origin = urlsplit(value)
        return (
            origin.scheme in {"http", "https"}
            and local_host(origin.hostname or "")
            and origin.port is not None
            and 1 <= origin.port <= 65535
            and value == f"{origin.scheme}://{origin.hostname}:{origin.port}"
        )
    except ValueError:
        return False


@dataclass(frozen=True, slots=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: tuple[str, ...] = LOCAL_ORIGINS
    mode: AnalysisMode = "real"
    max_upload_bytes: int = MAX_UPLOAD_BYTES
    max_video_seconds: int = MAX_VIDEO_SECONDS
    temporal_mode: "TemporalMode" = "grid30"
    static_dir: str | None = None  # build do React servido em "/" (modo uma porta)

    def __post_init__(self) -> None:
        if not local_host(self.host) or not 1 <= self.port <= 65535:
            raise ValueError("Configure API_HOST como endereço local específico e API_PORT de 1 a 65535.")
        if not self.cors_origins or not all(local_origin(origin) for origin in self.cors_origins):
            raise ValueError("API_CORS_ORIGINS exige origens locais explícitas com porta.")
        if self.mode not in {"real", "demo"}:
            raise ValueError("ANALYSIS_MODE deve ser real ou demo.")
        if self.temporal_mode not in {"grid30", "strict"}:
            raise ValueError("TEMPORAL_MODE deve ser grid30 ou strict.")
        if not 0 < self.max_upload_bytes <= MAX_UPLOAD_BYTES:
            raise ValueError("MAX_UPLOAD_BYTES deve estar entre 1 byte e 100 MiB.")
        if not 0 < self.max_video_seconds <= MAX_VIDEO_SECONDS:
            raise ValueError("MAX_VIDEO_SECONDS deve estar entre 1 e 30.")

    @classmethod
    def from_env(cls) -> Self:
        return cls(
            host=environ.get("API_HOST", "127.0.0.1"),
            port=int(environ.get("API_PORT", "8000")),
            cors_origins=tuple(origin.strip() for origin in environ.get("API_CORS_ORIGINS", ",".join(LOCAL_ORIGINS)).split(",")),
            mode=environ.get("ANALYSIS_MODE", "real"),
            max_upload_bytes=int(environ.get("MAX_UPLOAD_BYTES", str(MAX_UPLOAD_BYTES))),
            max_video_seconds=int(environ.get("MAX_VIDEO_SECONDS", str(MAX_VIDEO_SECONDS))),
            temporal_mode=environ.get("TEMPORAL_MODE", "grid30"),
            static_dir=environ.get("FRONTEND_DIST") or None,
        )
