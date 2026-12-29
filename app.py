"""Website bán gear PC - đồ án môn Phần mềm mã nguồn mở.

Chạy:
    python seed.py     # tạo database + dữ liệu mẫu (chỉ cần 1 lần)
    python app.py      # chạy server tại http://127.0.0.1:5000
"""

import os
import re
import unicodedata
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import func

from models import Category, Order, OrderItem, Product, User, db

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "do-an-gear-pc-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///gearshop.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# Giới hạn kích thước request: ảnh lớn hơn 4 MB sẽ bị Flask từ chối (mã 413)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
db.init_app(app)

# Chỉ chấp nhận ảnh có đuôi trong danh sách này. Đuôi file -> Content-Type.
# Không tin Content-Type do trình duyệt gửi lên, tự quyết định theo đuôi file.
ALLOWED_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}


# ---------------------------------------------------------------------------
# Hàm tiện ích
# ---------------------------------------------------------------------------


def make_slug(text):
    """Biến tên sản phẩm thành phần URL: 'Chuột Logitech G102' -> 'chuot-logitech-g102'.

    Bỏ dấu tiếng Việt bằng unicodedata, rồi thay ký tự lạ bằng dấu gạch ngang.
    """
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d").replace("Đ", "D")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "san-pham"


def unique_slug(model, base_slug, ignore_id=None):
    """Đảm bảo slug không trùng: nếu trùng thì thêm -2, -3..."""
    slug = base_slug
    counter = 2
    while True:
        query = model.query.filter_by(slug=slug)
        if ignore_id is not None:
            query = query.filter(model.id != ignore_id)
        if query.first() is None:
            return slug
        slug = f"{base_slug}-{counter}"
        counter += 1


def safe_redirect_target(value, fallback_endpoint="index"):
    """Chỉ cho phép chuyển hướng tới đường dẫn nội bộ.

    Kiểm tra bắt đầu bằng "/" nhưng KHÔNG phải "//" — vì "//evil.com"
    là URL của website khác (open redirect).
    """
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return url_for(fallback_endpoint)


def current_user():
    """Lấy người dùng đang đăng nhập từ session, hoặc None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(view):
    """Decorator: chưa đăng nhập thì chuyển về trang đăng nhập."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            flash("Bạn cần đăng nhập để tiếp tục.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    """Decorator: chỉ tài khoản is_admin mới vào được."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            flash("Bạn cần đăng nhập để tiếp tục.", "error")
            return redirect(url_for("login", next=request.path))
        if not user.is_admin:
            flash("Bạn không có quyền truy cập trang quản trị.", "error")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapper


# Giỏ hàng nằm trong session: {"12": 2, "5": 1}  (id sản phẩm -> số lượng)
def get_cart():
    return session.get("cart", {})


def save_cart(cart):
    # Session của Flask được lưu dưới dạng JSON trong cookie,
    # nên key phải là chuỗi.
    session["cart"] = {str(k): int(v) for k, v in cart.items() if int(v) > 0}


def load_cart_items():
    """Đọc giỏ hàng từ session và ghép với sản phẩm trong database.

    Trả về (danh sách item, tổng tiền). Sản phẩm đã bị xoá thì tự loại khỏi giỏ.
    """
    cart = get_cart()
    items = []
    total = 0
    changed = False
    for product_id, qty in list(cart.items()):
        product = db.session.get(Product, int(product_id))
        if product is None or not product.is_active:
            cart.pop(product_id, None)
            changed = True
            continue
        qty = int(qty)
        line_total = product.price * qty
        items.append({"product": product, "quantity": qty, "line_total": line_total})
        total += line_total
    if changed:
        save_cart(cart)
    return items, total


@app.template_filter("vnd")
def format_vnd(value):
    """Hiển thị giá kiểu Việt Nam: 1290000 -> 1.290.000 đ"""
    return f"{int(value):,}".replace(",", ".") + " đ"


# Nhãn tiếng Việt cho từng trạng thái đơn hàng, dùng trong template
STATUS_LABELS = {
    "pending": "Chờ xử lý",
    "confirmed": "Đã xác nhận",
    "shipping": "Đang giao",
    "done": "Đã giao",
    "cancelled": "Đã huỷ",
}


@app.template_filter("status_label")
def status_label(status):
    return STATUS_LABELS.get(status, status)


@app.context_processor
def inject_globals():
    """Biến dùng được trong mọi template: user hiện tại và số món trong giỏ."""
    cart = get_cart()
    return {
        "current_user": current_user(),
        "cart_count": sum(int(v) for v in cart.values()),
        "categories": Category.query.order_by(Category.name).all(),
        "status_labels": STATUS_LABELS,
    }


@app.template_global()
def preset_image_files():
    """Tên các ảnh có sẵn trong static/img để admin chọn trong form sản phẩm."""
    image_dir = os.path.join(app.static_folder, "img")
    if not os.path.isdir(image_dir):
        return []
    names = [
        name
        for name in os.listdir(image_dir)
        if os.path.splitext(name)[1].lower() in ALLOWED_IMAGE_TYPES
    ]
    return sorted(names)


@app.template_global()
def product_image_url(product):
    """URL ảnh của sản phẩm, dùng trong template.

    Có ảnh upload trong database -> trả route /anh-san-pham/<id>.
    Không có -> trả file SVG có sẵn trong static/img.
    """
    if product.image:
        return url_for("product_image", product_id=product.id)
    return url_for("static", filename="img/" + (product.image_file or "default.svg"))


# ---------------------------------------------------------------------------
# Cửa hàng
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    """Trang chủ: lọc theo danh mục, tìm kiếm, sắp xếp giá."""
    keyword = request.args.get("q", "").strip()
    category_slug = request.args.get("category", "").strip()
    sort = request.args.get("sort", "")

    query = Product.query.filter_by(is_active=True)

    if keyword:
        query = query.filter(Product.name.ilike(f"%{keyword}%"))

    active_category = None
    if category_slug:
        active_category = Category.query.filter_by(slug=category_slug).first()
        if active_category:
            query = query.filter(Product.category_id == active_category.id)

    if sort == "price_asc":
        query = query.order_by(Product.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Product.price.desc())
    else:
        query = query.order_by(Product.created_at.desc(), Product.id.desc())

    page = max(1, request.args.get("page", 1, type=int))
    pagination = query.paginate(page=page, per_page=12, error_out=False)
    if pagination.pages and page > pagination.pages:
        pagination = query.paginate(page=pagination.pages, per_page=12, error_out=False)

    return render_template(
        "shop/index.html",
        products=pagination.items,
        pagination=pagination,
        keyword=keyword,
        active_category=active_category,
        sort=sort,
    )


@app.route("/san-pham/<slug>")
def product_detail(slug):
    product = Product.query.filter_by(slug=slug, is_active=True).first()
    if product is None:
        abort(404)
    related = (
        Product.query.filter(
            Product.category_id == product.category_id,
            Product.id != product.id,
            Product.is_active.is_(True),
        )
        .limit(4)
        .all()
    )
    return render_template("shop/detail.html", product=product, related=related)


@app.route("/anh-san-pham/<int:product_id>")
def product_image(product_id):
    """Trả nội dung ảnh đang lưu trong cột products.image (BLOB).

    Ảnh nằm trong database nên không thể phục vụ qua /static; phải đọc BLOB
    rồi trả về như một response nhị phân bình thường.
    """
    product = db.session.get(Product, product_id)
    if product is None or not product.image:
        abort(404)

    response = make_response(bytes(product.image))
    response.headers["Content-Type"] = product.image_mime or "application/octet-stream"
    # Chặn trình duyệt tự đoán định dạng file (tránh file lạ bị chạy như HTML/JS)
    response.headers["X-Content-Type-Options"] = "nosniff"
    # SVG mở trực tiếp có thể chứa <script>; CSP dưới đây chặn mọi script chạy
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


@app.route("/gio-hang")
def cart_view():
    items, total = load_cart_items()
    return render_template("shop/cart.html", items=items, total=total)


@app.post("/gio-hang-them/<int:product_id>")
def cart_add(product_id):
    product = db.session.get(Product, product_id)
    if product is None or not product.is_active:
        abort(404)

    try:
        qty = int(request.form.get("quantity", 1))
    except ValueError:
        qty = 1
    qty = max(1, min(qty, 99))

    if product.stock <= 0:
        flash(f"{product.name} đã hết hàng.", "error")
        return redirect(url_for("product_detail", slug=product.slug))

    cart = get_cart()
    key = str(product_id)
    new_qty = cart.get(key, 0) + qty
    if new_qty > product.stock:
        new_qty = product.stock
        flash(f"Chỉ còn {product.stock} sản phẩm trong kho.", "error")
    cart[key] = new_qty
    save_cart(cart)

    flash(f"Đã thêm {product.name} vào giỏ hàng.", "success")
    return redirect(safe_redirect_target(request.form.get("next"), "cart_view"))


@app.post("/gio-hang-cap-nhat/<int:product_id>")
def cart_update(product_id):
    cart = get_cart()
    key = str(product_id)
    try:
        qty = int(request.form.get("quantity", 1))
    except ValueError:
        qty = 1

    product = db.session.get(Product, product_id)
    if product and qty > product.stock:
        qty = product.stock
        flash(f"Chỉ còn {product.stock} sản phẩm trong kho.", "error")

    if qty <= 0:
        cart.pop(key, None)
    else:
        cart[key] = qty
    save_cart(cart)
    return redirect(url_for("cart_view"))


@app.post("/gio-hang-xoa/<int:product_id>")
def cart_remove(product_id):
    cart = get_cart()
    cart.pop(str(product_id), None)
    save_cart(cart)
    flash("Đã xoá sản phẩm khỏi giỏ hàng.", "success")
    return redirect(url_for("cart_view"))


@app.route("/dat-hang", methods=["GET", "POST"])
@login_required
def checkout():
    items, total = load_cart_items()
    if not items:
        flash("Giỏ hàng đang trống.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        note = request.form.get("note", "").strip()[:255]

        # Kiểm tra tồn kho lần cuối trước khi tạo đơn
        for item in items:
            if item["quantity"] > item["product"].stock:
                flash(
                    f"{item['product'].name} chỉ còn {item['product'].stock} sản phẩm.",
                    "error",
                )
                return redirect(url_for("cart_view"))

        user = current_user()
        order = Order(user_id=user.id, total=total, status="pending", note=note)
        db.session.add(order)
        db.session.flush()  # lấy order.id trước khi tạo OrderItem

        for item in items:
            product = item["product"]
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=item["quantity"],
                    unit_price=product.price,
                )
            )
            product.stock -= item["quantity"]

        db.session.commit()
        session["cart"] = {}
        flash(f"Đặt hàng thành công! Mã đơn của bạn là #{order.id}.", "success")
        return redirect(url_for("my_orders"))

    return render_template("shop/checkout.html", items=items, total=total)


@app.route("/don-hang")
@login_required
def my_orders():
    user = current_user()
    orders = (
        Order.query.filter_by(user_id=user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )
    return render_template("shop/orders.html", orders=orders)


@app.route("/don-hang/<int:order_id>")
@login_required
def order_detail(order_id):
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)
    # Khách chỉ được xem đơn của chính mình, admin xem được tất cả
    user = current_user()
    if order.user_id != user.id and not user.is_admin:
        abort(403)
    return render_template("shop/order_detail.html", order=order)


# ---------------------------------------------------------------------------
# Đăng nhập / đăng ký
# ---------------------------------------------------------------------------


@app.route("/dang-nhap", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user is None or not user.check_password(password):
            flash("Sai tên đăng nhập hoặc mật khẩu.", "error")
            return render_template("auth/login.html", username=username)

        session["user_id"] = user.id
        flash(f"Xin chào {user.full_name or user.username}!", "success")
        return redirect(safe_redirect_target(request.args.get("next")))

    return render_template("auth/login.html", username="")


@app.route("/dang-ky", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        full_name = request.form.get("full_name", "").strip()

        error = None
        if len(username) < 3:
            error = "Tên đăng nhập phải có ít nhất 3 ký tự."
        elif not re.fullmatch(r"[a-zA-Z0-9_]+", username):
            error = "Tên đăng nhập chỉ gồm chữ, số và dấu gạch dưới."
        elif len(password) < 6:
            error = "Mật khẩu phải có ít nhất 6 ký tự."
        elif password != confirm:
            error = "Mật khẩu nhập lại không khớp."
        elif User.query.filter_by(username=username).first():
            error = "Tên đăng nhập này đã có người dùng."

        if error:
            flash(error, "error")
            return render_template("auth/register.html", username=username, full_name=full_name)

        user = User(username=username, full_name=full_name, is_admin=False)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        session["user_id"] = user.id
        flash("Đăng ký thành công!", "success")
        return redirect(url_for("index"))

    return render_template("auth/register.html", username="", full_name="")


@app.route("/dang-xuat")
def logout():
    session.pop("user_id", None)
    flash("Bạn đã đăng xuất.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Trang quản trị
# ---------------------------------------------------------------------------


@app.route("/admin")
@admin_required
def admin_dashboard():
    # Doanh thu chỉ tính những đơn đã giao xong
    revenue = (
        db.session.query(func.coalesce(func.sum(Order.total), 0))
        .filter(Order.status == "done")
        .scalar()
    )
    order_count = Order.query.count()
    product_count = Product.query.count()
    customer_count = User.query.filter_by(is_admin=False).count()

    # Đếm số đơn theo từng trạng thái
    status_rows = (
        db.session.query(Order.status, func.count(Order.id))
        .group_by(Order.status)
        .all()
    )
    status_counts = {status: count for status, count in status_rows}

    # Top 5 sản phẩm bán chạy (tính theo số lượng đã bán, bỏ đơn đã huỷ)
    best_sellers = (
        db.session.query(
            Product.name,
            func.sum(OrderItem.quantity).label("sold"),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status != "cancelled")
        .group_by(Product.id)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
        .all()
    )

    low_stock = (
        Product.query.filter(Product.stock < 5)
        .order_by(Product.stock.asc())
        .limit(8)
        .all()
    )

    recent_orders = (
        Order.query.order_by(Order.created_at.desc(), Order.id.desc()).limit(5).all()
    )

    return render_template(
        "admin/dashboard.html",
        revenue=revenue,
        order_count=order_count,
        product_count=product_count,
        customer_count=customer_count,
        status_counts=status_counts,
        best_sellers=best_sellers,
        low_stock=low_stock,
        recent_orders=recent_orders,
    )


@app.route("/admin/san-pham")
@admin_required
def admin_products():
    keyword = request.args.get("q", "").strip()
    query = Product.query
    if keyword:
        query = query.filter(Product.name.ilike(f"%{keyword}%"))
    products = query.order_by(Product.id.desc()).all()
    return render_template("admin/products.html", products=products, keyword=keyword)


def _read_product_form(product):
    """Đọc dữ liệu từ form, kiểm tra, và gán vào product. Trả về chuỗi lỗi hoặc None."""
    name = request.form.get("name", "").strip()
    if not name:
        return "Tên sản phẩm không được để trống."

    try:
        price = int(request.form.get("price", "0"))
        stock = int(request.form.get("stock", "0"))
    except ValueError:
        return "Giá và số lượng phải là số nguyên."

    if price < 0 or stock < 0:
        return "Giá và số lượng không được âm."

    category_id = request.form.get("category_id", type=int)
    if not category_id or db.session.get(Category, category_id) is None:
        return "Vui lòng chọn danh mục hợp lệ."

    product.name = name
    product.price = price
    product.stock = stock
    product.category_id = category_id
    product.description = request.form.get("description", "").strip()
    product.is_active = request.form.get("is_active") == "on"

    # --- Xử lý ảnh ---
    # 1. Có file upload  -> đọc nhị phân, lưu thẳng vào cột image (BLOB)
    # 2. Tick xoá ảnh    -> xoá BLOB, quay về ảnh SVG có sẵn
    # 3. Không làm gì    -> giữ nguyên ảnh cũ, chỉ đổi ảnh SVG có sẵn
    upload = request.files.get("image_upload")
    if upload and upload.filename:
        ext = os.path.splitext(upload.filename)[1].lower()
        if ext not in ALLOWED_IMAGE_TYPES:
            return "Ảnh phải là png, jpg, jpeg, gif, webp hoặc svg."

        data = upload.read()
        if not data:
            return "File ảnh rỗng."
        if len(data) > app.config["MAX_CONTENT_LENGTH"]:
            return "Ảnh vượt quá 4 MB."

        product.image = data
        product.image_mime = ALLOWED_IMAGE_TYPES[ext]
        product.image_file = ""
    elif request.form.get("remove_image") == "on":
        product.image = None
        product.image_mime = ""
        product.image_file = "default.svg"
    else:
        # Không upload: giữ nguyên BLOB nếu đã có, chỉ cập nhật ảnh chọn sẵn
        product.image_file = request.form.get("image_file", "").strip() or "default.svg"

    # Chỉ tạo slug mới khi thêm mới hoặc khi đổi tên
    base_slug = make_slug(name)
    product.slug = unique_slug(Product, base_slug, ignore_id=product.id)
    return None


@app.route("/admin/san-pham/them", methods=["GET", "POST"])
@admin_required
def admin_product_create():
    # Sản phẩm rỗng để template dùng chung cho cả thêm và sửa
    product = Product(
        name="", slug="", price=0, stock=0, category_id=0, image=None, image_mime="", image_file=""
    )
    if request.method == "POST":
        error = _read_product_form(product)
        if error:
            flash(error, "error")
            return render_template("admin/product_form.html", product=product, mode="create")
        db.session.add(product)
        db.session.commit()
        flash("Đã thêm sản phẩm mới.", "success")
        return redirect(url_for("admin_products"))

    return render_template("admin/product_form.html", product=product, mode="create")


@app.route("/admin/san-pham/<int:product_id>/sua", methods=["GET", "POST"])
@admin_required
def admin_product_edit(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)

    if request.method == "POST":
        error = _read_product_form(product)
        if error:
            flash(error, "error")
            return render_template(
                "admin/product_form.html", product=product, mode="edit"
            )
        db.session.commit()
        flash("Đã cập nhật sản phẩm.", "success")
        return redirect(url_for("admin_products"))

    return render_template("admin/product_form.html", product=product, mode="edit")


@app.post("/admin/san-pham/<int:product_id>/xoa")
@admin_required
def admin_product_delete(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)

    # Sản phẩm đã có trong đơn hàng thì không xoá cứng, chỉ ẩn đi
    used = OrderItem.query.filter_by(product_id=product.id).first()
    if used:
        product.is_active = False
        db.session.commit()
        flash("Sản phẩm đã có trong đơn hàng nên chỉ được ẩn khỏi cửa hàng.", "error")
    else:
        db.session.delete(product)
        db.session.commit()
        flash("Đã xoá sản phẩm.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/danh-muc")
@admin_required
def admin_categories():
    categories = Category.query.order_by(Category.name).all()
    return render_template("admin/categories.html", categories=categories)


@app.post("/admin/danh-muc/them")
@admin_required
def admin_category_create():
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()[:255]

    if not name:
        flash("Tên danh mục không được để trống.", "error")
    elif Category.query.filter_by(name=name).first():
        flash("Danh mục này đã tồn tại.", "error")
    else:
        db.session.add(
            Category(
                name=name,
                slug=unique_slug(Category, make_slug(name)),
                description=description,
            )
        )
        db.session.commit()
        flash("Đã thêm danh mục.", "success")
    return redirect(url_for("admin_categories"))


@app.post("/admin/danh-muc/<int:category_id>/sua")
@admin_required
def admin_category_edit(category_id):
    category = db.session.get(Category, category_id)
    if category is None:
        abort(404)

    name = request.form.get("name", "").strip()
    if not name:
        flash("Tên danh mục không được để trống.", "error")
    elif Category.query.filter(Category.name == name, Category.id != category.id).first():
        flash("Danh mục này đã tồn tại.", "error")
    else:
        category.name = name
        category.slug = unique_slug(Category, make_slug(name), ignore_id=category.id)
        category.description = request.form.get("description", "").strip()[:255]
        db.session.commit()
        flash("Đã cập nhật danh mục.", "success")
    return redirect(url_for("admin_categories"))


@app.post("/admin/danh-muc/<int:category_id>/xoa")
@admin_required
def admin_category_delete(category_id):
    category = db.session.get(Category, category_id)
    if category is None:
        abort(404)

    if category.products:
        flash("Danh mục còn sản phẩm, không thể xoá.", "error")
    else:
        db.session.delete(category)
        db.session.commit()
        flash("Đã xoá danh mục.", "success")
    return redirect(url_for("admin_categories"))


@app.route("/admin/don-hang")
@admin_required
def admin_orders():
    status = request.args.get("status", "").strip()
    query = Order.query
    if status in Order.STATUSES:
        query = query.filter_by(status=status)
    orders = query.order_by(Order.created_at.desc(), Order.id.desc()).all()
    return render_template(
        "admin/orders.html", orders=orders, status=status, statuses=Order.STATUSES
    )


@app.post("/admin/don-hang/<int:order_id>/trang-thai")
@admin_required
def admin_order_status(order_id):
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)

    new_status = request.form.get("status", "")
    if new_status not in Order.STATUSES:
        flash("Trạng thái không hợp lệ.", "error")
        return redirect(url_for("admin_orders"))

    if new_status == "cancelled" and order.status != "cancelled":
        # Huỷ đơn thì trả hàng lại vào kho
        for item in order.items:
            item.product.stock += item.quantity
        order.status = "cancelled"
        flash(f"Đã huỷ đơn #{order.id} và hoàn {len(order.items)} dòng hàng về kho.", "success")
    elif order.status == "cancelled":
        flash("Đơn đã huỷ thì không đổi trạng thái được nữa.", "error")
    else:
        order.status = new_status
        flash(f"Đơn #{order.id} chuyển sang {new_status}.", "success")

    db.session.commit()
    return redirect(url_for("admin_orders"))


# ---------------------------------------------------------------------------
# Khởi động
# ---------------------------------------------------------------------------


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="Không tìm thấy trang"), 404


@app.errorhandler(403)
def forbidden(error):
    return render_template("error.html", code=403, message="Bạn không có quyền truy cập"), 403


@app.errorhandler(413)
def file_too_large(error):
    return (
        render_template(
            "error.html",
            code=413,
            message="File gửi lên quá lớn. Ảnh sản phẩm tối đa 4 MB.",
        ),
        413,
    )


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        # Lần chạy đầu tiên mà database trống thì tự nạp dữ liệu mẫu
        if Category.query.count() == 0:
            from seed import seed_data

            seed_data()
            print("Da tao du lieu mau.")

    app.run(host="127.0.0.1", port=5000, debug=True)
