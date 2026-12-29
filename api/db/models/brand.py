"""The channel's look that a creator uploads: logos for now (colours and fonts are in
`render/theme.py` until brand setup lands)."""

from sqlalchemy import Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from api.db.base import Base, IdMixin, TimestampMixin


class Logo(IdMixin, TimestampMixin, Base):
    """An uploaded logo. A video shows one in its top-right corner (its render settings say
    which); at most one is the default, for videos that haven't picked. With none, videos show
    the brand's built-in mark."""

    __tablename__ = "logos"
    __table_args__ = (
        Index("uq_logos_default", "is_default", unique=True, postgresql_where=text("is_default")),
    )

    name: Mapped[str]  # the file's name, without its extension
    file_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 of the file
    object_key: Mapped[str]  # logos/<file hash>.<ext> in the media store
    content_type: Mapped[str] = mapped_column(String(32))
    is_default: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
