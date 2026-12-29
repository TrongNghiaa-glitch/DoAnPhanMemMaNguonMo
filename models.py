"""Các bảng dữ liệu của website bán gear PC.

Mỗi class ở đây tương ứng với 1 bảng trong SQLite.
Flask-SQLAlchemy tự tạo bảng từ các class này khi gọi db.create_all().
"""

from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class User(db.Model):
    """Tài khoản đăng nhập. is_admin = True thì vào được trang quản trị."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=False, default="")
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    orders = db.relationship("Order", back_populates="user")

    def set_password(self, raw_password):
        """Không bao giờ lưu mật khẩu gốc, chỉ lưu chuỗi hash."""
        self.password_hash = generate_password_hash(raw_password, method="pbkdf2:sha256")

    def check_password(self, raw_password):
        """So sánh mật khẩu người dùng nhập với hash đã lưu."""
        return check_password_hash(self.password_hash, raw_password)


class Category(db.Model):
    """Danh mục sản phẩm: PC, Laptop, Chuột, Bàn phím, Tai nghe, Màn hình."""

    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    slug = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=False, default="")

    products = db.relationship("Product", back_populates="category")


class Product(db.Model):
    """Một món hàng trong cửa hàng."""

    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    price = db.Column(db.Integer, nullable=False, default=0)  # đơn vị: đồng
    stock = db.Column(db.Integer, nullable=False, default=0)

    # --- Ảnh sản phẩm ---
    # image: nội dung file ảnh nhị phân, lưu THẲNG trong database (SQLite lưu dưới
    #        dạng BLOB). Đọc ra bằng bytes(product.image).
    # image_mime: định dạng ảnh, dùng làm Content-Type khi trả ảnh về trình duyệt.
    # image_file: tên file ảnh có sẵn trong static/img, chỉ dùng khi chưa upload ảnh.
    image = db.Column(db.LargeBinary, nullable=True)
    image_mime = db.Column(db.String(50), nullable=False, default="")
    image_file = db.Column(db.String(120), nullable=False, default="")

    description = db.Column(db.Text, nullable=False, default="")
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    category = db.relationship("Category", back_populates="products")

    @property
    def in_stock(self):
        """Dùng trong template: hiện nút 'Thêm vào giỏ' hay 'Hết hàng'."""
        return self.stock > 0

    @property
    def has_image(self):
        """True nếu sản phẩm có ảnh upload nằm trong database."""
        return bool(self.image)


class Order(db.Model):
    """Một đơn hàng của khách."""

    __tablename__ = "orders"

    # Trạng thái hợp lệ của đơn, admin chỉ được chuyển trong danh sách này
    STATUSES = ("pending", "confirmed", "shipping", "done", "cancelled")

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    total = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="pending")
    note = db.Column(db.String(255), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    user = db.relationship("User", back_populates="orders")
    items = db.relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(db.Model):
    """Một dòng trong đơn hàng: mua sản phẩm nào, số lượng bao nhiêu, giá lúc mua."""

    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)

    # Lưu giá TẠI THỜI ĐIỂM MUA. Nếu sau này admin đổi giá sản phẩm,
    # đơn hàng cũ vẫn giữ đúng số tiền khách đã trả.
    unit_price = db.Column(db.Integer, nullable=False, default=0)

    order = db.relationship("Order", back_populates="items")
    product = db.relationship("Product")

    @property
    def subtotal(self):
        return self.quantity * self.unit_price
