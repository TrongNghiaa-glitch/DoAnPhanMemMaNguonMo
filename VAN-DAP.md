# Câu hỏi vấn đáp thường gặp — GearPC

Mỗi câu gồm câu hỏi, câu trả lời ngắn (nói miệng), và chỗ code để mở ra chỉ.

---

## A. Tổng quan kiến trúc

### 1. Mô hình MVC thể hiện ở đâu trong đồ án?

- **Model**: `models.py` — 5 class `User`, `Category`, `Product`, `Order`, `OrderItem`
  ánh xạ thành 5 bảng. Không viết SQL tay, SQLAlchemy sinh SQL.
- **View**: `templates/` — Jinja2 render HTML. Không có logic nghiệp vụ ở đây,
  chỉ vòng lặp `{% for %}` và điều kiện `{% if %}`.
- **Controller**: các hàm route trong `app.py`, mỗi hàm ứng với 1 URL.

### 2. Tại sao chọn Flask mà không phải Django?

Flask là micro-framework: không bắt buộc cấu trúc thư mục, không có admin sẵn,
không có ORM mặc định. Với đồ án nhỏ thì Flask cho thấy rõ từng thành phần hoạt
động thế nào. Django có sẵn nhiều thứ (admin panel, auth) nhưng che mất cơ chế —
khi bị hỏi "cái này là gì" thì khó trả lời.

### 3. Tại sao dùng SQLite?

SQLite là file, không cần cài server, không cần cấu hình user/password. Cả
database nằm trong `instance/gearshop.db` nên chép thư mục là chạy được ở máy khác.
Đổi sang MySQL/PostgreSQL chỉ cần đổi `SQLALCHEMY_DATABASE_URI`, phần code
truy vấn giữ nguyên vì đã dùng ORM.

### 4. Tại sao tách `models.py` ra khỏi `app.py`?

Nếu gộp thì `app.py` khoảng 700 dòng, khó đọc. Tách ra: `models.py` chỉ nói
"dữ liệu có hình dạng gì", `app.py` chỉ nói "khi có request thì làm gì".

---

## B. Database / SQLAlchemy

### 5. Giải thích quan hệ giữa các bảng.

```
User   1 ── n  Order       (1 người đặt nhiều đơn)
Order  1 ── n  OrderItem   (1 đơn có nhiều dòng hàng)
Product n ── 1 Category    (nhiều sản phẩm thuộc 1 danh mục)
Product 1 ── n OrderItem   (1 sản phẩm nằm trong nhiều đơn)
```

Khai báo bằng `db.relationship()` và `db.ForeignKey()`. Ví dụ
`Product.category` cho phép viết `product.category.name` thay vì phải tự JOIN.

### 6. `db.relationship()` và `db.ForeignKey()` khác nhau thế nào?

- `ForeignKey` là ràng buộc **ở tầng database**: cột `category_id` trong bảng
  `products` phải trỏ tới một `id` có thật trong bảng `categories`.
- `relationship` là tiện ích **ở tầng Python**: cho phép đi từ object này sang
  object kia (`product.category`) mà không viết câu JOIN.

### 7. `back_populates` để làm gì?

Nối hai chiều của quan hệ. `Category.products` và `Product.category` là hai đầu
của cùng một quan hệ. Có `back_populates` thì khi gán `product.category = c`,
SQLAlchemy tự thêm `product` vào `c.products` mà không cần đồng bộ tay.

### 8. Tại sao `OrderItem` lưu `unit_price` mà không đọc `Product.price`?

Vì giá thay đổi theo thời gian. Khách mua chuột giá 390.000đ tháng trước; hôm nay
admin đổi giá 450.000đ. Nếu đơn cũ đọc lại `Product.price` thì lịch sử sai —
khách đã trả 390.000đ nhưng hệ thống ghi 450.000đ. Lưu `unit_price` là "đóng băng"
giá lúc mua. Đây gọi là **lưu ảnh chụp dữ liệu (snapshot)**.

### 9. `cascade="all, delete-orphan"` trong `Order.items` nghĩa là gì?

Khi xoá một `Order`, SQLAlchemy tự xoá luôn các `OrderItem` con của nó. Nếu không
có cascade thì xoá order sẽ lỗi vì còn dòng con tham chiếu tới (`FOREIGN KEY
constraint failed`).

### 10. `db.session.flush()` khác `db.session.commit()` thế nào?

- `flush()`: đẩy INSERT xuống database **trong transaction hiện tại**, để lấy
  được `id` tự tăng, nhưng **chưa** lưu vĩnh viễn.
- `commit()`: lưu vĩnh viễn và đóng transaction.

Trong `checkout()` phải `flush()` sau khi tạo `Order` để có `order.id` gán cho
các `OrderItem`. Nếu chỉ `commit()` cuối cùng thì các `OrderItem` chưa biết
`order_id`.

### 11. Làm sao đếm doanh thu?

```python
db.session.query(func.coalesce(func.sum(Order.total), 0)) \
    .filter(Order.status == "done").scalar()
```

`func.sum` là hàm tổng hợp SQL. `coalesce(..., 0)` tránh trả về `None` khi chưa
có đơn nào. Chỉ tính đơn `done` vì đơn đang giao chưa chắc đã thu được tiền.

### 12. Top 5 bán chạy tính thế nào?

```python
db.session.query(Product.name, func.sum(OrderItem.quantity).label("sold")) \
    .join(OrderItem, OrderItem.product_id == Product.id) \
    .join(Order, Order.id == OrderItem.order_id) \
    .filter(Order.status != "cancelled") \
    .group_by(Product.id) \
    .order_by(func.sum(OrderItem.quantity).desc()).limit(5)
```

`GROUP BY` gộp theo sản phẩm, `SUM(quantity)` cộng số lượng, loại đơn đã huỷ
vì huỷ thì không tính là đã bán.

### 13. N+1 query là gì, đồ án có bị không?

N+1 là khi load 1 danh sách rồi vòng lặp truy vấn từng phần tử → 1 + N câu SQL.
Ví dụ template in `item.product.name` cho 10 dòng hàng: lần đầu load `Order`,
sau đó mỗi `item.product` là 1 query nếu chưa eager load.

Đồ án **có** chỗ này ở trang chi tiết đơn nhưng quy mô nhỏ (dữ liệu demo) nên
không ảnh hưởng. Cách sửa: thêm `lazy="joined"` vào relationship, hoặc dùng
`db.joinedload(Order.items).joinedload(OrderItem.product)`.

---

## C. Session / Đăng nhập / Bảo mật

### 14. Session của Flask hoạt động thế nào?

Flask lưu session **phía client** trong cookie. Cookie chứa dữ liệu đã được ký
bằng `SECRET_KEY`. Khi request tới, Flask kiểm tra chữ ký; nếu ai sửa nội dung
cookie thì chữ ký sai → Flask bỏ session.

Nghĩa là: nội dung cookie **đọc được** (không mã hoá) nhưng **không sửa được**.

### 15. Mật khẩu được lưu thế nào? Có ai đọc được không?

Không ai đọc được. `generate_password_hash()` băm mật khẩu bằng scrypt (có salt
ngẫu nhiên) thành chuỗi như `scrypt:32768:8:1$m6S...`. Khi đăng nhập,
`check_password_hash(hash, mật_khẩu_nhập)` băm lại rồi so sánh.

Không thể đảo ngược hash để lấy mật khẩu gốc. Salt ngẫu nhiên làm hai người cùng
mật khẩu vẫn có hash khác nhau → chống bảng tra (rainbow table).

### 16. Tại sao không dùng `md5` hay `sha256` trực tiếp?

Vì chúng quá nhanh — máy có thể thử hàng tỷ mật khẩu mỗi giây. scrypt/argon2
**cố tình chậm** và tốn RAM, khiến tấn công brute-force đắt hơn nhiều lần.
Werkzeug 3 mặc định đã dùng scrypt.

### 17. Decorator `@login_required` chạy như thế nào?

```python
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            flash("Bạn cần đăng nhập để tiếp tục.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper
```

`@login_required` **bọc** hàm gốc: Flask gọi `wrapper` trước, `wrapper` kiểm tra
đăng nhập rồi mới gọi `view`. `@wraps` giữ lại tên và docstring của hàm gốc
để Flask vẫn map đúng route.

### 18. Khách có sửa URL để vào `/admin` không?

Có thể gõ URL, nhưng `@admin_required` kiểm tra `user.is_admin`. Không phải admin
thì redirect về `/` kèm thông báo. Đã kiểm thử: khách đăng nhập gọi `/admin` trả
về **302**, không phải 200.

### 19. Khách có xem được đơn của người khác bằng cách đổi `order_id` trên URL không?

Không:

```python
if order.user_id != user.id and not user.is_admin:
    abort(403)
```

Đây là kiểm tra **ở tầng nghiệp vụ** — không tin dữ liệu client gửi lên.

### 20. Đồ án chống SQL Injection thế nào?

Không nối chuỗi SQL. Mọi truy vấn đi qua ORM:

```python
Product.query.filter(Product.name.ilike(f"%{keyword}%"))
```

SQLAlchemy dùng **parameterized query** — giá trị `keyword` được truyền thành
tham số rời, không được ghép vào câu SQL. Kể cả nhập `'; DROP TABLE products; --`
thì đó chỉ là chuỗi cần tìm, không phải lệnh SQL.

### 21. Chống XSS thế nào?

Jinja2 tự động escape mọi biến trong `{{ }}`:
`<script>` thành `&lt;script&gt;`. Code **không** dùng filter `|safe` ở bất kỳ
chỗ nào nhận dữ liệu người dùng. Nếu dùng `|safe` thì mới có nguy cơ XSS.

### 22. CSRF là gì? Đồ án có phòng không?

CSRF (Cross-Site Request Forgery): trang web độc hại lừa trình duyệt của người
đã đăng nhập gửi request POST tới site mình. Ví dụ form ẩn gửi
`POST /admin/san-pham/5/xoa`.

Cách phòng chuẩn: mỗi form có token ngẫu nhiên, server kiểm tra token. Flask-WTF
tự làm việc này.

**Đồ án chưa phòng CSRF.** Trả lời trung thực: đây là hạn chế đã biết, đã ghi
trong README mục "Hạn chế". Cách khắc phục: cài `Flask-WTF`, bật `CSRFProtect(app)`,
thêm `{{ csrf_token() }}` vào mỗi form.

### 23. Open redirect là gì? Code có bị không?

Khi chuyển hướng theo tham số `?next=...`, kẻ tấn công có thể đặt
`?next=//evil.com`. Trình duyệt hiểu `//evil.com` là site khác.

Đồ án chặn bằng `safe_redirect_target()`:

```python
if value and value.startswith("/") and not value.startswith("//"):
    return value
return url_for(fallback_endpoint)
```

Chỉ cho phép đường dẫn nội bộ.

### 24. `SECRET_KEY` để làm gì? Có nên để trong code không?

`SECRET_KEY` dùng để ký cookie session. Nếu lộ, người khác có thể tự tạo cookie
giả mạo (giả làm admin).

Trong đồ án key đặt mặc định để dễ chạy, nhưng code đã cho phép override bằng
biến môi trường:

```python
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "do-an-gear-pc-secret")
```

Khi triển khai thật thì **bắt buộc** đặt qua biến môi trường, không commit vào git.

---

## D. Giỏ hàng và xử lý nghiệp vụ

### 25. Tại sao giỏ hàng lưu trong session mà không tạo bảng `Cart`?

Vì giỏ hàng là dữ liệu tạm, không cần lưu lâu dài. Lợi ích:
- Khách chưa đăng nhập vẫn thêm giỏ được (không cần `user_id`).
- Không cần thêm bảng, không cần dọn dữ liệu rác.
- Đơn giản, dễ giải thích.

Hạn chế: đổi trình duyệt hoặc xoá cookie là mất giỏ. Nếu yêu cầu "giỏ hàng đồng
bộ giữa các thiết bị" thì buộc phải có bảng `Cart` gắn với `user_id`.

### 26. Cấu trúc dữ liệu giỏ hàng?

```python
session['cart'] = {"7": 2, "12": 1}   # product_id -> số lượng
```

Key phải là **chuỗi** vì session được serialize thành JSON, mà JSON object key
luôn là chuỗi. Trong code có `str(k)` khi ghi và `int(product_id)` khi đọc.

### 27. Nếu sản phẩm trong giỏ bị admin xoá thì sao?

`load_cart_items()` kiểm tra từng id:

```python
product = db.session.get(Product, int(product_id))
if product is None or not product.is_active:
    cart.pop(product_id, None)
    continue
```

Sản phẩm không còn thì tự loại khỏi giỏ và ghi lại session. Không bị lỗi
`AttributeError: 'NoneType'`.

### 28. Tại sao phải kiểm tra tồn kho hai lần (lúc thêm giỏ và lúc đặt hàng)?

Lúc thêm giỏ kiểm tra để báo sớm cho khách. Nhưng giữa lúc thêm giỏ và lúc bấm
đặt hàng có thể có người khác mua hết. Nên lúc `POST /dat-hang` phải kiểm tra
lại — đây là **kiểm tra sau cùng trước khi ghi dữ liệu**.

Trong thực tế cần khoá dòng (`SELECT ... FOR UPDATE`) để tránh race condition;
SQLite khoá cả file khi ghi nên ở quy mô đồ án là đủ.

### 29. Huỷ đơn tại sao phải hoàn kho?

Vì lúc đặt hàng đã trừ `stock`. Huỷ mà không hoàn thì kho bị mất hàng "ảo" —
số thực tế nhiều hơn số hệ thống ghi.

```python
if new_status == "cancelled" and order.status != "cancelled":
    for item in order.items:
        item.product.stock += item.quantity
```

Điều kiện `order.status != "cancelled"` để tránh hoàn hai lần khi bấm huỷ lại.

### 30. Xoá sản phẩm đã có trong đơn hàng thì sao?

Không xoá cứng, chỉ đặt `is_active = False`:

```python
used = OrderItem.query.filter_by(product_id=product.id).first()
if used:
    product.is_active = False     # ẩn khỏi cửa hàng
else:
    db.session.delete(product)    # chưa ai mua thì xoá thật
```

Nếu xoá cứng, các `OrderItem` cũ trỏ tới `product_id` không còn tồn tại → trang
chi tiết đơn cũ sẽ lỗi. Đây gọi là **xoá mềm (soft delete)**.

---

## E. Template / Giao diện

### 31. Template inheritance hoạt động thế nào?

`base.html` định nghĩa khung (header, menu, footer) và các block rỗng
`{% block content %}`. File con dùng `{% extends "base.html" %}` rồi điền vào
block. Nhờ vậy sửa menu chỉ cần sửa một file.

`admin/_layout.html` cũng `extends base.html` và thêm sidebar — các trang admin
`extends "admin/_layout.html"`. Đây là kế thừa **hai tầng**.

### 32. `url_for()` để làm gì, sao không viết thẳng `/san-pham/abc`?

`url_for('product_detail', slug=p.slug)` sinh URL từ **tên hàm** + tham số.
Lợi ích: đổi route (ví dụ `/san-pham` thành `/product`) chỉ sửa một chỗ, không
phải tìm thay toàn bộ template. Nó cũng tự xử lý prefix khi app chạy dưới
sub-path.

### 33. `context_processor` để làm gì?

Cho phép biến có mặt trong **mọi** template mà không phải truyền tay từng route:

```python
@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "cart_count": ..., "categories": ...}
```

Nhờ vậy header hiện được số món trong giỏ ở mọi trang.

### 34. Template filter `|vnd` hoạt động thế nào?

```python
@app.template_filter("vnd")
def format_vnd(value):
    return f"{int(value):,}".replace(",", ".") + " đ"
```

Đăng ký hàm với tên `vnd`, Jinja2 cho dùng `{{ p.price|vnd }}` →
`1.290.000 đ`. Filter chỉ để hiển thị, **không** thay đổi giá trị trong database.

### 35. Flash message là gì?

`flash("Đã thêm vào giỏ", "success")` ghi một thông báo vào session. Lần render
tiếp theo, `get_flashed_messages()` lấy ra và hiển thị **một lần** rồi xoá.
Dùng sau redirect để báo kết quả thao tác trước đó.

---

## F. Câu hỏi về ảnh sản phẩm

### 36. Ảnh sản phẩm được lưu ở đâu?

Trong chính database, bảng `products`, cột `image` kiểu **BLOB**. Không có file
ảnh nào trên đĩa. Ba cột liên quan, tên khớp với thuộc tính Python:

| Cột SQLite | Thuộc tính Python | Kiểu SQLAlchemy |
|---|---|---|
| `image` | `Product.image` | `db.LargeBinary` → BLOB |
| `image_mime` | `Product.image_mime` | `db.String(50)` |
| `image_file` | `Product.image_file` | `db.String(120)` |

Kiểm chứng: `SELECT typeof(image), length(image) FROM products;` trả về
`blob | 975`.

### 37. Tại sao lưu BLOB trong database thay vì lưu đường dẫn file?

Lưu đường dẫn (cách cũ): database chỉ có chuỗi `"chuot.svg"`, file thật nằm ở
`static/img/`. Cách này nhẹ và nhanh, nhưng database **không tự chứa** nội dung
ảnh — backup database không đủ, phải backup cả thư mục ảnh; đổi máy dễ mất ảnh.

Lưu BLOB: cả ảnh nằm trong database. Backup 1 file `.db` là đủ. Đúng yêu cầu
"ảnh có hiển thị trong database".

Đánh đổi: database phình to, mỗi lần `SELECT *` sẽ kéo theo dữ liệu ảnh. Quy mô
đồ án (18 sản phẩm) không đáng kể; với hệ thống lớn thì thường lưu file trên
đĩa/S3 và chỉ lưu đường dẫn.

### 38. BLOB lớn như vậy, có làm chậm trang danh sách không?

Có nguy cơ, vì `Product.query.all()` sẽ nạp cả BLOB vào bộ nhớ. Đồ án chấp nhận
vì dữ liệu nhỏ. Với dữ liệu lớn nên trì hoãn nạp cột này:

```python
image = db.deferred(db.Column(db.LargeBinary))
```

`deferred` khiến SQLAlchemy chỉ `SELECT` cột `image` khi thực sự truy cập
`product.image`. Đây là câu trả lời tốt nếu bị hỏi sâu.

### 39. Ảnh nằm trong database thì làm sao trình duyệt hiển thị được?

Không dùng `url_for('static')` được vì ảnh không nằm trong `static/`. Phải có
route riêng `/anh-san-pham/<id>` đọc BLOB và trả về như response nhị phân:

```python
response = make_response(bytes(product.image))
response.headers["Content-Type"] = product.image_mime
```

Trong template dùng helper `product_image_url(p)` (`@app.template_global`) để
tự chọn giữa route ảnh DB và ảnh SVG có sẵn.

### 40. Upload file có rủi ro gì? Đã phòng thế nào?

| Rủi ro | Cách phòng |
|---|---|
| Upload file thực thi (`.php`, `.exe`, `.py`) | Whitelist đuôi: chỉ png/jpg/jpeg/gif/webp/svg. Từ chối `.txt`, file không đuôi |
| File quá lớn làm đầy DB / treo server | `MAX_CONTENT_LENGTH = 4 MB`, vượt thì Flask trả 413 |
| Trình duyệt đoán sai định dạng rồi chạy như HTML/JS | Header `X-Content-Type-Options: nosniff` |
| SVG chứa `<script>` chạy khi mở ảnh trực tiếp | Header `Content-Security-Policy: default-src 'none'` |
| Tin `Content-Type` do client gửi | Không dùng `file.content_type`; `image_mime` lấy từ **bảng tra theo đuôi** `ALLOWED_IMAGE_TYPES` |
| Ghi file ra đĩa bị path traversal (`../../etc`) | Không ghi file nào — `file.read()` vào thẳng BLOB, tên file bị bỏ |

Điểm quan trọng: **không tin dữ liệu client gửi**. Tên file, `Content-Type`
đều do trình duyệt gửi lên nên không dùng để quyết định.

### 41. Vì sao `image` phải `nullable=True`?

Vì có sản phẩm chưa upload ảnh. `None` nghĩa là "không có ảnh trong DB", khi đó
`has_image` trả `False` và template dùng ảnh SVG có sẵn. Nếu `nullable=False`
thì không tạo được sản phẩm mới khi chưa có ảnh.

Lưu ý: chuỗi rỗng `b""` và `None(BLOB NULL)` khác nhau — code kiểm tra bằng
`if product.image:` (chặn cả hai).

---

## G. Câu hỏi khó hơn (nếu giáo viên hỏi sâu)

### 42. Nếu hai khách cùng đặt món cuối cùng một lúc thì sao?

Cả hai đều qua bước kiểm tra `quantity > stock` trước khi ghi → có thể cả hai
đều thấy còn hàng và cùng tạo đơn, làm `stock` âm.

Cách xử lý đúng: khoá dòng khi đọc (`SELECT ... FOR UPDATE` trong MySQL/Postgres),
hoặc dùng câu UPDATE có điều kiện:
`UPDATE products SET stock = stock - :q WHERE id = :id AND stock >= :q`
rồi kiểm tra số dòng bị ảnh hưởng. Nếu bằng 0 thì không đủ hàng.

Với SQLite, ghi tuần tự và khoá file nên rủi ro thấp hơn — nhưng vẫn là điểm
cần nói rõ là đồ án chưa xử lý triệt để.

### 43. Tại sao dùng SQLAlchemy thay vì viết SQL tay?

- An toàn injection (parameterized query mặc định).
- Đổi database chỉ đổi URI.
- Code Python đọc hiểu hơn chuỗi SQL.
- Có quan hệ object, không phải tự JOIN thủ công.

Nhược điểm: không kiểm soát được SQL sinh ra, đôi khi sinh query không tối ưu
(ví dụ N+1 ở câu 13).

### 44. Nếu dữ liệu lên hàng triệu sản phẩm thì sao?

- Thêm index: `db.Index` trên `Product.slug`, `Product.category_id`, `Order.user_id`.
- Phân trang thay vì `.all()`.
- `SELECT` chỉ cột cần dùng.
- Chuyển sang PostgreSQL, dùng connection pool.
- Cache danh mục bằng `flask-caching`.

### 45. Làm sao biết code chạy đúng?

Ba lớp:
1. Test client chạy trong process, không cần server (dùng cho logic).
2. Curl trên server thật (kiểm tra cookie, redirect, static file).
3. Mở trình duyệt xem giao diện.

Bảng kiểm thử 14 mục ở README mục 8 là kết quả đã chạy thật.

### 46. Nếu phải thêm chức năng đánh giá sản phẩm, làm thế nào?

1. Thêm model `Review(id, product_id, user_id, rating, comment, created_at)`.
2. Quan hệ: `Product.reviews`, `User.reviews`.
3. Route `POST /san-pham/<slug>/danh-gia` có `@login_required`.
4. Ràng buộc: mỗi user chỉ đánh giá 1 lần / sản phẩm (unique constraint trên
   `(product_id, user_id)`), và chỉ được đánh giá khi đã có đơn `done` chứa sản phẩm đó.
5. Hiển thị trung bình: `func.avg(Review.rating)`.

---

## H. Mẹo khi vấn đáp

- **Không biết thì nói không biết**, rồi nói hướng tìm hiểu. Đoán bừa dễ sai
  và bị hỏi tiếp.
- Câu nào cũng nên dẫn được tới **file + hàm cụ thể**. Mở sẵn các file trong
  editor: `app.py`, `models.py`, `templates/base.html`.
- Bốn điểm mạnh nên chủ động nêu: **lưu `unit_price`**, **decorator phân quyền**,
  **soft delete sản phẩm**, **ảnh lưu BLOB trong database có whitelist + CSP**.
- Ba điểm yếu nên chủ động thừa nhận: **thiếu CSRF**, **chưa phân trang**,
  **chưa xử lý race condition khi hết hàng**.
