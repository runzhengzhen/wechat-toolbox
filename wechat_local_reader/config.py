"""Keep source code, original databases and private output in separate trees."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path.home() / "Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files"
DEFAULT_DATA = Path.home() / "Library/Application Support/WeChatLocalReader"


def within(path, parent):
    return path == parent or parent in path.parents


def account_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("Invalid account directory name")
    return value


def private_dir(path):
    if path.is_symlink():
        raise ValueError("Private output directories must not be symbolic links")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)
    return path


@dataclass(frozen=True)
class Config:
    source: Path = DEFAULT_SOURCE
    data: Path = DEFAULT_DATA

    def __post_init__(self):
        source = Path(self.source).expanduser().resolve()
        data = Path(self.data).expanduser().resolve()
        if within(data, REPO) or within(REPO, data):
            raise ValueError("Private output must be outside the source-code repository")
        if any((parent / ".git").exists() for parent in (data, *data.parents)):
            raise ValueError("Private output must be outside all Git working trees")
        if within(data, source) or within(source, data):
            raise ValueError("Original WeChat data and derived output must be separate")
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "data", data)

    @classmethod
    def environment(cls):
        return cls(os.environ.get("WLR_SOURCE_DIR", DEFAULT_SOURCE),
                   os.environ.get("WLR_DATA_DIR", DEFAULT_DATA))

    def account_dir(self, account, *, original=False):
        base = self.source if original else self.data
        path = (base / account_name(account)).resolve()
        if path.parent != base:
            raise ValueError("Account directory escapes its configured root")
        return path
