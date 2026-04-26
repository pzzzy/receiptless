from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, JSON, Boolean
from sqlalchemy.orm import DeclarativeBase, sessionmaker
import datetime

SQLALCHEMY_DATABASE_URL = "sqlite:///./pos_system.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    price = Column(Float)
    icon = Column(String)  # For UI
    quantity_on_hand = Column(Integer, default=100)  # Basic inventory tracking
    is_taxable = Column(Boolean, default=True)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_uuid = Column(String, unique=True, index=True)  # For return barcode
    order_callout_id = Column(String)  # 2-char ID like "A1"
    customer_name = Column(String, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    subtotal = Column(Float)
    tax = Column(Float)
    total = Column(Float)
    items_data = Column(JSON)  # Store snapshot of items sold


def init_db():
    Base.metadata.create_all(bind=engine)

    # Add default items if none exist
    db = SessionLocal()
    try:
        if db.query(Item).count() == 0:
            default_items = [
                Item(name="Neural Espresso", price=4.50, icon="☕"),
                Item(name="Synth-Croissant", price=6.25, icon="🥐"),
                Item(name="Cyber-Matcha", price=7.00, icon="🍵"),
                Item(name="Gravity Muffin", price=5.50, icon="🧁"),
                Item(name="Quantum Toast", price=8.50, icon="🍞"),
                Item(name="Neon Cookie", price=3.75, icon="🍪"),
                Item(name="Oat Milk Up", price=1.50, icon="🥛"),
                Item(name="Digital Water", price=2.00, icon="💧"),
            ]
            db.add_all(default_items)
            db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
