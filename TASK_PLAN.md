# KẾ HOẠCH PHÂN CÔNG PHÁT TRIỂN — HỆ THỐNG QUẢN LÝ CỬA HÀNG ÁO DÀI

Tài liệu phân công chi tiết cho **nhóm 6 thành viên**, chia nhỏ công việc theo từng phân hệ để hạn chế tối đa xung đột Git (merge conflict) và đảm bảo mỗi thành viên có **6–7 commit chất lượng/ngày**.

---

## 1. Quy Trình Làm Việc Với GitHub (Bắt Buộc)

1. **Cập nhật code mới nhất trước khi làm:**
   ```bash
   git checkout main
   git pull origin main
   ```
2. **Tạo nhánh riêng cho từng thành viên:**
   - Thành viên 1: `feature/tv1-storefront`
   - Thành viên 2: `feature/tv2-cart-checkout`
   - Thành viên 3: `feature/tv3-products-inventory`
   - Thành viên 4: `feature/tv4-orders-tracking`
   - Thành viên 5: `feature/tv5-crm-appointments`
   - Thành viên 6: `feature/tv6-reports-auth-qa`
   ```bash
   git checkout -b feature/tv1-storefront
   ```
3. **Làm xong 1 đầu việc nhỏ → commit ngay theo chuẩn Conventional Commits:**
   - `feat(scope): ...` (tính năng mới)
   - `fix(scope): ...` (sửa lỗi)
   - `style(scope): ...` (chỉnh giao diện/CSS)
   - `refactor(scope): ...` (tối ưu cấu trúc code)
   - `test(scope): ...` (viết kiểm thử)
   - `docs: ...` (cập nhật tài liệu)
4. **Cuối ngày đẩy nhánh và tạo Pull Request (PR) vào `main`:**
   ```bash
   git push origin feature/tvX-...
   ```
   - **Thứ tự gộp PR khuyến nghị để tránh conflict:** `TV3` → `TV5` → `TV2` → `TV4` → `TV1` → `TV6`.

---

## 2. Phân Công Chi Tiết Theo Thành Viên (Ngày 1 — 7 Commit/Người)

### Thành viên 1 — Giao diện Cửa hàng & Trải nghiệm Khách hàng (Storefront UI/UX)
- **Nhánh:** `feature/tv1-storefront`
- **File chính:** `static/css/style.css`, phần Storefront trong `templates/index.html` & `static/js/app.js`

- [ ] **Commit 1:** `feat(store): add product detail modal when clicking on Ao Dai card`
  - Bấm vào thẻ sản phẩm mở modal xem chi tiết đầy đủ (chất liệu, bảng size gợi ý, mô tả, nút thêm giỏ).
- [ ] **Commit 2:** `feat(store): add real product image URL support with fallback banner`
  - Hiển thị hình ảnh áo dài từ URL (nếu có), tự động fallback sang nền màu nếu trống.
- [ ] **Commit 3:** `feat(store): add price range filter (under 1M, 1M-2M, over 2M)`
  - Thêm bộ lọc theo khoảng giá trên thanh lọc sản phẩm.
- [ ] **Commit 4:** `feat(store): add wishlist / favorite Ao Dai feature using localStorage`
  - Thêm nút ❤️ yêu thích và bộ lọc xem danh sách áo dài đã lưu.
- [ ] **Commit 5:** `style(ui): improve mobile responsive layout for navbar and filter bar`
  - Tối ưu hiển thị thanh điều hướng, thanh lọc và lưới sản phẩm trên điện thoại.
- [ ] **Commit 6:** `style(ui): add skeleton loading animation while fetching products`
  - Thêm hiệu ứng skeleton loading mượt mà trong lúc tải sản phẩm.
- [ ] **Commit 7:** `feat(ui): add footer with store address, hotline, and opening hours`
  - Thêm chân trang (Footer) chứa địa chỉ tiệm, số hotline, giờ mở cửa.

---

### Thành viên 2 — Giỏ hàng, Thanh toán & Khuyến mãi (Cart & Checkout)
- **Nhánh:** `feature/tv2-cart-checkout`
- **File chính:** Drawer giỏ hàng trong `templates/index.html`, `static/js/app.js`, API `/api/store/voucher` & `/api/store/checkout` trong `app.py`

- [ ] **Commit 1:** `feat(cart): add clear-all-cart button with confirmation prompt`
  - Thêm nút "Xóa tất cả" trong giỏ hàng có hộp thoại xác nhận.
- [ ] **Commit 2:** `feat(cart): validate Vietnamese phone number format in checkout form`
  - Kiểm tra định dạng SĐT Việt Nam (10 số bắt đầu bằng `0`) cả frontend và backend.
- [ ] **Commit 3:** `feat(cart): calculate shipping fee and free-shipping threshold (orders >= 1.5M)`
  - Tự động tính phí giao hàng 30.000đ, miễn phí giao hàng cho đơn từ 1.500.000đ.
- [ ] **Commit 4:** `feat(cart): display bank transfer QR info when selecting bank transfer`
  - Khi chọn "Chuyển khoản ngân hàng", hiển thị thông tin số tài khoản & nội dung chuyển khoản tự động.
- [ ] **Commit 5:** `feat(voucher): add Voucher model and admin API to manage discount codes`
  - Tạo bảng `Voucher` trong `models.py` để quản lý mã giảm giá linh hoạt (hạn dùng, lượt dùng).
- [ ] **Commit 6:** `feat(cart): sync cart prices and stock with server when opening drawer`
  - Tự kiểm tra lại giá bán và tồn kho mới nhất khi khách mở giỏ hàng.
- [ ] **Commit 7:** `fix(cart): preserve customer info in localStorage for faster repeat checkout`
  - Ghi nhớ họ tên, SĐT, địa chỉ khách hàng cho lần đặt hàng tiếp theo.

---

### Thành viên 3 — Quản lý Sản phẩm & Kho hàng (Products & Inventory)
- **Nhánh:** `feature/tv3-products-inventory`
- **File chính:** `models.py`, API sản phẩm/nhập kho trong `app.py`, tab Sản phẩm & Nhập kho

- [ ] **Commit 1:** `feat(product): add image_url field to AoDaiProduct model and form`
  - Thêm cột `image_url` vào `AoDaiProduct` và ô nhập link ảnh trong modal thêm/sửa sản phẩm.
- [ ] **Commit 2:** `feat(product): add quick toggle business status button in product table`
  - Nút bật/tắt nhanh `Đang kinh doanh` / `Ngừng kinh doanh` ngay trên bảng sản phẩm.
- [ ] **Commit 3:** `feat(inventory): add quick restock button directly from low-stock alert table`
  - Bấm "Nhập nhanh" ở bảng cảnh báo sắp hết hàng để điền sẵn sản phẩm & số lượng gợi ý vào form nhập kho.
- [ ] **Commit 4:** `feat(inventory): add stock adjustment log table for inventory history`
  - Tạo bảng lưu lịch sử biến động tồn kho (nhập hàng, bán online, hủy đơn).
- [ ] **Commit 5:** `feat(inventory): add search and date filter for stock receipts`
  - Thêm tìm kiếm theo nhà cung cấp và lọc theo ngày ở lịch sử phiếu nhập kho.
- [ ] **Commit 6:** `feat(product): add inline threshold update for low-stock warning`
  - Cho phép chỉnh nhanh ngưỡng cảnh báo tồn kho tối thiểu trực tiếp trên bảng.
- [ ] **Commit 7:** `refactor(product): move product and inventory routes into Blueprint`
  - Tách nhóm route sản phẩm & nhập kho sang `routes/inventory.py`.

---

### Thành viên 4 — Quản lý Đơn hàng & Tra cứu Vận đơn (Orders & Tracking)
- **Nhánh:** `feature/tv4-orders-tracking`
- **File chính:** API `/api/orders` & `/api/store/orders/lookup`, tab Đơn hàng & Tra cứu đơn

- [ ] **Commit 1:** `feat(orders): add create-POS-order modal supporting multiple products`
  - Form tạo đơn bán tại quầy cho nhân viên (chọn được nhiều sản phẩm áo dài trong 1 đơn).
- [ ] **Commit 2:** `feat(orders): add order detail modal showing full items and notes`
  - Bấm vào mã đơn hàng trong bảng Quản trị để xem chi tiết đầy đủ đơn hàng.
- [ ] **Commit 3:** `feat(orders): add print invoice view for orders`
  - Nút "🖨️ In hóa đơn" trình bày gọn đẹp sẵn sàng in (`window.print()`).
- [ ] **Commit 4:** `feat(orders): add search by order code, customer name, or phone in admin`
  - Thêm ô tìm kiếm nhanh đơn hàng trong trang Quản trị.
- [ ] **Commit 5:** `feat(track): display visual progress stepper for order status lookup`
  - Thanh tiến trình 5 bước (`Chờ xác nhận` → `Đã xác nhận` → `Chuẩn bị` → `Đang giao` → `Hoàn thành`) ở trang Tra cứu đơn.
- [ ] **Commit 6:** `feat(track): allow customer to cancel order while status is pending`
  - Cho phép khách hàng tự hủy đơn ở trang Tra cứu khi đơn vẫn ở trạng thái `Chờ xác nhận` (tự động hoàn kho).
- [ ] **Commit 7:** `refactor(orders): move order routes into routes/orders.py Blueprint`
  - Tách nhóm route đơn hàng sang `routes/orders.py`.

---

### Thành viên 5 — Khách hàng, Số đo Áo dài & Lịch hẹn thử đồ (CRM)
- **Nhánh:** `feature/tv5-crm-appointments`
- **File chính:** `models.py`, API khách hàng & lịch hẹn, tab Khách hàng & Lịch hẹn thử đồ

- [ ] **Commit 1:** `feat(crm): add body measurement fields (height, bust, waist, hip) to Customer`
  - Bổ sung số đo khách hàng (chiều cao, vòng ngực, vòng eo, vòng mông, dài áo) vào bảng `Customer`.
- [ ] **Commit 2:** `feat(crm): add edit customer modal including measurements update`
  - Thêm nút "Sửa" để cập nhật thông tin liên hệ và số đo may/thử áo dài.
- [ ] **Commit 3:** `feat(crm): add customer purchase history modal`
  - Bấm vào tên khách hàng để xem toàn bộ lịch sử đơn hàng đã mua.
- [ ] **Commit 4:** `feat(crm): classify customer tier (Moi / Than thiet / VIP) by spending`
  - Gắn nhãn hạng thành viên tự động theo tổng chi tiêu.
- [ ] **Commit 5:** `feat(appointment): add Appointment model for fitting and delivery schedule`
  - Tạo bảng `Appointment` lưu lịch hẹn thử đồ, ngày giao áo và ngày trả áo.
- [ ] **Commit 6:** `feat(appointment): add API and admin tab to manage fitting appointments`
  - API CRUD và tab `📅 Lịch hẹn thử đồ` trong Cổng Quản trị.
- [ ] **Commit 7:** `feat(appointment): add public booking form for customers to book fitting`
  - Form đặt lịch hẹn đến tiệm đo & thử áo dài ngay trên trang Cửa hàng.

---

### Thành viên 6 — Báo cáo Thống kê, Bảo mật & Kiểm thử (Reports, Auth & QA)
- **Nhánh:** `feature/tv6-reports-auth-qa`
- **File chính:** API dashboard/reports, `tests/`, `README.md`

- [ ] **Commit 1:** `feat(reports): add revenue summary API grouped by date and sales channel`
  - API thống kê doanh thu theo ngày/tháng, tách rõ kênh `Online` và `Tại quầy`.
- [ ] **Commit 2:** `feat(reports): add top-selling Ao Dai products ranking API and table`
  - Bảng xếp hạng Top 5 mẫu áo dài bán chạy nhất trên Dashboard.
- [ ] **Commit 3:** `feat(reports): add revenue chart using Chart.js in admin dashboard`
  - Vẽ biểu đồ cột/đường doanh thu trực quan trên trang Tổng quan.
- [ ] **Commit 4:** `feat(reports): add export CSV button for orders and products`
  - Nút xuất danh sách đơn hàng / sản phẩm ra file `.csv` mở bằng Excel.
- [ ] **Commit 5:** `feat(auth): add change-password API and modal for logged-in staff`
  - Tính năng tự đổi mật khẩu cho nhân viên/quản lý đang đăng nhập.
- [ ] **Commit 6:** `test(api): add pytest cases for stock receipts, customer CRM, and appointments`
  - Bổ sung bộ test tự động cho phiếu nhập kho, CRM và lịch hẹn.
- [ ] **Commit 7:** `docs: update README.md with architecture, features, demo accounts, and live URL`
  - Cập nhật `README.md` đầy đủ hướng dẫn cài đặt, tính năng, tài khoản mẫu và link web online.

---

## 3. Lộ Trình Mở Rộng Cho Các Ngày Tiếp Theo

### Ngày 2 — Nâng cao trải nghiệm & tối ưu
- **TV1:** Đánh giá/nhận xét sản phẩm (số sao + bình luận), banner khuyến mãi trượt.
- **TV2:** Lịch sử các đơn vừa đặt lưu nhanh trên trình duyệt, cảnh báo hết hàng real-time trước khi bấm đặt.
- **TV3:** Quản lý biến thể nhiều size (`S`, `M`, `L`, `XL`) trên cùng một mẫu áo dài, xuất báo cáo tồn kho.
- **TV4:** Lịch sử thay đổi trạng thái đơn hàng (ai đổi, lúc mấy giờ), xuất phiếu giao hàng.
- **TV5:** Nhắc lịch hẹn thử đồ sắp tới trong ngày trên Dashboard, tìm kiếm khách hàng theo số đo/hạng.
- **TV6:** Báo cáo lợi nhuận (doanh thu bán trừ giá vốn nhập), nâng độ phủ test `pytest` cho toàn bộ API.

### Ngày 3 — Test chéo, sửa bug & hoàn thiện bàn giao
- Test chéo giữa 6 thành viên trên máy tính & điện thoại (mỗi bug sửa = 1 commit `fix:`).
- Dọn dẹp các file `.py` cũ không còn dùng ở thư mục gốc repo.
- Kiểm tra deploy hoàn chỉnh trên Render và hoàn thiện tài liệu báo cáo đồ án.
