"""Nạp dữ liệu mẫu cho website.

Chạy một lần sau khi đã có database:
    python seed.py

Nếu database đã có dữ liệu, script sẽ hỏi có xoá làm lại không.
"""

import mimetypes
import os

from app import app, make_slug
from models import Category, Order, OrderItem, Product, User, db

# Thư mục chứa ảnh có sẵn:
# - <slug sản phẩm>.jpg  : ảnh thật của từng sản phẩm (ưu tiên dùng)
# - <slug danh mục>.svg  : ảnh dự phòng khi sản phẩm chưa có ảnh riêng
IMAGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img")


def read_image_bytes(filename):
    """Đọc file ảnh trong static/img thành bytes để lưu vào cột products.image."""
    path = os.path.join(IMAGE_DIR, filename)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return fh.read()


CATEGORIES = [
    ("PC", "pc", "Máy tính để bàn cấu hình sẵn và linh kiện rời."),
    ("Laptop", "laptop", "Laptop văn phòng, gaming, đồ hoạ."),
    ("Chuột", "chuot", "Chuột có dây và không dây cho công việc và chơi game."),
    ("Bàn phím", "ban-phim", "Bàn phím cơ, phím giả cơ, phím màng."),
    ("Tai nghe", "tai-nghe", "Tai nghe chụp tai, in-ear, có micro."),
    ("Màn hình", "man-hinh", "Màn hình từ 24 inch đến 32 inch."),
]

# (tên, giá, tồn kho, slug danh mục, mô tả)
PRODUCTS = [
    ("PC Gaming Ryzen 5", 15990000, 5, "pc", "CPU Ryzen 5 5600, RAM 16GB, SSD 512GB, RTX 3050."),
    ("PC Văn phòng Core i3", 7490000, 12, "pc", "CPU i3-12100, RAM 8GB, SSD 256GB, màn hình 22 inch kèm theo."),
    ("PC Đồ hoạ Ryzen 7", 24500000, 3, "pc", "Ryzen 7 5700G, RAM 32GB, SSD 1TB, RTX 4060."),
    ("Laptop Acer Aspire 3", 11900000, 8, "laptop", "i5-12450H, RAM 8GB, SSD 512GB, màn hình 15.6 inch."),
    ("Laptop Asus TUF Gaming", 21990000, 4, "laptop", "Ryzen 7 7735HS, RAM 16GB, RTX 4050, màn 144Hz."),
    ("Laptop Dell Inspiron 15", 14500000, 6, "laptop", "i5-1335U, RAM 16GB, SSD 512GB, vỏ nhôm."),
    ("Chuột Logitech G102", 390000, 40, "chuot", "Chuột gaming có dây, 8000 DPI, LED RGB."),
    ("Chuột Razer DeathAdder", 890000, 20, "chuot", "Cảm biến quang học 6400 DPI, thiết kế công thái học."),
    ("Chuột không dây Xiaomi", 250000, 60, "chuot", "Chuột văn phòng im lặng, pin AA, kết nối 2.4GHz."),
    ("Bàn phím cơ Akko 3068", 1290000, 15, "ban-phim", "Layout 65%, switch Akko CS, keycap PBT."),
    ("Bàn phím cơ Razer Cynosa", 1590000, 10, "ban-phim", "Phím cao su giả cơ, LED RGB, chống nước."),
    ("Bàn phím giả cơ Fuhlen", 320000, 55, "ban-phim", "Bàn phím văn phòng, layout full size, giá rẻ."),
    ("Tai nghe HyperX Cloud II", 1890000, 12, "tai-nghe", "Chụp tai, micro rời, jack 3.5mm, âm thanh 7.1 giả lập."),
    ("Tai nghe Sony WH-1000XM4", 5490000, 5, "tai-nghe", "Chống ồn chủ động, pin 30 giờ, Bluetooth."),
    ("Tai nghe in-ear XO", 180000, 80, "tai-nghe", "Tai nghe có dây, micro kèm theo, jack 3.5mm."),
    ("Màn hình Dell 24 inch", 3290000, 9, "man-hinh", "Full HD, 75Hz, tấm nền IPS, cổng HDMI."),
    ("Màn hình LG 27 inch", 4590000, 7, "man-hinh", "QHD 2K, 165Hz, IPS, hỗ trợ FreeSync."),
    ("Màn hình AOC 32 inch", 5990000, 4, "man-hinh", "QHD, 144Hz, viền mỏng cong 1500R."),
]


def seed_data():
    """Tạo toàn bộ dữ liệu mẫu. Gọi từ seed.py hoặc từ app.py lần chạy đầu."""
    category_map = {}
    for name, slug, description in CATEGORIES:
        category = Category(name=name, slug=slug, description=description)
        db.session.add(category)
        category_map[slug] = category
    db.session.flush()  # có id danh mục để gán cho sản phẩm

    for name, price, stock, category_slug, description in PRODUCTS:
        slug = make_slug(name)
        # Ưu tiên ảnh riêng của sản phẩm (vd. chuot-logitech-g102.jpg),
        # không có thì lấy ảnh SVG của danh mục (vd. chuot.svg)
        image_name = f"{slug}.jpg"
        if not os.path.exists(os.path.join(IMAGE_DIR, image_name)):
            image_name = f"{category_slug}.svg"
        # Nạp sẵn nội dung ảnh vào BLOB để demo có ảnh thật ngay trong database
        image_bytes = read_image_bytes(image_name)
        db.session.add(
            Product(
                name=name,
                slug=slug,
                price=price,
                stock=stock,
                image=image_bytes,
                image_mime=mimetypes.guess_type(image_name)[0] or "" if image_bytes else "",
                image_file=image_name if not image_bytes else "",
                description=description,
                category_id=category_map[category_slug].id,
                is_active=True,
            )
        )

    admin = User(username="admin", full_name="Quản trị viên", is_admin=True)
    admin.set_password("admin123")
    customer = User(username="khach", full_name="Nguyễn Văn Khách", is_admin=False)
    customer.set_password("khach123")
    db.session.add_all([admin, customer])
    db.session.flush()

    # Vài đơn mẫu để dashboard có số liệu khi demo (trạng thái khác nhau)
    sample_orders = [
        ("done", [("chuot-logitech-g102", 2), ("ban-phim-co-akko-3068", 1)]),
        ("shipping", [("tai-nghe-hyperx-cloud-ii", 1)]),
        ("pending", [("man-hinh-dell-24-inch", 1), ("chuot-khong-day-xiaomi", 2)]),
    ]
    for status, lines in sample_orders:
        order = Order(user_id=customer.id, status=status)
        db.session.add(order)
        db.session.flush()
        total = 0
        for slug, quantity in lines:
            product = Product.query.filter_by(slug=slug).one()
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=quantity,
                    unit_price=product.price,
                )
            )
            product.stock -= quantity
            total += product.price * quantity
        order.total = total

    db.session.commit()
    print(
        f"Da tao {len(CATEGORIES)} danh muc, {len(PRODUCTS)} san pham, "
        f"2 tai khoan, {len(sample_orders)} don mau."
    )


if __name__ == "__main__":
    with app.app_context():
        db.create_all()

        # Có dữ liệu rồi thì hỏi lại cho chắc
        if Category.query.count() > 0:
            answer = input("Database da co du lieu. Xoa het va tao lai? (y/N): ").strip().lower()
            if answer != "y":
                print("Da huy.")
                raise SystemExit(0)
            OrderItem.query.delete()
            Order.query.delete()
            db.session.commit()
            Product.query.delete()
            Category.query.delete()
            User.query.delete()
            db.session.commit()
            print("Da xoa du lieu cu.")

        seed_data()
        print("Xong. Chay 'python app.py' de mo website.")
