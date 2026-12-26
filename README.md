# BookStreet – New & Used Book Marketplace

BookStreet is a full-stack web application built with **Flask**, **SQLAlchemy**, **SQLite**, and **Bootstrap 5** that enables students and readers to buy, sell, and discover new and used books.

## Features

- **User Authentication:** Registration, login, logout, hashed passwords (`Werkzeug`), session protection, and anti-CSRF tokens on mutations.
- **Public Marketplace Browse:** Search by title, author, or category, and filter by category, condition (`New` / `Used`), availability (`Available` / `Sold`), and price sorting.
- **Seller Management:** Upload books with cover image validation (PNG/JPG/JPEG/WEBP/GIF up to 5 MB), edit listings, toggle `Available` / `Sold` status, and delete listings safely via confirmation modal.
- **Cart & Checkout:** Add available books to cart, clear cart, place orders with delivery/meetup details, and track purchases and incoming sales on `/orders`.
- **Direct Buyer-Seller Contact:** Logged-in users can view seller call/email links on book detail and order pages.

## Running in VS Code

1. Open the project root folder (`BookStreet– New & Used Book Marketplace`) in VS Code.
2. Open the integrated terminal (`Ctrl + ~`).
3. Run the Flask server using the root virtual environment:

   ```powershell
   .\venv\Scripts\python.exe backend\app.py
   ```

   *(Or activate first with `.\venv\Scripts\Activate.ps1` and then run `python backend\app.py`.)*

4. Open **`http://127.0.0.1:5000`** in your browser.
