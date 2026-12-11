# 🛡️ DarkPattern Radar — E-Commerce Checkout Guard

> **Spot. Compare. Pay Fair.**  
> *An AI & Computer Vision Checkout Auditor built using Design Thinking principles.*

**DarkPattern Radar** protects online shoppers from deceptive user-interface tricks (**Dark Patterns**) and hidden last-second fee markups across mobile and desktop checkout screens. Simply upload a screenshot of any shopping, food delivery, flight, or movie ticket checkout page to get an instant visual risk overlay, itemized fee breakdown, and genuine discount verification.

---

## ✨ Key Features

- **4-Category Dark Pattern Detection:** Flags manipulative UI cues via pattern matching:
  - **Drip Pricing / Hidden Fees:** *Convenience fees, platform fees, packaging charges, marketplace fees, COD fees*
  - **Sneaked Add-Ons / Pre-Checked Boxes:** *Travel insurance, charity donations (BookASmile / Feeding India), VIP queue-skip toggles*
  - **Fake Urgency / Scarcity:** *Countdown timers (`Session Expires in 10:53`), low-stock warnings (`Only 2 seats left`)*
  - **Confirmshaming:** *Guilt-tripping opt-out buttons (`No thanks, I will risk it`)*
- **Universal Accounting Cross-Validation:** Verifies `Base / MRP Price + Itemized Fees − Discounts` against the `Final Payable` total, automatically sanitizing Indian Rupee (`₹`) OCR digit artifacts.
- **🎉 "Great Deal" Savings Verification:** Detects when coupon or promo discounts bring the final payable price below the base/MRP price and highlights the net savings in green.
- **Visual Risk Overlay:** Uses OpenCV to draw red bounding boxes directly over flagged manipulative keywords on the uploaded screenshot, with automatic Dark-Mode inversion and `2x` bicubic upscaling for mobile screenshots.
- **Audit History Logging:** Saves every scan with timestamps, risk verdicts (`SAFE`, `CAUTION`, `HIGH RISK`), and price deltas to `scan_history.json`.

---

## 🛠️ Tech Stack

- **Frontend / Dashboard:** Streamlit
- **Image Processing:** OpenCV (`opencv-python-headless`), NumPy, Pillow
- **Optical Character Recognition:** Tesseract OCR (`pytesseract`)
- **Parsing & Storage:** Python `re`, `json`, `datetime`

---

## 📂 Project Structure

```text
DarkPattern_Radar/
├── app.py               # Streamlit web dashboard & visual audit report UI
├── radar_engine.py      # OpenCV pre-processing, Tesseract OCR, regex & accounting engine
├── requirements.txt     # Python dependencies
├── .gitignore           # Excludes virtual environments, cache, and local logs
└── README.md            # Project documentation