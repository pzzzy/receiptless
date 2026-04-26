# 🛠 Installation Guide

Follow these steps to deploy a fresh instance of Retail OS.

## 1. Prerequisites

Ensure you have the following installed:
*   **Python 3.9+**
*   **Thermal Printer**: POS80 (80mm) recommended.
*   **Font**: Ensure `Arial Unicode MS` (or similar) is installed on your system for emoji support.

## 2. Environment Setup

1.  **Clone or Copy** the `release/` folder to your target directory.
2.  **Create a Virtual Environment**:
    ```bash
    python -m venv venv
    source venv/bin/activate  # macOS/Linux
    .\venv\Scripts\activate   # Windows
    ```
3.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

## 3. Hardware Permissions (Linux/macOS)

For USB printer access, you may need to grant permissions to the USB device:
*   **macOS**: No extra steps usually required.
*   **Linux**: Add a udev rule for your printer's VENDOR_ID and PRODUCT_ID.

## 4. Launching the System

Start the application using Uvicorn:
```bash
python app.py
```

## 5. First Launch: Setup Wizard

1.  Open your browser to `http://localhost:8000`.
2.  The system will detect that it is unconfigured and automatically redirect you to the **Setup Wizard**.
3.  Follow the prompts to:
    *   Configure your Store Branding.
    *   Test your Printer Alignment.
    *   Set your local Tax Rate.
4.  Once finished, you will be redirected to the main dashboard.

## 6. Maintenance

*   **Database**: The system uses `pos_system.db` (SQLite). Back up this file to preserve transaction history.
*   **Settings**: Configuration is stored in `pos_settings.json`.

---
For support, contact the Retail OS development team.
