import datetime
import json
import os
import uuid

from fastapi import FastAPI, HTTPException, Depends, Response, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional
from sqlalchemy.orm import Session

import database
from receipt_gen import print_transaction, generate_full_receipt_image

# Resolve paths relative to this file, not CWD
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(_APP_DIR, "pos_settings.json")

# Initialize DB
database.init_db()

app = FastAPI(title="Retail OS — POS System")


@app.middleware("http")
async def check_setup(request: Request, call_next):
    """Redirect to setup wizard if settings have never been saved."""
    # Allow setup page, its API calls, and all static assets through
    path = request.url.path
    allowed_prefixes = ("/setup", "/api/setup/", "/api/settings", "/static/")

    if not os.path.exists(SETTINGS_FILE):
        is_allowed = any(path.startswith(prefix) for prefix in allowed_prefixes)
        if not is_allowed and (path == "/" or path.endswith(".html")):
            return RedirectResponse(url="/setup")

    response = await call_next(request)
    return response


@app.get("/setup")
async def serve_setup():
    return RedirectResponse(url="/static/setup.html")


# --- Settings ---

DEFAULT_SETTINGS = {
    "printer_ip": "",
    "tax_rate": 6.25,
    "store_info": {
        "name": "MODERN RETAIL",
        "tagline": "ELEGANCE IN EVERY TRANSACTION",
        "address": "123 DESIGNER LANE, NY",
        "website": "https://premium-pos.com",
        "footer": "THANK YOU FOR SHOPPING WITH US",
    },
}


def load_settings():
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)


# --- Pydantic Models ---


class StoreInfo(BaseModel):
    name: str
    tagline: str = ""
    address: str = ""
    website: str = ""
    footer: str = ""


class SettingsUpdate(BaseModel):
    printer_ip: str = ""
    tax_rate: float = 6.25
    store_info: StoreInfo


class CartItem(BaseModel):
    name: str
    price: float
    quantity: int = 1
    note: Optional[str] = None
    is_taxable: bool = True


class Transaction(BaseModel):
    items: List[CartItem]
    subtotal: float
    tax: float
    tax_rate: float
    total: float
    customer_name: Optional[str] = None


# --- Helpers ---


def generate_order_id(db: Session):
    """Generate a 2-char order callout ID (A1–Z9) based on today's transaction count."""
    today = datetime.datetime.now(datetime.UTC).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    count = (
        db.query(database.Transaction)
        .filter(database.Transaction.timestamp >= today)
        .count()
    )

    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    prefix = letters[(count // 9) % 26]
    suffix = (count % 9) + 1
    return f"{prefix}{suffix}"


# --- API Routes ---


@app.get("/api/items")
async def get_items(db: Session = Depends(database.get_db)):
    return db.query(database.Item).all()


@app.get("/api/transactions/{trx_id}")
async def get_transaction(trx_id: str, db: Session = Depends(database.get_db)):
    transaction = (
        db.query(database.Transaction)
        .filter(database.Transaction.transaction_uuid == trx_id.upper())
        .first()
    )
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    settings = load_settings()

    import base64
    from io import BytesIO

    totals = {
        "subtotal": transaction.subtotal,
        "tax": transaction.tax,
        "tax_rate": settings.get("tax_rate", 6.25),
        "total": transaction.total,
    }

    img = generate_full_receipt_image(
        settings["store_info"],
        transaction.items_data,
        totals,
        transaction.transaction_uuid,
        transaction.order_callout_id,
        transaction.customer_name,
    )
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")

    result = {
        c.name: getattr(transaction, c.name) for c in transaction.__table__.columns
    }
    result["receipt_image"] = img_str

    return result


@app.post("/api/reprint/{trx_id}")
async def reprint_transaction(trx_id: str, db: Session = Depends(database.get_db)):
    transaction = (
        db.query(database.Transaction)
        .filter(database.Transaction.transaction_uuid == trx_id.upper())
        .first()
    )
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    settings = load_settings()
    totals = {
        "subtotal": transaction.subtotal,
        "tax": transaction.tax,
        "tax_rate": settings.get("tax_rate", 6.25),
        "total": transaction.total,
    }

    print_success, print_message, _ = print_transaction(
        settings["store_info"],
        transaction.items_data,
        totals,
        trx_id=transaction.transaction_uuid,
        order_id=transaction.order_callout_id,
        customer_name=transaction.customer_name,
        is_reprint=True,
    )

    return {
        "status": "success" if print_success else "partial_success",
        "message": print_message,
        "transaction_id": trx_id,
        "print_status": print_success,
    }


@app.get("/api/download/{trx_id}")
async def download_receipt(trx_id: str, db: Session = Depends(database.get_db)):
    transaction = (
        db.query(database.Transaction)
        .filter(database.Transaction.transaction_uuid == trx_id.upper())
        .first()
    )
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    settings = load_settings()
    totals = {
        "subtotal": transaction.subtotal,
        "tax": transaction.tax,
        "tax_rate": settings.get("tax_rate", 6.25),
        "total": transaction.total,
    }

    img = generate_full_receipt_image(
        settings["store_info"],
        transaction.items_data,
        totals,
        transaction.transaction_uuid,
        transaction.order_callout_id,
        transaction.customer_name,
    )

    from io import BytesIO

    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_bytes = buffered.getvalue()

    date_str = transaction.timestamp.strftime("%Y%m%d")
    filename = f"receipt_{date_str}_{transaction.transaction_uuid}.png"

    return Response(
        content=img_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/settings")
async def get_settings():
    return load_settings()


@app.post("/api/settings")
async def update_settings(settings: SettingsUpdate):
    save_settings(settings.model_dump())
    return {"status": "success", "settings": settings.model_dump()}


@app.get("/api/setup/detect-usb")
async def detect_usb():
    import usb.core

    VENDOR_ID = 0x0483
    PRODUCT_ID = 0x5720
    dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
    return {"detected": dev is not None}


@app.post("/api/setup/test-print")
async def test_print(info: StoreInfo):
    """Print a test receipt using the store info from the setup wizard."""
    totals = {
        "subtotal": 100.00,
        "tax": 6.25,
        "tax_rate": 6.25,
        "total": 106.25,
    }
    items = [
        {
            "name": "Alignment Test Item",
            "price": 100.00,
            "quantity": 1,
            "note": "Testing emojis: 🚀✨💎",
        }
    ]

    success, message, _ = print_transaction(
        info.model_dump(),
        items,
        totals,
        trx_id="TEST-WIZARD",
        order_id="W1",
    )
    return {"success": success, "message": message}


@app.post("/api/print")
async def print_receipt(
    transaction: Transaction, db: Session = Depends(database.get_db)
):
    settings = load_settings()

    # Generate unique IDs
    trx_id = str(uuid.uuid4()).split("-")[0].upper()
    order_id = generate_order_id(db)

    # Build clean totals dict
    totals = {
        "subtotal": transaction.subtotal,
        "tax": transaction.tax,
        "tax_rate": transaction.tax_rate,
        "total": transaction.total,
    }

    # Serialize items for storage and printing
    items_list = [item.model_dump() for item in transaction.items]

    # Save to Database
    db_trx = database.Transaction(
        transaction_uuid=trx_id,
        order_callout_id=order_id,
        customer_name=transaction.customer_name,
        subtotal=transaction.subtotal,
        tax=transaction.tax,
        total=transaction.total,
        items_data=items_list,
    )
    db.add(db_trx)

    # Update Inventory
    for item_data in transaction.items:
        db_item = (
            db.query(database.Item)
            .filter(database.Item.name == item_data.name)
            .first()
        )
        if db_item:
            db_item.quantity_on_hand -= item_data.quantity

    db.commit()

    # Print (gracefully handle failures)
    print_success, print_message, print_b64 = print_transaction(
        settings["store_info"],
        items_list,
        totals,
        trx_id=trx_id,
        order_id=order_id,
        customer_name=transaction.customer_name,
    )

    return {
        "status": "success" if print_success else "partial_success",
        "message": print_message,
        "transaction_id": trx_id,
        "order_id": order_id,
        "print_status": print_success,
        "receipt_image": print_b64,
    }


# Serve static files
_static_dir = os.path.join(_APP_DIR, "static")
if not os.path.exists(_static_dir):
    os.makedirs(_static_dir)

app.mount("/", StaticFiles(directory=_static_dir, html=True), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
