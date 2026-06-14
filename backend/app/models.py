from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class Generic(Base):
    __tablename__ = "generics"
    id       = Column(Integer, primary_key=True, index=True)
    name     = Column(String, unique=True, nullable=False, index=True)
    category = Column(String, nullable=False)
    brands   = relationship("Brand", back_populates="generic")


class Brand(Base):
    __tablename__ = "brands"
    id           = Column(Integer, primary_key=True, index=True)
    name         = Column(String, nullable=False, index=True)
    manufacturer = Column(String, nullable=False)
    form         = Column(String, nullable=False)
    strength     = Column(String, nullable=False)
    mrp_pkr      = Column(Float, nullable=False)
    generic_id   = Column(Integer, ForeignKey("generics.id"), nullable=False)
    generic          = relationship("Generic", back_populates="brands")
    retailer_prices  = relationship("RetailerPrice", back_populates="brand")


class RetailerPrice(Base):
    __tablename__ = "retailer_prices"
    id           = Column(Integer, primary_key=True, index=True)
    brand_id     = Column(Integer, ForeignKey("brands.id"), nullable=False)
    retailer     = Column(String, nullable=False)
    price_pkr    = Column(Float, nullable=False)
    last_updated = Column(DateTime, default=datetime.utcnow)
    brand        = relationship("Brand", back_populates="retailer_prices")
