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

## 3. Kế Hoạch Chi Tiết Trong 1 Tuần (7 Ngày) Cho Từng Thành Viên

> Mục tiêu: Mỗi thành viên duy trì **6–7 commit/ngày** (khoảng **42–49 commit/tuần/người**), mỗi công việc nhỏ là 1 commit rõ nghĩa.

### Lịch trình chung của cả nhóm
- **Ngày 1–2:** Xây dựng nền tảng & tính năng cốt lõi từng phân hệ.
- **Ngày 3–4:** Tính năng nâng cao & tách kiến trúc sạch (`routes/` Blueprint).
- **Ngày 5:** Tối ưu giao diện (UX/Mobile) & xử lý ngoại lệ.
- **Ngày 6:** Kiểm thử chéo giữa 6 thành viên, viết `pytest` & sửa bug.
- **Ngày 7:** Kiểm tra bản chạy thật trên Render, dọn repo & hoàn thiện tài liệu nộp bài.

---

### Thành viên 1 — Cửa hàng Online & Giao diện (Storefront UI/UX)
| Ngày | Mục tiêu chính (6–7 commit/ngày) |
| :--- | :--- |
| **Ngày 1** | Modal xem chi tiết áo dài; hiển thị ảnh sản phẩm (có fallback); bộ lọc khoảng giá; nút yêu thích ❤️ (`localStorage`); thêm Footer tiệm áo dài; chỉnh CSS thẻ sản phẩm. |
| **Ngày 2** | Bảng hướng dẫn chọn size (S/M/L/XL) trong modal chi tiết; mục "Sản phẩm nổi bật / Bán chạy"; thanh tìm kiếm có nút xóa nhanh; phân trang danh sách áo dài; tối ưu khoảng cách lưới sản phẩm. |
| **Ngày 3** | Mục đánh giá & chấm sao (1–5 ⭐) của khách hàng (UI + gọi API); lọc sản phẩm theo chất liệu & màu sắc; nút chia sẻ link sản phẩm; danh mục tab nhanh trên trang chủ. |
| **Ngày 4** | Banner trượt (slider) giới thiệu bộ sưu tập Tết / Cưới / Truyền thống; mục "Sản phẩm vừa xem"; nút cuộn lên đầu trang; hiệu ứng skeleton loading khi tải dữ liệu. |
| **Ngày 5** | Tối ưu responsive toàn bộ trang Cửa hàng trên điện thoại & tablet; cải thiện độ tương phản màu chữ, nút bấm; tối ưu trạng thái rỗng (empty state) đẹp mắt. |
| **Ngày 6** | Test chéo giao diện trên Chrome/Edge/Mobile; sửa lỗi tràn chữ/vỡ layout bảng & modal; kiểm tra toàn bộ luồng bấm của khách hàng (mỗi lỗi sửa = 1 commit `fix:`). |
| **Ngày 7** | Kiểm tra giao diện thực tế trên link Render online; chụp ảnh màn hình các trang đẹp nhất đưa vào `README.md` & báo cáo. |

---

### Thành viên 2 — Giỏ hàng, Thanh toán & Khuyến mãi (Cart & Checkout)
| Ngày | Mục tiêu chính (6–7 commit/ngày) |
| :--- | :--- |
| **Ngày 1** | Nút xóa toàn bộ giỏ hàng; validate SĐT Việt Nam (frontend + backend); tính phí ship 30k & miễn ship đơn ≥ 1.5M; khung thông tin chuyển khoản ngân hàng; ghi nhớ thông tin khách cho lần mua sau. |
| **Ngày 2** | Tạo model `Voucher` trong DB thay hardcode; API Admin tạo/sửa/xóa/tắt mã giảm giá; kiểm tra hạn sử dụng & giới hạn số lượt dùng voucher; hiển thị danh sách voucher đang hoạt động cho khách chọn 1 click. |
| **Ngày 3** | Tự đồng bộ lại giá & tồn kho mới nhất khi mở giỏ hàng; cảnh báo ngay nếu món trong giỏ vừa giảm tồn kho/hết hàng; tạo mã QR chuyển khoản tự động (VietQR URL) theo số tiền & mã đơn. |
| **Ngày 4** | Cho phép khách chọn ghi chú gói quà / thiệp chúc mừng; lưu lịch sử các mã đơn vừa đặt trên trình duyệt để khách xem lại nhanh; tách API giỏ hàng/checkout sang `routes/store.py`. |
| **Ngày 5** | Tối ưu trải nghiệm Drawer giỏ hàng trên mobile (full-screen mượt); thêm bước xác nhận tóm tắt đơn trước khi gửi; xử lý chống bấm đúp nút "Đặt hàng" gây trùng đơn. |
| **Ngày 6** | Test chéo các case khó (hết hàng giữa chừng, voucher hết lượt, nhập sai SĐT/email, giỏ 5+ món); viết unit test cho checkout & voucher; fix các bug tìm được. |
| **Ngày 7** | Kiểm tra luồng đặt mua thật trên Render; rà soát log server đảm bảo không có lỗi 500 khi khách nhập sai dữ liệu. |

---

### Thành viên 3 — Quản lý Sản phẩm & Kho hàng (Products & Inventory)
| Ngày | Mục tiêu chính (6–7 commit/ngày) |
| :--- | :--- |
| **Ngày 1** | Thêm trường `image_url` vào `AoDaiProduct` & form thêm/sửa; nút bật/tắt nhanh `Đang kinh doanh` / `Ngừng kinh doanh`; nút "Nhập nhanh" ngay tại bảng cảnh báo tồn thấp; chỉnh nhanh ngưỡng cảnh báo. |
| **Ngày 2** | Tạo bảng `StockLog` (lịch sử biến động kho); tự động ghi log mỗi khi nhập kho, bán online, bán tại quầy, hủy đơn; tạo API & bảng xem lịch sử biến động kho trong Admin. |
| **Ngày 3** | Thêm tìm kiếm & lọc phiếu nhập kho theo nhà cung cấp, khoảng ngày; thêm trường giá vốn (`gia_nhap`) cho sản phẩm để phục vụ tính lợi nhuận; kiểm tra trùng mã SP/mã phiếu chặt chẽ. |
| **Ngày 4** | Hỗ trợ quản lý biến thể kích cỡ/số lượng rõ ràng hơn; nút nhân bản nhanh 1 mẫu áo dài sang size/màu khác; tách toàn bộ route sản phẩm & kho sang `routes/inventory.py`. |
| **Ngày 5** | Nâng cấp bảng quản lý sản phẩm (sắp xếp theo giá/tồn kho, lọc sản phẩm sắp hết/hết hàng); xác nhận an toàn trước khi xóa; chuẩn hóa thông báo lỗi tiếng Việt. |
| **Ngày 6** | Test chéo tồn kho sau hàng loạt thao tác (nhập → bán → hủy → khôi phục → nhập thêm); đảm bảo số tồn kho khớp 100%; viết pytest cho tồn kho & `StockLog`. |
| **Ngày 7** | Bổ sung bộ dữ liệu mẫu (seed data) phong phú 10–12 mẫu áo dài có ảnh đẹp để demo; kiểm tra bảng kho trên Render. |

---

### Thành viên 4 — Quản lý Đơn hàng & Tra cứu Vận đơn (Orders & Tracking)
| Ngày | Mục tiêu chính (6–7 commit/ngày) |
| :--- | :--- |
| **Ngày 1** | Modal tạo đơn bán tại quầy (POS) chọn được nhiều sản phẩm trong 1 đơn; modal xem chi tiết đơn hàng trong Admin; ô tìm kiếm đơn hàng theo mã/tên/SĐT. |
| **Ngày 2** | Nút "🖨️ In hóa đơn" định dạng chuẩn hóa đơn bán lẻ; thanh tiến trình 5 bước (stepper) đẹp mắt ở trang Tra cứu đơn; cho khách tự hủy đơn khi đang `Chờ xác nhận` (tự hoàn kho). |
| **Ngày 3** | Bảng `OrderStatusHistory` lưu lịch sử chuyển trạng thái đơn (thời gian + nhân viên thao tác); hiển thị nhật ký trạng thái trong chi tiết đơn; chặn chuyển trạng thái ngược không hợp lệ. |
| **Ngày 4** | Lọc đơn hàng theo kênh bán (`Online` / `Tại quầy`) & theo khoảng ngày; thêm badge đếm số đơn `Chờ xác nhận` ngay trên tab Đơn hàng của Admin; tách route đơn hàng sang `routes/orders.py`. |
| **Ngày 5** | In phiếu giao hàng (Shipping Label) cho đơn Online; nút sao chép nhanh mã đơn & địa chỉ giao; tối ưu hiển thị bảng đơn hàng trên màn hình nhỏ. |
| **Ngày 6** | Test chéo toàn bộ vòng đời đơn hàng (Online & POS), test hủy đơn hoàn kho và khôi phục đơn; sửa các bug trạng thái/tính tiền; bổ sung pytest cho `routes/orders.py`. |
| **Ngày 7** | Kiểm tra tốc độ tải trang Đơn hàng & Tra cứu trên Render; tạo sẵn 2–3 đơn hàng mẫu ở các trạng thái khác nhau để dễ thuyết trình. |

---

### Thành viên 5 — Khách hàng, Số đo Áo dài & Lịch hẹn thử đồ (CRM)
| Ngày | Mục tiêu chính (6–7 commit/ngày) |
| :--- | :--- |
| **Ngày 1** | Bổ sung trường số đo (`chieu_cao`, `vong_nguc`, `vong_eo`, `vong_mong`, `dai_ao`) vào bảng `Customer`; modal sửa thông tin & số đo khách hàng; phân hạng khách hàng (`Mới` / `Thân thiết` / `VIP`). |
| **Ngày 2** | Modal xem lịch sử mua hàng chi tiết của từng khách hàng; tạo bảng `Appointment` (`lich_hen_thu_do`: khách hàng, ngày thử đồ, ngày hẹn giao áo, trạng thái, ghi chú). |
| **Ngày 3** | API CRUD lịch hẹn thử đồ; tab `📅 Lịch hẹn thử đồ` trong Cổng Quản trị (tạo, sửa, đổi trạng thái `Đã đặt` → `Đã thử` → `Đã giao áo` → `Đã hủy`); lọc lịch hẹn theo ngày. |
| **Ngày 4** | Form công khai trên trang Cửa hàng để khách tự đặt lịch hẹn đến tiệm đo & thử áo dài; tự động tạo/liên kết khách hàng theo SĐT; tách route CRM & lịch hẹn sang `routes/crm.py`. |
| **Ngày 5** | Hiển thị danh sách "Lịch hẹn hôm nay" ngay trên Dashboard Quản trị; thêm ô tìm kiếm & lọc khách hàng theo hạng VIP / SĐT; validate ngày hẹn không được ở quá khứ. |
| **Ngày 6** | Test chéo luồng khách đặt lịch online → hiện trong Admin → cập nhật số đo → liên kết đơn hàng; viết pytest cho CRM & `Appointment`; sửa bug phát sinh. |
| **Ngày 7** | Tạo dữ liệu mẫu số đo & lịch hẹn cho 3–4 khách hàng để demo đúng đầy đủ mô tả trong `README.md`. |

---

### Thành viên 6 — Báo cáo Doanh thu, Bảo mật, Kiểm thử & Triển khai (Reports, Auth & QA)
| Ngày | Mục tiêu chính (6–7 commit/ngày) |
| :--- | :--- |
| **Ngày 1** | API thống kê doanh thu theo ngày/tháng & kênh bán (`Online` vs `Tại quầy`); API Top 5 sản phẩm bán chạy nhất; hiển thị bảng Top 5 trên Dashboard. |
| **Ngày 2** | Tích hợp `Chart.js` vẽ biểu đồ doanh thu theo ngày và biểu đồ tròn tỷ trọng kênh bán; thêm nút xuất file `.csv` (mở bằng Excel) cho danh sách Đơn hàng và Sản phẩm. |
| **Ngày 3** | Tính năng tự đổi mật khẩu cho nhân viên/quản lý đang đăng nhập; API & nút đổi vai trò tài khoản (`admin`/`manager`/`employee`) trên UI; nhật ký đăng nhập gần nhất (`last_login`). |
| **Ngày 4** | Báo cáo lợi nhuận ước tính (Doanh thu − Giá vốn nhập); bộ lọc khoảng thời gian cho toàn bộ trang Báo cáo; rà soát phân quyền toàn bộ API (đảm bảo không endpoint nào hở quyền). |
| **Ngày 5** | Dọn dẹp các file `.py` cũ rời rạc ở thư mục gốc không còn dùng (hoặc chuyển vào thư mục `legacy/`); kiểm tra cảnh báo deprecation (`datetime.now(timezone.utc)`); tối ưu `requirements.txt` & `render.yaml`. |
| **Ngày 6** | Tổng hợp & mở rộng bộ `pytest` bao phủ toàn bộ 6 phân hệ; chạy test toàn hệ thống sau khi gộp PR của 5 thành viên; tạo issue/PR fix lỗi tích hợp. |
| **Ngày 7** | Kiểm tra deploy hoàn chỉnh trên Render (link public); cập nhật `README.md` (kiến trúc, hướng dẫn chạy, tài khoản mẫu, link web online, ảnh chụp màn hình) & hoàn tất bàn giao đồ án. |
