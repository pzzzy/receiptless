import base64
import datetime
import os
import platform
import random
import time
from io import BytesIO

import barcode
from barcode.writer import ImageWriter
import qrcode
from escpos.printer import Dummy, Usb
from PIL import Image, ImageDraw, ImageFont
from pilmoji import Pilmoji
import usb.core

# Constants
PRINTER_WIDTH_DOTS = 576
CHARS_PER_LINE_A = 48
CHARS_PER_LINE_B = 64


def _resolve_font_paths():
    """Resolve system font paths based on the current platform."""
    system = platform.system()

    if system == "Darwin":
        # macOS
        candidates_regular = [
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/System/Library/Fonts/Arial Unicode.ttf",
            "/Library/Fonts/Arial Unicode MS.ttf",
        ]
        candidates_mono = [
            "/System/Library/Fonts/Supplemental/Courier New.ttf",
            "/System/Library/Fonts/Courier New.ttf",
        ]
    elif system == "Windows":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        candidates_regular = [
            os.path.join(windir, "Fonts", "arialuni.ttf"),
            os.path.join(windir, "Fonts", "arial.ttf"),
            os.path.join(windir, "Fonts", "segoeui.ttf"),
        ]
        candidates_mono = [
            os.path.join(windir, "Fonts", "cour.ttf"),
            os.path.join(windir, "Fonts", "consola.ttf"),
        ]
    else:
        # Linux / other
        candidates_regular = [
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
        candidates_mono = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
        ]

    regular = None
    for path in candidates_regular:
        if os.path.isfile(path):
            regular = path
            break

    mono = None
    for path in candidates_mono:
        if os.path.isfile(path):
            mono = path
            break

    return regular, mono


_RESOLVED_REGULAR, _RESOLVED_MONO = _resolve_font_paths()

# Font paths — resolved at import time, with fallback to Pillow default
FONT_REGULAR = _RESOLVED_REGULAR
FONT_BOLD = _RESOLVED_REGULAR  # Same font (no separate bold variant on most systems)
FONT_MONO = _RESOLVED_MONO


def get_font(path, size):
    """Load a TrueType font, falling back to Pillow's built-in default."""
    if path is None:
        return ImageFont.load_default()
    try:
        return ImageFont.truetype(path, size)
    except (OSError, IOError):
        return ImageFont.load_default()


def generate_barcode_image(data, width=576, height=100):
    """Generate a CODE39 barcode as a 1-bit PIL Image."""
    try:
        CODE39 = barcode.get_barcode_class("code39")
        writer = ImageWriter()
        code = CODE39(data, writer=writer, add_checksum=False)
        options = {
            "module_width": 0.3,
            "module_height": 15.0,
            "quiet_zone": 1.0,
            "font_size": 10,
            "text_distance": 5.0,
            "background": "white",
            "foreground": "black",
            "write_text": False,
        }

        fp = BytesIO()
        code.write(fp, options)
        fp.seek(0)
        img = Image.open(fp).convert("1")

        # Scale to desired size
        wpercent = width / float(img.size[0])
        hsize = int(float(img.size[1]) * wpercent)
        if hsize > height:
            hsize = height
        img = img.resize((width, hsize), Image.Resampling.LANCZOS)
        img = img.point(lambda x: 0 if x < 128 else 1, "1")
        return img
    except Exception as e:
        print(f"Barcode error: {e}")
        return Image.new("1", (width, height), color=1)


def generate_qr_image(data, size=150):
    """Generate a QR code as a 1-bit PIL Image."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=0,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("1")
    img = img.resize((size, size), Image.Resampling.NEAREST)
    return img


def draw_text_right_align(pilmoji_obj, x_right, y, text, font, fill=(0, 0, 0)):
    """Draw text right-aligned at x_right."""
    bbox = pilmoji_obj.draw.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    pilmoji_obj.text((x_right - w, y), text, fill=fill, font=font)


def get_scaled_font(text, initial_font_path, initial_size, max_width):
    """Reduces font size until the text fits within max_width."""
    size = initial_size
    font = get_font(initial_font_path, size)
    temp_img = Image.new("1", (1, 1))
    temp_draw = ImageDraw.Draw(temp_img)
    while size > 12:
        bbox = temp_draw.textbbox((0, 0), text, font=font)
        w = bbox[2] - bbox[0]
        if w <= max_width:
            break
        size -= 2
        font = get_font(initial_font_path, size)
    return font


def generate_full_receipt_image(
    store_info, items, totals, trx_id, order_id, customer_name, is_reprint=False
):
    """Generates the entire receipt as a single PIL Image."""
    width = PRINTER_WIDTH_DOTS

    # Calculate approximate height — oversized canvas, cropped at the end
    est_height = 3000 + (len(items) * 120)
    # Use RGB mode for Pilmoji to work correctly with color emojis
    img = Image.new("RGB", (width, est_height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    with Pilmoji(img) as pilmoji:
        y = 0
        padding = 20

        if is_reprint:
            reprint_str = f"*** REPRINTED ON {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ***"
            font_reprint = get_scaled_font(reprint_str, FONT_BOLD, 22, width - 40)
            bbox = draw.textbbox((0, 0), reprint_str, font=font_reprint)
            pilmoji.text(
                ((width - (bbox[2] - bbox[0])) / 2, y + 10),
                reprint_str,
                fill=(0, 0, 0),
                font=font_reprint,
            )
            y += 40

        # --- HEADER ---
        store_name = store_info.get("name", "RETAIL OS").upper()
        draw.rectangle([0, y, width, y + 100], fill=(0, 0, 0))
        font_store = get_scaled_font(store_name, FONT_BOLD, 55, width - 40)
        bbox = draw.textbbox((0, 0), store_name, font=font_store)
        pilmoji.text(
            (
                (width - (bbox[2] - bbox[0])) / 2,
                y + (100 - (bbox[3] - bbox[1])) / 2 - bbox[1],
            ),
            store_name,
            fill=(255, 255, 255),
            font=font_store,
        )
        y += 100

        # Tagline & Address
        tagline = store_info.get("tagline", "PREMIUM TRANSACTIONS").upper()
        address = store_info.get("address", "123 DIGITAL WAY | CLOUD CITY")

        if tagline:
            y += 10
            font_tag = get_scaled_font(tagline, FONT_REGULAR, 24, width - 40)
            bbox = draw.textbbox((0, 0), tagline, font=font_tag)
            pilmoji.text(
                ((width - (bbox[2] - bbox[0])) / 2, y),
                tagline,
                fill=(0, 0, 0),
                font=font_tag,
            )
            y += 55  # Increased spacing for tall emojis

        font_addr = get_scaled_font(address, FONT_REGULAR, 22, width - 40)
        bbox = draw.textbbox((0, 0), address, font=font_addr)
        pilmoji.text(
            ((width - (bbox[2] - bbox[0])) / 2, y),
            address,
            fill=(0, 0, 0),
            font=font_addr,
        )
        y += 40

        # Date
        font_small = get_font(FONT_REGULAR, 22)
        date_str = datetime.datetime.now().strftime("%B %d, %Y %I:%M:%S %p")
        bbox = draw.textbbox((0, 0), date_str, font=font_small)
        pilmoji.text(
            ((width - (bbox[2] - bbox[0])) / 2, y),
            date_str,
            fill=(0, 0, 0),
            font=font_small,
        )
        y += 40

        # --- ORDER CALLOUT ---
        if order_id:
            y += 20
            draw.rectangle([0, y, width, y + 100], fill=(0, 0, 0))
            order_txt = f"ORDER: {order_id}"
            font_huge = get_scaled_font(order_txt, FONT_BOLD, 75, width - 40)
            bbox = draw.textbbox((0, 0), order_txt, font=font_huge)
            pilmoji.text(
                (
                    (width - (bbox[2] - bbox[0])) / 2,
                    y + (100 - (bbox[3] - bbox[1])) / 2 - bbox[1],
                ),
                order_txt,
                fill=(255, 255, 255),
                font=font_huge,
            )
            y += 100

            if customer_name:
                y += 20
                for_txt = customer_name.upper()
                font_cust = get_scaled_font(for_txt, FONT_BOLD, 36, width - 40)
                bbox = draw.textbbox((0, 0), for_txt, font=font_cust)
                pilmoji.text(
                    ((width - (bbox[2] - bbox[0])) / 2, y),
                    for_txt,
                    fill=(0, 0, 0),
                    font=font_cust,
                )
                y += bbox[3] - bbox[1] + 20

        y += 10
        draw.line([padding, y, width - padding, y], fill=(0, 0, 0), width=3)
        y += 20

        # --- ITEMS ---
        font_small_bold = get_font(FONT_BOLD, 22)
        font_med_bold = get_font(FONT_BOLD, 36)
        font_med = get_font(FONT_REGULAR, 28)
        font_small = get_font(FONT_REGULAR, 22)
        font_tiny = get_font(FONT_REGULAR, 18)

        pilmoji.text((padding, y), "ITEM", fill=(0, 0, 0), font=font_small_bold)
        draw_text_right_align(
            pilmoji, width - padding, y, "TOTAL", font=font_small_bold, fill=(0, 0, 0)
        )
        y += 40

        for item in items:
            qty = item.get("quantity", 1)
            name = f"{qty}x {item['name']}"
            price_total = f"${(item['price'] * qty):.2f}"

            # Scale item name if it's too long
            font_item = get_scaled_font(name, FONT_REGULAR, 28, width - 150)
            pilmoji.text((padding, y), name, fill=(0, 0, 0), font=font_item)

            # Price Total
            draw_text_right_align(
                pilmoji,
                width - padding,
                y,
                price_total,
                font=font_med_bold,
                fill=(0, 0, 0),
            )
            y += 35

            # Dotted leader
            bbox_name = draw.textbbox((0, 0), name, font=font_item)
            bbox_price = draw.textbbox((0, 0), price_total, font=font_med_bold)
            start_x = padding + (bbox_name[2] - bbox_name[0]) + 10
            end_x = width - padding - (bbox_price[2] - bbox_price[0]) - 10
            for lx in range(int(start_x), int(end_x), 8):
                draw.point((lx, y - 15), fill=(0, 0, 0))

            # Unit Price
            unit_price = f"@ ${item['price']:.2f} ea"
            pilmoji.text(
                (padding + 30, y), unit_price, fill=(0, 0, 0), font=font_small
            )
            y += 25

            note = item.get("note")
            if note:
                note_text = f"> {note}"
                font_note = get_scaled_font(note_text, FONT_BOLD, 22, width - 60)
                pilmoji.text(
                    (padding + 30, y), note_text, fill=(0, 0, 0), font=font_note
                )
                y += 25

            y += 10

        y += 20
        draw.line([padding, y, width - padding, y], fill=(0, 0, 0), width=3)
        y += 30

        # --- TOTALS ---
        subtotal_str = f"${totals['subtotal']:.2f}"
        tax_str = f"${totals['tax']:.2f}"

        pilmoji.text((padding, y), "SUBTOTAL", fill=(0, 0, 0), font=font_small_bold)
        draw_text_right_align(
            pilmoji, width - padding, y, subtotal_str, font=font_med, fill=(0, 0, 0)
        )
        y += 40

        tax_label = f"TAX ({totals.get('tax_rate', 0)}%)"
        pilmoji.text((padding, y), tax_label, fill=(0, 0, 0), font=font_small_bold)
        draw_text_right_align(
            pilmoji, width - padding, y, tax_str, font=font_med, fill=(0, 0, 0)
        )
        y += 50

        # Grand Total Banner
        total_str = f"TOTAL: ${totals['total']:.2f}"
        draw.rectangle([0, y, width, y + 100], fill=(0, 0, 0))
        font_total = get_scaled_font(total_str, FONT_BOLD, 60, width - 40)
        bbox = draw.textbbox((0, 0), total_str, font=font_total)
        pilmoji.text(
            (
                (width - (bbox[2] - bbox[0])) / 2,
                y + (100 - (bbox[3] - bbox[1])) / 2 - bbox[1],
            ),
            total_str,
            fill=(255, 255, 255),
            font=font_total,
        )
        y += 120

        # --- FOOTER ---
        footer_msg = store_info.get("footer", "THANK YOU FOR YOUR BUSINESS")
        font_footer = get_scaled_font(footer_msg, FONT_BOLD, 22, width - 40)
        bbox = draw.textbbox((0, 0), footer_msg, font=font_footer)
        pilmoji.text(
            ((width - (bbox[2] - bbox[0])) / 2, y),
            footer_msg,
            fill=(0, 0, 0),
            font=font_footer,
        )
        y += 40

        website = store_info.get("website", "")
        if website:
            qr_img = generate_qr_image(website, size=140).convert("RGB")
            img.paste(qr_img, (int((width - 140) / 2), y))
            y += 150
            font_web = get_scaled_font(website, FONT_REGULAR, 18, width - 40)
            bbox = draw.textbbox((0, 0), website, font=font_web)
            pilmoji.text(
                ((width - (bbox[2] - bbox[0])) / 2, y),
                website,
                fill=(0, 0, 0),
                font=font_web,
            )
            y += 40

        # Transaction ID
        y += 20
        font_txid = get_font(FONT_REGULAR, 20)
        tx_txt = f"TXID: {trx_id}"
        bbox = draw.textbbox((0, 0), tx_txt, font=font_txid)
        pilmoji.text(
            ((width - (bbox[2] - bbox[0])) / 2, y),
            tx_txt,
            fill=(0, 0, 0),
            font=font_txid,
        )
        y += 25

        # Return Barcode
        y += 10
        bc_width = 400
        bc_height = 80
        barcode_img = generate_barcode_image(
            trx_id, width=bc_width, height=bc_height
        ).convert("RGB")
        img.paste(barcode_img, (int((width - bc_width) / 2), y))
        y += bc_height + 10

        # 14-day return date
        now = datetime.datetime.now()
        return_date = (now + datetime.timedelta(days=14)).strftime("%B %d, %Y").upper()
        scan_txt = f"SCAN FOR RETURNS BY {return_date}"
        bbox = draw.textbbox((0, 0), scan_txt, font=font_tiny)
        pilmoji.text(
            ((width - (bbox[2] - bbox[0])) / 2, y),
            scan_txt,
            fill=(0, 0, 0),
            font=font_tiny,
        )
        y += 30

        # Aesthetic End
        draw.rectangle([0, y, width, y + 15], fill=(0, 0, 0))
        y += 15

    # Crop to final height and convert to 1-bit for printer
    final_img = img.crop((0, 0, width, y)).convert("1")
    return final_img


def print_image_in_chunks_to_dummy(dummy_obj, img, chunk_height=250):
    """Slices a tall PIL image and pre-compiles ESC/POS image commands into a dummy printer object."""
    width, height = img.size
    for y_pos in range(0, height, chunk_height):
        box = (0, y_pos, width, min(y_pos + chunk_height, height))
        chunk = img.crop(box)
        dummy_obj.image(chunk)


def stream_bytes_smoothly(printer_obj, raw_bytes, chunk_size=2048, sleep_time=0.012):
    """
    Streams raw bytes to the USB printer at a controlled rate.
    Includes an initial burst of 8KB to fill the printer's internal buffer,
    then paces the rest at ~170 KB/s to prevent both overflow and starvation.
    """
    initial_burst_size = 8192
    first_chunk = raw_bytes[:initial_burst_size]
    remaining = raw_bytes[initial_burst_size:]

    if first_chunk:
        printer_obj._raw(first_chunk)
        time.sleep(0.05)

    for i in range(0, len(remaining), chunk_size):
        data = remaining[i : i + chunk_size]
        printer_obj._raw(data)
        time.sleep(sleep_time)


def print_transaction(
    store_info, items, totals, trx_id=None, order_id=None, customer_name=None, is_reprint=False
):
    """Generate, render, and optionally print a receipt. Returns (success, message, base64_image)."""
    img_str = None
    try:
        display_id = trx_id if trx_id else f"{random.getrandbits(32):08X}"

        # 1. Generate full receipt image
        receipt_img = generate_full_receipt_image(
            store_info, items, totals, display_id, order_id, customer_name, is_reprint=is_reprint
        )

        # 2. Base64 Encode for frontend
        buffered = BytesIO()
        receipt_img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")

        # 3. Pre-compile ESC/POS commands into a memory buffer
        dummy = Dummy()
        dummy.hw("INIT")
        dummy._raw(b"\x1b\x74\x00")  # Force PC437
        print_image_in_chunks_to_dummy(dummy, receipt_img, chunk_height=250)
        dummy.text("\n\n\n\n\n\n")
        dummy.cut()
        raw_payload = dummy.output

        # 4. Connect and stream to physical USB printer
        VENDOR_ID = 0x0483
        PRODUCT_ID = 0x5720
        dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
        if dev is None:
            return False, "Device not found on USB.", img_str

        p = Usb(VENDOR_ID, PRODUCT_ID, in_ep=0x81, out_ep=0x03)
        stream_bytes_smoothly(p, raw_payload)
        p.close()

        return True, "Receipt printed successfully", img_str
    except Exception as e:
        print(f"Print error: {e}")
        return False, str(e), img_str


if __name__ == "__main__":
    # Test run
    test_store = {
        "name": "NEON BAZAAR",
        "tagline": "FUTURE OF RETAIL",
        "address": "77 CYBERPUNK BLVD, TOKYO",
        "website": "https://neon-bazaar.io",
        "footer": "STAY CHROME",
    }
    test_items = [
        {"name": "Neural Interface", "price": 499.99, "quantity": 1, "note": "Grade A Silicon"},
        {"name": "Synth-Caffeine", "price": 5.50, "quantity": 2},
        {"name": "Digital Ghost", "price": 120.00, "quantity": 1, "note": "Encrypted"},
    ]
    test_totals = {
        "subtotal": 630.99,
        "tax": 50.48,
        "tax_rate": 8,
        "total": 681.47,
    }
    # print_transaction(test_store, test_items, test_totals)
