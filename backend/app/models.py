from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Generic(Base):
    __tablename__ = "generics"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    category = Column(String, nullable=False)
    brands = relationship("Brand", back_populates="generic", cascade="all, delete-orphan")


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (
        UniqueConstraint(
            "generic_id", "name", "manufacturer", "form", "strength",
            name="uq_brand_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    manufacturer = Column(String, nullable=False)
    form = Column(String, nullable=False)
    strength = Column(String, nullable=False)
    mrp_pkr = Column(Float, nullable=False)
    generic_id = Column(Integer, ForeignKey("generics.id", ondelete="CASCADE"), nullable=False, index=True)
    generic = relationship("Generic", back_populates="brands")
    retailer_prices = relationship("RetailerPrice", back_populates="brand", cascade="all, delete-orphan")


class RetailerPrice(Base):
    __tablename__ = "retailer_prices"
    __table_args__ = (
        UniqueConstraint("brand_id", "retailer", name="uq_brand_retailer"),
    )

    id = Column(Integer, primary_key=True, index=True)
    brand_id = Column(Integer, ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True)
    retailer = Column(String, nullable=False)
    price_pkr = Column(Float, nullable=False)
    last_updated = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    brand = relationship("Brand", back_populates="retailer_prices")
