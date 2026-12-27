# GearPC — Website bán gear máy tính

Đồ án môn **Phần mềm mã nguồn mở**.

Website bán linh kiện / phụ kiện máy tính, viết bằng **Python + Flask + SQLite + Jinja2**.
Không dùng framework CSS, không gọi API ngoài — chạy hoàn toàn offline.

---

## 1. Công nghệ dùng

| Thành phần | Vai trò | Ghi chú |
|---|---|---|
| Python 3 | Ngôn ngữ | Đã test trên 3.14 |
| Flask | Web framework | Xử lý route, session, template |
| Flask-SQLAlchemy | ORM | Ánh xạ class Python ↔ bảng SQLite |
| SQLite | Cơ sở dữ liệu | 1 file `instance/gearshop.db`, không cần cài server |
| Jinja2 | Template engine | Flask tích hợp sẵn |
| Werkzeug | Hash mật khẩu | Flask tích hợp sẵn |
| CSS thuần | Giao diện | 1 file `static/css/style.css` |

---

## 2. Cách chạy

```bash
# 1. (khuyến nghị) tạo môi trường ảo
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

# 2. cài thư viện
pip install -r requirements.txt

# 3. tạo database + dữ liệu mẫu
python seed.py

# 4. chạy server
python app.py
```

Mở trình duyệt: **http://127.0.0.1:5000**

> Nếu lỡ xoá database: xoá file `instance/gearshop.db` rồi chạy lại `python seed.py`.
> Nếu chỉ chạy `python app.py` mà chưa có database, app tự tạo và tự nạp dữ liệu mẫu.

### Tài khoản mẫu

| Vai trò | Tên đăng nhập | Mật khẩu |
|---|---|---|
| Quản trị viên | `admin` | `admin123` |
| Khách hàng | `khach` | `khach123` |

---

## 3. Cấu trúc thư mục

```
DoAnPhanMemMaNguonMo/
├── app.py              # Route, cấu hình, decorator phân quyền  (~470 dòng)
├── models.py           # 5 bảng dữ liệu (class SQLAlchemy)
├── seed.py             # Dữ liệu mẫu
├── requirements.txt
├── README.md
├── VAN-DAP.md          # Câu hỏi vấn đáp + đáp án
├── instance/
│   └── gearshop.db     # Database SQLite (tự sinh, không cần commit)
├── static/
│   ├── css/style.css   # Toàn bộ giao diện
│   └── img/            # Ảnh sản phẩm (*.jpg, đặt theo slug) + ảnh danh mục dự phòng (*.svg)
└── templates/
    ├── base.html             # Khung chung: header, menu, footer, flash
    ├── error.html            # Trang 403 / 404
    ├── shop/
    │   ├── index.html        # Danh sách + lọc + tìm kiếm
    │   ├── detail.html       # Chi tiết sản phẩm
    │   ├── cart.html         # Giỏ hàng
    │   ├── checkout.html     # Xác nhận đặt hàng
    │   ├── orders.html       # Lịch sử đơn
    │   └── order_detail.html # Chi tiết 1 đơn
    ├── auth/
    │   ├── login.html
    │   └── register.html
    └── admin/
        ├── _layout.html      # Khung riêng của trang quản trị (sidebar)
        ├── dashboard.html
        ├── products.html
        ├── product_form.html # Dùng chung cho thêm + sửa
        ├── categories.html
        └── orders.html
```

Tại sao tách `models.py` khỏi `app.py`: nếu gộp, `app.py` sẽ dài hơn 700 dòng và
rất khó đọc khi vấn đáp. Tách ra mỗi file một việc rõ ràng — `models.py` chỉ mô tả
dữ liệu, `app.py` chỉ xử lý request.

---

## 4. Cơ sở dữ liệu

5 bảng, quan hệ như sau:

```
User ──1:n──> Order ──1:n──> OrderItem <──n:1── Product ──n:1──> Category
```

| Bảng | Cột quan trọng | Giải thích |
|---|---|---|
| `users` | username, password_hash, is_admin | `password_hash` là chuỗi băm, **không bao giờ lưu mật khẩu gốc** |
| `categories` | name, slug | `slug` là phần URL, ví dụ `ban-phim` |
| `products` | name, slug, price, stock, **image**, image_mime, image_file, is_active | `is_active = False` là ẩn khỏi cửa hàng. Ba cột ảnh: xem mục 5 |
| `orders` | user_id, total, status, note | `status` ∈ pending / confirmed / shipping / done / cancelled |
| `order_items` | order_id, product_id, quantity, **unit_price** | `unit_price` lưu giá lúc mua |

Chi tiết đáng chú ý: `OrderItem.unit_price` **không** đọc lại từ `Product.price`.
Nếu admin đổi giá hôm nay, đơn hàng năm ngoái vẫn giữ đúng số tiền khách đã trả.

---

## 5. Ảnh sản phẩm — lưu trong database

Ảnh **không** lưu thành file trên đĩa, mà lưu nhị phân ngay trong bảng `products`.
Ba cột, tên khớp đúng với thuộc tính trong class `Product` (`models.py`):

| Cột trong SQLite | Kiểu | Thuộc tính Python | Ý nghĩa |
|---|---|---|---|
| `image` | **BLOB** | `Product.image` | Nội dung file ảnh (bytes) |
| `image_mime` | VARCHAR(50) | `Product.image_mime` | Định dạng: `image/png`, `image/svg+xml`... |
| `image_file` | VARCHAR(120) | `Product.image_file` | Tên ảnh có sẵn trong `static/img`, dùng khi chưa upload |

Kiểm tra bằng SQL thấy đúng là BLOB:

```sql
SELECT id, name, image_mime, typeof(image), length(image) FROM products;
-- 1 | PC Gaming Ryzen 5 | image/jpeg | blob | 182322
```

**Cách phục vụ:** BLOB không nằm trong `static/` nên có route riêng
`GET /anh-san-pham/<id>` trong `app.py` — đọc `product.image`, trả về với
`Content-Type` lấy từ `image_mime`. Template gọi qua helper:

```jinja
<img src="{{ product_image_url(p) }}" alt="{{ p.name }}">
```

`product_image_url()` (đăng ký bằng `@app.template_global()`) tự chọn: có BLOB thì
dùng `/anh-san-pham/<id>`, không có thì dùng `/static/img/<image_file>`.

**Upload trong trang quản trị:** form sản phẩm có `enctype="multipart/form-data"`
và ô chọn file. Khi admin chọn file:

1. Kiểm tra đuôi file thuộc `ALLOWED_IMAGE_TYPES` (png, jpg, jpeg, gif, webp, svg).
2. Kiểm tra kích thước ≤ 4 MB (`MAX_CONTENT_LENGTH`, vượt thì Flask trả 413).
3. `file.read()` → gán thẳng vào `product.image`, `image_mime` lấy theo bảng
   `ALLOWED_IMAGE_TYPES`. Không ghi file nào ra đĩa.

Tick "Xoá ảnh đang lưu" thì `image = None`, quay về ảnh có sẵn.

Bảo mật cho route ảnh: header `X-Content-Type-Options: nosniff` (chặn trình duyệt
tự đoán định dạng) và `Content-Security-Policy: default-src 'none'` (chặn `<script>`
nhúng trong file SVG).

---

## 6. Các chức năng

### Khách chưa đăng nhập
- Xem danh sách sản phẩm, lọc theo 6 danh mục, tìm theo tên, sắp xếp theo giá.
- Xem chi tiết sản phẩm và sản phẩm cùng danh mục.
- Thêm / sửa / xoá sản phẩm trong giỏ hàng (giỏ lưu trong `session`).

### Khách đã đăng nhập
- Đặt hàng: kiểm tra tồn kho → tạo đơn → trừ kho → xoá giỏ.
- Xem danh sách đơn của mình và chi tiết từng đơn.
- **Không** xem được đơn của người khác (trả về 403).

### Quản trị viên (`is_admin = True`)
- **Bảng điều khiển**: doanh thu (chỉ tính đơn `done`), tổng đơn, tổng sản phẩm,
  số khách, số đơn theo từng trạng thái, top 5 bán chạy, sản phẩm sắp hết (dưới 5),
  5 đơn mới nhất.
- **Sản phẩm**: thêm / sửa / xoá. Sản phẩm đã có trong đơn hàng thì chỉ ẩn
  (`is_active = False`) chứ không xoá, để không làm hỏng lịch sử đơn.
- **Danh mục**: thêm / sửa / xoá (chặn xoá nếu danh mục còn sản phẩm).
- **Đơn hàng**: lọc theo trạng thái, đổi trạng thái, huỷ đơn (huỷ thì **hoàn hàng về kho**).

---

## 7. Luồng dữ liệu khi đặt hàng

```
1. Khách bấm "Thêm vào giỏ"
   POST /gio-hang-them/<id>
   → đọc số lượng, kẹp trong khoảng 1..stock
   → session['cart'] = {"7": 2}          # id sản phẩm -> số lượng

2. Khách bấm "Tiến hành đặt hàng"
   GET /dat-hang  (yêu cầu đăng nhập)
   → load_cart_items() đọc session, ghép với DB, tính tổng tiền

3. Khách xác nhận
   POST /dat-hang
   → kiểm tra lại tồn kho lần cuối (tránh trường hợp kho bị giảm trong lúc chờ)
   → INSERT orders            (status = pending)
   → INSERT order_items       (kèm unit_price hiện tại)
   → UPDATE products SET stock = stock - quantity
   → session['cart'] = {}
   → redirect /don-hang
```

---

## 8. Bảo mật ở mức đồ án

| Vấn đề | Cách xử lý | Vị trí |
|---|---|---|
| Mật khẩu lộ | Băm bằng `generate_password_hash` (scrypt) | `models.py` |
| Truy cập trái phép | Decorator `@login_required`, `@admin_required` | `app.py` |
| Xem đơn người khác | So sánh `order.user_id` với user hiện tại → 403 | `app.py` |
| XSS | Jinja2 tự escape `{{ }}` theo mặc định, không dùng `\|safe` cho input | template |
| SQL injection | Dùng ORM SQLAlchemy, không nối chuỗi SQL | toàn bộ |
| Open redirect | `safe_redirect_target()` chặn `//evil.com` | `app.py` |
| Xoá bằng link GET | Mọi thao tác xoá / sửa đều là `POST` | template |

**Chưa có:** CSRF token, rate limit, HTTPS. Xem `VAN-DAP.md` phần câu hỏi về CSRF.

---

## 9. Kiểm thử đã chạy

Không viết unit test (đồ án không yêu cầu), nhưng toàn bộ luồng đã được kiểm bằng
Flask test client và bằng curl trên server thật:

| # | Kịch bản | Kết quả |
|---|---|---|
| 1 | `GET /` | 200, có sản phẩm seed |
| 2 | `GET /?category=chuot` | Chỉ hiện sản phẩm chuột |
| 3 | `GET /?q=logitech` | Lọc đúng theo tên |
| 4 | Đăng nhập admin → `/admin` | 200 |
| 5 | Đăng nhập khách → `/admin` | **302** (bị chặn) |
| 6 | Chưa đăng nhập → `/don-hang` | **302** về trang đăng nhập |
| 7 | Thêm giỏ → đặt hàng | Đơn tạo, tồn kho giảm đúng, giỏ rỗng |
| 8 | Đặt khi kho đã giảm dưới số trong giỏ | Không tạo đơn, báo lỗi |
| 9 | Admin đổi đơn → `done` | Doanh thu dashboard tăng |
| 10 | Admin huỷ đơn | Tồn kho được hoàn lại |
| 11 | Thêm / sửa / xoá sản phẩm | Đúng, có kiểm tra giá âm & danh mục rỗng |
| 12 | Xoá sản phẩm đã bán | Chỉ ẩn, không xoá |
| 13 | Xoá danh mục còn sản phẩm | Bị chặn |
| 14 | Đăng ký trùng tên / mật khẩu không khớp | Bị chặn |
| 15 | `SELECT typeof(image), length(image)` | Toàn bộ 18 sản phẩm là `blob`, độ dài > 0 |
| 16 | `GET /anh-san-pham/1` | 200, `image/jpeg`, có `nosniff` + CSP |
| 17 | Upload PNG qua form admin | BLOB đúng bằng số byte gửi lên, mime `image/png` |
| 18 | Upload `.txt` / file không đuôi | Bị chặn, ảnh cũ không đổi |
| 19 | Upload ảnh > 4 MB | 413, trang lỗi thân thiện |
| 20 | Tick xoá ảnh | `image = NULL`, route ảnh trả 404, shop về ảnh mặc định |
| 21 | Tạo sản phẩm không upload ảnh | Dùng ảnh preset theo danh mục, trang chi tiết 200 |

---

## 10. Hạn chế và hướng mở rộng

- Không có thanh toán online (chỉ "thanh toán khi nhận hàng").
- Chưa có phân trang — danh sách hiện toàn bộ sản phẩm.
- Giỏ hàng nằm trong cookie session nên mất khi xoá cookie hoặc đổi trình duyệt.
- Mỗi sản phẩm chỉ có **một** ảnh; ảnh lớn không được resize trước khi lưu.
- Chưa có CSRF token.
- Chưa có API JSON cho app di động.

Cách mở rộng nếu được hỏi: thêm Flask-WTF cho CSRF, thêm phân trang bằng
`query.paginate()`, thêm bảng `Review` cho đánh giá sản phẩm, thêm `Flask-Migrate`
khi schema thay đổi, thêm bảng `product_images` nếu cần nhiều ảnh mỗi sản phẩm,
dùng Pillow để resize ảnh trước khi ghi BLOB.
