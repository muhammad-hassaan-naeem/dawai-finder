from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Ingredient(Base):
    __tablename__ = "ingredients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)  # canonical lowercase INN
    generic_links = relationship(
        "GenericIngredient", back_populates="ingredient", cascade="all, delete-orphan"
    )


class GenericIngredient(Base):
    __tablename__ = "generic_ingredients"
    __table_args__ = (
        UniqueConstraint("generic_id", "ingredient_id", name="uq_generic_ingredient"),
    )

    id = Column(Integer, primary_key=True, index=True)
    generic_id = Column(Integer, ForeignKey("generics.id", ondelete="CASCADE"), nullable=False, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0)
    strength_note = Column(String, nullable=True)  # optional exact component strength (e.g. "500mg")

    generic = relationship("Generic", back_populates="ingredient_links")
    ingredient = relationship("Ingredient", back_populates="generic_links")


class Generic(Base):
    __tablename__ = "generics"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    salt_signature = Column(String, unique=True, nullable=False, index=True)  # sorted INN joined by "+"
    category = Column(String, nullable=False, index=True)
    is_combination = Column(Boolean, nullable=False, default=False)

    ingredient_links = relationship(
        "GenericIngredient",
        back_populates="generic",
        cascade="all, delete-orphan",
        order_by="GenericIngredient.position",
    )
    brands = relationship("Brand", back_populates="generic", cascade="all, delete-orphan")


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (
        UniqueConstraint(
            "generic_id",
            "name",
            "manufacturer",
            "form",
            "strength",
            "release_profile",
            name="uq_brand_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    manufacturer = Column(String, nullable=False)
    form = Column(String, nullable=False)
    strength = Column(String, nullable=False)
    release_profile = Column(String, nullable=False, default="IR")  # IR, XR, SR, ER, CR, DR, MR, ES, DS, EC, LA
    composition_signature = Column(String, nullable=False, index=True)  # canonical salt[:strength] sorted key
    is_combination = Column(Boolean, nullable=False, default=False)
    data_status = Column(String, nullable=False, default="verified")  # "verified" | "needs_review"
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
    above_mrp_flag = Column(Boolean, nullable=False, default=False)
    last_updated = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    brand = relationship("Brand", back_populates="retailer_prices")
