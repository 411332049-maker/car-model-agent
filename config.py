"""讀取 .env 設定。缺少必要值時直接報錯結束，不帶著空值繼續跑。"""

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)  # 不讓 token 出現在 repr / 日誌
    channel_id: int
    data_dir: Path


def load_config(environ=None, base_dir: Path = PROJECT_DIR) -> Config:
    if environ is None:
        from dotenv import load_dotenv

        load_dotenv(base_dir / ".env")
        environ = os.environ

    token = (environ.get("DISCORD_TOKEN") or "").strip()
    if not token:
        raise ConfigError("請在 .env 設定 DISCORD_TOKEN")
    channel = (environ.get("CHANNEL_ID") or "").strip()
    if not channel.isdigit():
        raise ConfigError("請在 .env 設定 CHANNEL_ID（Discord 頻道 ID，純數字）")
    return Config(token=token, channel_id=int(channel), data_dir=Path(base_dir) / "data")
