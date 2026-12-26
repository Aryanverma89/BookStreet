# ============================================
# BookStreet - Routes
# ============================================

import hmac
import math
import os
import re
import secrets
import uuid

from flask import (
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
)
from sqlalchemy import case
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from models import Book, Cart, Order, OrderItem, User, db


BOOK_CATEGORIES = [
    "Programming",
    "Database",
    "Competitive Exam",
    "Novel",
    "Science",
    "Other",
]
BOOK_CONDITIONS = ["New", "Used"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ============================================
# Helper Functions
# ============================================

def get_csrf_token():
    """Return the active session CSRF token, creating one if absent."""
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["csrf_token"] = token
    return token


def is_valid_csrf():
    """Verify anti-CSRF token for browser form and fetch mutations."""
    if request.is_json and not request.cookies:
        return True
    expected = session.get("csrf_token", "")
    provided = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
        or ""
    )
    return bool(expected and provided and hmac.compare_digest(provided, expected))


def parse_positive_price(raw_price):
    """Validate and round a positive finite book price."""
    try:
        value = float(raw_price)
    except (TypeError, ValueError):
        return None, "Please enter a valid numeric price."
    if not math.isfinite(value) or value <= 0:
        return None, "Price must be greater than zero."
    return round(value, 2), None


def validate_phone(raw_phone):
    """Validate phone number contains between 7 and 15 digits."""
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) < 7 or len(digits) > 15:
        return False
    return True


def validate_book_form(form_data):
    """Validate shared book fields for both create and update operations."""
    title = (form_data.get("title") or "").strip()
    author = (form_data.get("author") or "").strip()
    category = (form_data.get("category") or "").strip()
    condition = (form_data.get("condition") or "").strip()
    description = (form_data.get("description") or "").strip()
    price, price_error = parse_positive_price(form_data.get("price"))

    if not title or not author or not category or not condition:
        return None, "Title, author, category, and condition are required."
    if condition not in BOOK_CONDITIONS:
        return None, "Condition must be New or Used."
    if price_error:
        return None, price_error

    return {
        "title": title,
        "author": author,
        "category": category,
        "price": price,
        "condition": condition,
        "description": description,
    }, None


def save_uploaded_image(image_file):
    """Validate extension and save an uploaded book cover image uniquely."""
    if not image_file or not image_file.filename:
        return None, None

    safe_name = secure_filename(image_file.filename)
    if not safe_name or "." not in safe_name:
        return None, "Invalid image filename."

    ext = safe_name.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", set())
    if ext not in allowed:
        return None, "Invalid image format. Allowed: PNG, JPG, JPEG, WEBP, GIF."

    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    image_file.save(os.path.join(upload_folder, unique_name))
    return unique_name, None


def remove_image_if_unused(filename):
    """Delete an uploaded image file when no remaining Book record references it."""
    if not filename or filename == "default.jpg":
        return
    still_used = Book.query.filter_by(image=filename).first()
    if still_used:
        return
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    if os.path.isfile(path):
        os.remove(path)


# ============================================
# Register All Routes
# ============================================

def register_routes(app):

    @app.context_processor
    def inject_template_globals():
        user_id = session.get("user_id")
        cart_count = 0
        if user_id:
            cart_count = (
                Cart.query.join(Book, Cart.book_id == Book.id)
                .filter(Cart.user_id == user_id)
                .count()
            )
        return {
            "csrf_token": get_csrf_token(),
            "categories": BOOK_CATEGORIES,
            "conditions": BOOK_CONDITIONS,
            "cart_count": cart_count,
            "is_logged_in": bool(user_id),
        }

    @app.errorhandler(413)
    def handle_file_too_large(_error):
        return jsonify({
            "success": False,
            "message": "Uploaded image is too large (maximum size is 5 MB).",
        }), 413

    # ============================================
    # LANDING & AUTHENTICATED HOME
    # ============================================

    @app.route("/")
    def home():
        return render_template("index.html")

    @app.route("/home")
    def home_back():
        if "user_id" not in session:
            return redirect("/login-page")
        return render_template("home.html")

    # ============================================
    # REGISTER
    # ============================================

    @app.route("/register-page")
    def register_page():
        return render_template("register.html")

    @app.route("/register", methods=["POST"])
    def register():
        if not is_valid_csrf():
            return jsonify({
                "success": False,
                "message": "Security token expired. Please refresh and try again.",
            }), 403

        data = request.get_json(silent=True) or request.form or {}
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        phone = (data.get("phone") or "").strip()
        password = data.get("password") or ""

        if not name or not email or not phone or not password:
            return jsonify({
                "success": False,
                "message": "Please fill all required fields (name, email, phone, password).",
            }), 400

        if not EMAIL_RE.match(email):
            return jsonify({
                "success": False,
                "message": "Please enter a valid email address.",
            }), 400

        if not validate_phone(phone):
            return jsonify({
                "success": False,
                "message": "Please enter a valid phone number (7 to 15 digits).",
            }), 400

        if len(password) < 6:
            return jsonify({
                "success": False,
                "message": "Password must be at least 6 characters long.",
            }), 400

        existing_user = User.query.filter(User.email.ilike(email)).first()
        if existing_user:
            return jsonify({
                "success": False,
                "message": "An account with this email already exists.",
            }), 400

        user = User(
            name=name,
            email=email,
            phone=phone,
            password=generate_password_hash(password),
        )
        db.session.add(user)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "User Registered Successfully.",
        })

    # ============================================
    # LOGIN & LOGOUT
    # ============================================

    @app.route("/login-page")
    def login_page():
        return render_template("login.html")

    @app.route("/login", methods=["POST"])
    def login():
        if not is_valid_csrf():
            msg = "Session expired. Please refresh and try logging in again."
            if request.is_json:
                return jsonify({"success": False, "message": msg}), 403
            return render_template("login.html", error=msg), 403

        is_json_req = request.is_json
        if is_json_req:
            data = request.get_json(silent=True) or {}
            email = (data.get("email") or "").strip().lower()
            password = data.get("password") or ""
        else:
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""

        if not email or not password:
            msg = "Email and password are required."
            if is_json_req:
                return jsonify({"success": False, "message": msg}), 400
            return render_template("login.html", error=msg, email=email), 400

        user = User.query.filter(User.email.ilike(email)).first()
        if not user or not check_password_hash(user.password, password):
            msg = "Invalid email or password."
            if is_json_req:
                return jsonify({"success": False, "message": msg}), 401
            return render_template("login.html", error=msg, email=email), 401

        session["user_id"] = user.id
        session["user_name"] = user.name

        if is_json_req:
            return jsonify({
                "success": True,
                "message": "Login successful.",
                "user": {
                    "id": user.id,
                    "name": user.name,
                    "email": user.email,
                },
            })

        return redirect("/home")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect("/login-page")

    # ============================================
    # BROWSE BOOKS & BOOK DETAILS (Public)
    # ============================================

    @app.route("/browse-books")
    def browse_books():
        search = request.args.get("search", "").strip()
        category = request.args.get("category", "").strip()
        condition = request.args.get("condition", "").strip()
        status_filter = request.args.get("status", "").strip()
        sort = request.args.get("sort", "newest").strip()

        query = Book.query

        if category:
            query = query.filter(Book.category.ilike(f"%{category}%"))

        if condition in BOOK_CONDITIONS:
            query = query.filter(Book.condition == condition)

        if status_filter in {"Available", "Sold"}:
            query = query.filter(Book.status == status_filter)

        if search:
            pattern = f"%{search}%"
            query = query.filter(
                Book.title.ilike(pattern)
                | Book.author.ilike(pattern)
                | Book.category.ilike(pattern)
            )

        availability_order = case((Book.status == "Available", 0), else_=1)
        if sort == "price_asc":
            query = query.order_by(availability_order, Book.price.asc())
        elif sort == "price_desc":
            query = query.order_by(availability_order, Book.price.desc())
        else:
            query = query.order_by(availability_order, Book.created_at.desc())

        books = query.all()

        return render_template(
            "browse_books.html",
            books=books,
            search=search,
            category=category,
            condition=condition,
            status_filter=status_filter,
            sort=sort,
        )

    @app.route("/book-details/<int:book_id>")
    def book_details(book_id):
        book = Book.query.get_or_404(book_id)
        return render_template("book_details.html", book=book)

    # ============================================
    # DASHBOARD & SELLER MANAGEMENT
    # ============================================

    @app.route("/dashboard")
    def dashboard():
        if "user_id" not in session:
            return redirect("/login-page")

        user_id = session["user_id"]
        my_books_count = Book.query.filter_by(seller_id=user_id).count()
        orders_count = Order.query.filter_by(buyer_id=user_id).count()

        return render_template(
            "dashboard.html",
            name=session.get("user_name", "Reader"),
            my_books_count=my_books_count,
            orders_count=orders_count,
        )

    @app.route("/sell-book")
    def sell_book_page():
        if "user_id" not in session:
            return redirect("/login-page")
        return render_template("sell_book.html")

    @app.route("/sell-book", methods=["POST"])
    def sell_book():
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Please login first."}), 401
        if not is_valid_csrf():
            return jsonify({"success": False, "message": "Invalid security token."}), 403

        fields, field_error = validate_book_form(request.form)
        if field_error:
            return jsonify({"success": False, "message": field_error}), 400

        filename, img_error = save_uploaded_image(request.files.get("image"))
        if img_error:
            return jsonify({"success": False, "message": img_error}), 400

        book = Book(
            title=fields["title"],
            author=fields["author"],
            category=fields["category"],
            price=fields["price"],
            condition=fields["condition"],
            status="Available",
            description=fields["description"],
            image=filename,
            seller_id=session["user_id"],
        )

        db.session.add(book)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Book Uploaded Successfully.",
        })

    @app.route("/my-books")
    def my_books():
        if "user_id" not in session:
            return redirect("/login-page")

        books = (
            Book.query.filter_by(seller_id=session["user_id"])
            .order_by(Book.created_at.desc())
            .all()
        )
        return render_template("my_books.html", books=books)

    @app.route("/edit-book/<int:book_id>")
    def edit_book(book_id):
        if "user_id" not in session:
            return redirect("/login-page")

        book = Book.query.get_or_404(book_id)
        if book.seller_id != session["user_id"]:
            return "Unauthorized", 403

        return render_template("edit_book.html", book=book)

    @app.route("/update-book/<int:book_id>", methods=["POST"])
    def update_book(book_id):
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Login Required"}), 401
        if not is_valid_csrf():
            return jsonify({"success": False, "message": "Invalid security token."}), 403

        book = Book.query.filter_by(
            id=book_id,
            seller_id=session["user_id"],
        ).first()
        if not book:
            return jsonify({"success": False, "message": "Book Not Found"}), 404

        fields, field_error = validate_book_form(request.form)
        if field_error:
            return jsonify({"success": False, "message": field_error}), 400

        new_filename, img_error = save_uploaded_image(request.files.get("image"))
        if img_error:
            return jsonify({"success": False, "message": img_error}), 400

        requested_status = (request.form.get("status") or book.status).strip()
        if requested_status not in {"Available", "Sold"}:
            return jsonify({"success": False, "message": "Invalid book status."}), 400

        old_image = book.image
        book.title = fields["title"]
        book.author = fields["author"]
        book.category = fields["category"]
        book.price = fields["price"]
        book.condition = fields["condition"]
        book.description = fields["description"]
        book.status = requested_status

        if new_filename:
            book.image = new_filename

        if requested_status == "Sold":
            Cart.query.filter_by(book_id=book_id).delete()

        db.session.commit()

        if new_filename and old_image and old_image != new_filename:
            remove_image_if_unused(old_image)

        return jsonify({
            "success": True,
            "message": "Book Updated Successfully",
        })

    @app.route("/toggle-book-status/<int:book_id>", methods=["POST"])
    def toggle_book_status(book_id):
        if "user_id" not in session:
            return redirect("/login-page")
        if not is_valid_csrf():
            return "Invalid security token", 403

        book = Book.query.filter_by(
            id=book_id,
            seller_id=session["user_id"],
        ).first()
        if not book:
            return "Book Not Found", 404

        book.status = "Sold" if book.status == "Available" else "Available"
        if book.status == "Sold":
            Cart.query.filter_by(book_id=book_id).delete()
        db.session.commit()

        return redirect("/my-books")

    @app.route("/delete-book/<int:book_id>", methods=["POST"])
    def delete_book(book_id):
        if "user_id" not in session:
            return redirect("/login-page")
        if not is_valid_csrf():
            return "Invalid security token", 403

        book = Book.query.filter_by(
            id=book_id,
            seller_id=session["user_id"],
        ).first()
        if not book:
            return "Book Not Found", 404

        old_image = book.image
        Cart.query.filter_by(book_id=book_id).delete()
        OrderItem.query.filter_by(book_id=book_id).update({"book_id": None})
        db.session.delete(book)
        db.session.commit()

        remove_image_if_unused(old_image)
        return redirect("/my-books")

    # ============================================
    # CART & CHECKOUT
    # ============================================

    @app.route("/cart")
    def cart():
        if "user_id" not in session:
            return redirect("/login-page")

        raw_items = Cart.query.filter_by(user_id=session["user_id"]).all()
        cart_items = [item for item in raw_items if item.book is not None]
        unavailable_items = [
            item for item in cart_items if item.book.status != "Available"
        ]
        total = round(
            sum(
                item.book.price
                for item in cart_items
                if item.book.status == "Available"
            ),
            2,
        )
        user = User.query.get(session["user_id"])

        return render_template(
            "cart.html",
            cart_items=cart_items,
            unavailable_items=unavailable_items,
            total=total,
            user_phone=user.phone if user else "",
        )

    @app.route("/add-to-cart/<int:book_id>", methods=["POST"])
    def add_to_cart(book_id):
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Please login first."}), 401
        if not is_valid_csrf():
            return jsonify({"success": False, "message": "Invalid security token."}), 403

        book = Book.query.get_or_404(book_id)

        if book.status != "Available":
            return jsonify({
                "success": False,
                "message": "This book has already been sold.",
            }), 400

        if book.seller_id == session["user_id"]:
            return jsonify({
                "success": False,
                "message": "You cannot add your own book to cart.",
            }), 400

        existing_item = Cart.query.filter_by(
            user_id=session["user_id"],
            book_id=book_id,
        ).first()
        if existing_item:
            return jsonify({
                "success": False,
                "message": "Book is already in your cart.",
            }), 400

        cart_item = Cart(
            user_id=session["user_id"],
            book_id=book_id,
        )
        db.session.add(cart_item)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Book added to cart.",
        })

    @app.route("/remove-from-cart/<int:book_id>", methods=["POST"])
    def remove_from_cart(book_id):
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Please login first."}), 401
        if not is_valid_csrf():
            return jsonify({"success": False, "message": "Invalid security token."}), 403

        cart_item = Cart.query.filter_by(
            user_id=session["user_id"],
            book_id=book_id,
        ).first()
        if not cart_item:
            return jsonify({"success": False, "message": "Book not found in cart."}), 404

        db.session.delete(cart_item)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Book removed from cart.",
        })

    @app.route("/clear-cart", methods=["POST"])
    def clear_cart():
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Please login first."}), 401
        if not is_valid_csrf():
            return jsonify({"success": False, "message": "Invalid security token."}), 403

        Cart.query.filter_by(user_id=session["user_id"]).delete()
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Cart cleared.",
        })

    @app.route("/checkout", methods=["POST"])
    def checkout():
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Please login first."}), 401
        if not is_valid_csrf():
            return jsonify({"success": False, "message": "Invalid security token."}), 403

        data = request.get_json(silent=True) or request.form or {}
        shipping_address = (data.get("shipping_address") or "").strip()
        contact_phone = (data.get("contact_phone") or "").strip()

        if len(shipping_address) < 5:
            return jsonify({
                "success": False,
                "message": "Please enter a complete delivery/meetup address.",
            }), 400

        if not validate_phone(contact_phone):
            return jsonify({
                "success": False,
                "message": "Please enter a valid contact phone number (7 to 15 digits).",
            }), 400

        user_id = session["user_id"]
        cart_items = [
            item
            for item in Cart.query.filter_by(user_id=user_id).all()
            if item.book is not None
        ]
        if not cart_items:
            return jsonify({
                "success": False,
                "message": "Your cart is empty.",
            }), 400

        unavailable = [
            item.book.title
            for item in cart_items
            if item.book.status != "Available" or item.book.seller_id == user_id
        ]
        if unavailable:
            return jsonify({
                "success": False,
                "message": (
                    "Remove unavailable items before checkout: "
                    + ", ".join(unavailable)
                ),
            }), 400

        total_amount = round(sum(item.book.price for item in cart_items), 2)
        order = Order(
            buyer_id=user_id,
            total_amount=total_amount,
            shipping_address=shipping_address,
            contact_phone=contact_phone,
            status="Placed",
        )
        db.session.add(order)
        db.session.flush()

        purchased_book_ids = []
        for item in cart_items:
            book = item.book
            purchased_book_ids.append(book.id)
            book.status = "Sold"
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    book_id=book.id,
                    seller_id=book.seller_id,
                    title=book.title,
                    author=book.author,
                    price=book.price,
                )
            )

        Cart.query.filter(Cart.book_id.in_(purchased_book_ids)).delete(
            synchronize_session=False
        )
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Order placed successfully!",
            "order_id": order.id,
        })

    @app.route("/orders")
    def orders():
        if "user_id" not in session:
            return redirect("/login-page")

        user_id = session["user_id"]
        my_orders = (
            Order.query.filter_by(buyer_id=user_id)
            .order_by(Order.created_at.desc())
            .all()
        )
        sold_items = (
            OrderItem.query.filter_by(seller_id=user_id)
            .join(Order, OrderItem.order_id == Order.id)
            .order_by(Order.created_at.desc())
            .all()
        )
        return render_template(
            "orders.html",
            orders=my_orders,
            sold_items=sold_items,
        )
