# Hệ Thống Quản Lý Cửa Hàng Áo Dài (HE-THONG-QUAN-LY-CUA-HANG-AO-DAI)

## Giới thiệu

- Nhóm: 14
- Đề tài: Hệ thống Quản lý Cửa hàng Áo dài
- Mô tả: Phần mềm web hỗ trợ tiệm áo dài kết hợp bán hàng trực tuyến và quản lý vận hành cửa hàng trên cùng một hệ thống. Đối tượng sử dụng gồm khách hàng mua sắm trực tuyến và đội ngũ quản trị viên, quản lý, nhân viên cửa hàng. Các chức năng chính bao gồm: trưng bày sản phẩm áo dài kèm Hero Banner, chọn size theo 5 số đo hoặc may đo riêng, giỏ hàng đa kích cỡ, mã giảm giá (voucher), đặt hàng và tra cứu trạng thái vận đơn; quản lý sản phẩm, nhập kho, khách hàng kèm số đo, lịch hẹn thử đồ, thống kê doanh thu/lợi nhuận, xuất CSV, sao lưu/khôi phục JSON và phân quyền tài khoản theo vai trò (RBAC).
- Công nghệ: Python 3.11+ (Flask 3.1.3, Flask-Login 0.6.3, Flask-SQLAlchemy 3.1.1, Werkzeug 3.1.9, Gunicorn 23.0.0, python-dotenv), HTML5, CSS3, Vanilla JavaScript (Jinja2), SQL Server (`pyodbc`), PostgreSQL Cloud (Neon / Supabase với `psycopg` / `psycopg2-binary`), SQLite, Pytest, triển khai trên Render.
- Link Jira: https://phanthuylinh280707.atlassian.net/jira/software/projects/N1HTQLCHAD/boards/2/backlog

## Cài đặt và chạy

1. Yêu cầu: Python 3.11 trở lên (cấu hình Render sử dụng `3.11.9`); sử dụng một trong các hệ quản trị CSDL: SQL Server trên Windows (kèm ODBC Driver 17/18 for SQL Server), PostgreSQL Cloud (Neon/Supabase) hoặc SQLite cục bộ (mặc định fallback).
2. Cài thư viện:
   - Khuyến nghị tạo và kích hoạt môi trường ảo trước khi cài đặt:
     `python -m venv venv`
   - Cài đặt các gói phụ thuộc:
     `pip install -r requirements.txt`
3. Tạo cơ sở dữ liệu:
   - **Cách 1 (Chạy nhanh với SQLite cục bộ hoặc PostgreSQL Cloud):** Không cần chạy script SQL thủ công. Khi khởi động ứng dụng, hệ thống tự động gọi `db.create_all()` và `seed_data()` để tạo bảng, bổ sung cột còn thiếu và nạp sẵn dữ liệu mẫu (tài khoản, sản phẩm áo dài, banner, voucher). Nếu kết nối PostgreSQL Cloud (Neon/Supabase), tạo file `.env` từ `.env.example` và khai báo biến `DATABASE_URL`.
   - **Cách 2 (SQL Server trên Windows):** Mở file `QuanLyCuaHangAoDai.sql` trong SQL Server Management Studio (SSMS) và nhấn Execute (`F5`) để tạo database `QuanLyCuaHangAoDai` (17 bảng), hoặc cấu hình `SQL_SERVER`, `SQL_DATABASE`, `SQL_DRIVER` trong `.env` để ứng dụng tự kiểm tra/khởi tạo khi chạy.
4. Chạy chương trình:
   - Môi trường phát triển (cục bộ): `python app.py` (truy cập tại `http://localhost:5000`; ứng dụng tự ưu tiên Python trong `venv` nếu có).
   - Môi trường production (Render / WSGI): `gunicorn app:app`
   - Chạy kiểm thử tự động: `pytest`
5. Tài khoản dùng thử:
   - Quản trị viên (`admin`): tên đăng nhập `admin` / mật khẩu `Admin@123`
   - Quản lý (`manager`): tên đăng nhập `manager` / mật khẩu `Manager@123`
   - Nhân viên (`employee`): tên đăng nhập `staff` / mật khẩu `Staff@123`

## Thành viên

| Mã SV | Họ và tên | GitHub | Email commit | Vai trò |
|---|---|---|---|---|
| 25S1020063 | Phan Thị Thùy Linh | phanthuylinh280707 | phanthuylinh280707@gmail.com | Nhóm trưởng |
| 25S1020089 | Lê Như Quỳnh | lequynh07 | qle513058@gmail.com, 4g62jzcymb@privaterelay.appleid.com, 4g62jzcymb@privatereley.appleid.com | Thành viên |
| 25S1020070 | Mai Nguyễn Trà My | mainguyentramy | mainguyentramy4@gmail.com, mainguyentramy@gmail.com | Thành viên |
| 25S1020049 | Nguyễn Thị Ngọc Huyền | ngochuyen762007-debug | ngochuyen762007@gmail.com | Thành viên |
| 25S1020110 | Nguyễn Thị Khánh Trúc | khanhtruc0607-cmyk | khanhtruc0607@gmail.com | Thành viên |
| 25S1020088 | Đặng Nguyễn Như Quỳnh | quynh00710 | quynhquan07@gmail.com | Thành viên |

## Phân công và đóng góp

| Mã SV | Họ và tên | Nhiệm vụ chính | PR tiêu biểu | Đóng góp (%) |
|---|---|---|---|---|
| 25S1020063 | Phan Thị Thùy Linh | Khởi tạo dự án & lập kế hoạch nhóm , kiến trúc web mô-đun , phân quyền RBAC & tài khoản , thiết kế CSDL SQL Server 17 bảng & đa nền tảng (SQL Server/Neon PostgreSQL/SQLite), Storefront hoàn chỉnh (Hero Banner & quản lý slide, tìm kiếm/lọc giá-chất liệu-màu sắc, tab danh mục, phân trang, yêu thích, vừa xem, skeleton loading, footer), Modal chi tiết áo dài, giỏ hàng đa size & tra cứu/khôi phục trạng thái đơn, nhập kho & xóa phiếu nhập trừ tồn, deploy Render, tối ưu Responsive đa thiết bị, sửa lỗi tích hợp nhóm, viết kiểm thử `pytest` & review/gộp 49 PR nhóm | #3, #15, #33, #46, #54, #61, #62, #72, #75, #82, #122, #124, #131 | 100 |
| 25S1020089 | Lê Như Quỳnh | Báo cáo doanh thu, biểu đồ Chart.js, lợi nhuận ước tính, lọc ngày, xuất CSV, bảo mật tài khoản & kiểm tra RBAC/QA; Thêm sản phẩm vào đơn hàng và tính tổng tiền, Cập nhật trạng thái đơn hàng | #84, #85, #86, #88, #106, #140, #141, #143, #160, #165, #167, #168 | 100 |
| 25S1020070 | Mai Nguyễn Trà My | Quản lý đơn hàng & bán hàng tại quầy (POS), tìm kiếm đơn, in hóa đơn, tem vận chuyển A6, lịch sử trạng thái đơn, tra cứu/hủy đơn hoàn kho & kiểm thử | #83, #87, #107, #108, #111, #117, #119, #161 | 100 |
| 25S1020049 | Nguyễn Thị Ngọc Huyền | Đăng nhập và đăng xuất hệ thống, Giỏ hàng Slide-over, đồng bộ biến thể size, modal thanh toán 2 cột, VietQR, VAT 8%, hộp quà, quản lý voucher, cảnh báo tồn thấp & lịch sử nhập kho, nhập ảnh | #7, #8, #11, #43, #44, #52, #72, #75, #76, #78, #124, #34 | 100 |
| 25S1020110 | Nguyễn Thị Khánh Trúc | Quản lý khách hàng (CRM), lưu số đo khách hàng, phân hạng VIP, lịch sử mua hàng, API & UI đặt lịch hẹn thử áo dài, đồng bộ SQL Server & kiểm thử CRM | #69, #79, #80, #90, #109, #125, #138, #148, #154, #158 | 100 |
| 25S1020088 | Đặng Nguyễn Như Quỳnh | Quản lý sản phẩm (thêm/sửa/bật-tắt kinh doanh, giá vốn, sắp xếp/lọc), tạo đơn hàng & lịch sử mua hàng, quản lý kho & phiếu nhập (lọc, xóa, chống trùng mã, biến động kho, nhập nhanh bù tồn, tách API), tối ưu/nén ảnh & nạp ảnh hàng loạt, báo cáo lợi nhuận ước tính | #65, #67, #70, #82, #91, #94, #104, #114, #145, #147, #152, #153, #162 | 100 |

Ghi chú: Trên nhánh `main`, một số commit được cấu hình tên hiển thị git khác với username GitHub nhưng cùng email commit (`ngochuyen762007@gmail.com` có 41 commit dưới tên `Your Name`; `khanhtruc0607@gmail.com` dùng thêm tên `KhanhTruc`; `quynhquan07@gmail.com` có 1 commit dưới tên `Như Quỳnh`; `mainguyentramy4@gmail.com` dùng thêm `Mai Nguyen Tra My`). Ngoài ra có 1 commit `b75a154` (`feat(N1HTQLCHAD-4): add print invoice to order lookup`) dùng tác giả `Temp <temp@example.com>` nằm trên nhánh in hóa đơn tra cứu đơn hàng (PR `#107`).

---

## Mô tả hệ thống

### 1. Kiến trúc tổng thể & Phân quyền người dùng
Hệ thống được xây dựng theo mô hình web **Client–Server (Flask + RESTful JSON API + giao diện SPA đa góc nhìn)** hợp nhất hai phân hệ chính trên cùng một ứng dụng (`templates/index.html`, `static/js/app.js`):
- **Phân hệ Khách hàng (Storefront & Tra cứu đơn):** Phục vụ khách mua sắm trực tuyến: duyệt bộ sưu tập qua Hero Banner, tìm kiếm và lọc áo dài, xem chi tiết & gợi ý kích cỡ theo số đo, thêm giỏ hàng nhiều size, áp dụng mã giảm giá, đặt hàng, theo dõi trạng thái vận đơn và đặt lịch hẹn thử đồ tại cửa hàng.
- **Phân hệ Quản trị nội bộ (Admin / POS):** Bảo vệ bằng cơ chế đăng nhập phiên (`Flask-Login`) và kiểm soát truy cập theo vai trò (**RBAC**) gồm 3 cấp (`ROLE_PERMISSIONS` trong `models.py`):
  - **Quản trị viên (`admin`):** Toàn quyền hệ thống (`manage_accounts`, `manage_products`, `manage_inventory`, `manage_customers`, `manage_orders`, `view_reports`, `view_profit`).
  - **Quản lý (`manager`):** Quản lý sản phẩm, nhập kho, khách hàng, đơn hàng và xem báo cáo doanh thu (`view_reports`).
  - **Nhân viên (`employee`):** Xử lý thông tin khách hàng (`manage_customers`) và vận hành đơn hàng (`manage_orders`).

### 2. Các phân hệ chức năng chính
1. **Trang chủ Cửa hàng & Quản lý Hero Banner:**
   - Hero Banner trượt giới thiệu các bộ sưu tập (*Xuân/Tết*, *Cưới hỏi*, *Truyền thống*) kèm phân hệ quản lý cảnh/ảnh banner (`routes/banners.py`), cho phép tạo, chỉnh sửa, sắp xếp, xóa slide và tải ảnh banner tùy chỉnh.
   - Khu vực *Sản phẩm nổi bật / Bán chạy*, tab danh mục nhanh, *Sản phẩm vừa xem*, thanh tìm kiếm có nút xóa nhanh, bộ lọc theo loại áo dài, khoảng giá, kích cỡ, chất liệu, màu sắc, phân trang danh sách sản phẩm và danh sách yêu thích (`localStorage`).
2. **Chi tiết Áo dài, Chọn Size theo số đo & Đánh giá (1–5 sao):**
   - Thẻ sản phẩm tỷ lệ `3:4` có ảnh fallback theo mã màu, modal chi tiết hỗ trợ xem/zoom ảnh sản phẩm và nút chia sẻ liên kết từng mẫu (`?sp=...`).
   - Hỗ trợ chọn size chuẩn `S / M / L / XL` hoặc **May đo riêng**, kèm bảng hướng dẫn 5 số đo và công cụ gợi ý size tự động theo chiều cao, cân nặng, vòng ngực/eo/mông.
   - Tích hợp chức năng đánh giá và chấm sao `1–5` (`ProductReview`) ngay trong modal chi tiết sản phẩm.
3. **Giỏ hàng đa kích cỡ, Khuyến mãi, Thanh toán & Tra cứu đơn:**
   - Giỏ hàng hỗ trợ chọn và đặt nhiều kích cỡ khác nhau cho cùng 1 sản phẩm, tự động tính phí vận chuyển (`30.000đ`, miễn phí ship đơn từ `1.500.000đ`), kiểm tra & áp dụng mã giảm giá (`Voucher` kèm các mã mặc định như `AODAI10`, `TET2026`, `CHAOBAO`), thuế VAT `8%` và tặng hộp quà khi mua từ `5` áo dài (`routes/store.py`).
   - Hỗ trợ 3 phương thức thanh toán (`COD`, `Chuyển khoản ngân hàng` kèm thông tin tài khoản/VietQR, `Thanh toán tại cửa hàng`).
   - Trang Tra cứu đơn hàng trực tuyến với thanh tiến trình 6 trạng thái (`Chờ xác nhận` → `Đã xác nhận` → `Đang chuẩn bị hàng` → `Đang giao hàng` → `Hoàn thành` / `Đã hủy`), cho phép khách hủy đơn khi ở trạng thái `Chờ xác nhận` (tự động hoàn tồn kho) và lưu nhật ký thay đổi trạng thái (`OrderStatusHistory`).
4. **Quản lý Sản phẩm, Hình ảnh & Kho hàng:**
   - CRUD sản phẩm áo dài, bật/tắt nhanh trạng thái kinh doanh, cài đặt ngưỡng cảnh báo tồn tối thiểu, lập/xóa phiếu nhập kho (xóa phiếu tự động hoàn trừ tồn kho tương ứng) và lưu lịch sử biến động kho (`StockLog`, `routes/inventory.py`).
   - Tải ảnh từ thư mục máy tính kèm nén **WebP** phía trình duyệt (~180KB) và lưu ảnh dạng Data URL Base64 trực tiếp vào DB (giới hạn `2 MB`) để đồng bộ đa thiết bị và không bị mất ảnh khi deploy Render.
   - Tích hợp **Sao lưu & Khôi phục toàn bộ danh mục (sản phẩm, banner, voucher)** bằng tệp JSON.
5. **Khách hàng (CRM) & Lịch hẹn thử đồ:**
   - Quản lý hồ sơ khách hàng kèm 5 số đo may áo dài, phân hạng thành viên theo tổng chi tiêu, xem lịch sử mua hàng và quản lý lịch hẹn thử áo – giao/trả áo (`Appointment`, `customer_service.py`, `appointment_service.py`).
6. **Báo cáo Doanh thu, Lợi nhuận & Bảo mật tài khoản:**
   - Tổng hợp doanh thu theo ngày và theo kênh bán (`Online` / `Tại quầy`), thống kê Top sản phẩm bán chạy, báo cáo lợi nhuận ước tính cho Admin (`revenue_service.py`), xuất danh sách bảng ra tệp `.csv`, hỗ trợ tự đổi mật khẩu và theo dõi lần đăng nhập gần nhất (`LastLoginTracker`).

### 3. Cơ sở dữ liệu & Tổ chức mã nguồn
- **Cơ chế kết nối đa hệ CSDL (`app.py`):** Ưu tiên lần lượt: (1) biến môi trường `DATABASE_URL` (**PostgreSQL Cloud** Neon/Supabase để đồng bộ dữ liệu online & Render), (2) **SQL Server** qua `pyodbc` trên Windows cục bộ, và (3) **SQLite** cục bộ (`instance/quan_ly_cua_hang_ao_dai_v2.db`) làm fallback an toàn.
- **Mô hình dữ liệu:** Gồm 13 thực thể SQLAlchemy trong `models.py` (`User`, `AoDaiProduct`, `Customer`, `Order`, `OrderItem`, `StockReceipt`, `Voucher`, `StockLog`, `ProductReview`, `RevenueSummary`, `OrderStatusHistory`, `Appointment`, `HeroBanner`) và kịch bản SQL Server 17 bảng trong `QuanLyCuaHangAoDai.sql`.
- **Cấu trúc thư mục chính:**
  - `app.py`: Điểm khởi chạy Flask, cấu hình đa DB/ORM, RBAC, API quản trị, đánh giá, thống kê & sao lưu/khôi phục JSON.
  - `models.py`: Định nghĩa toàn bộ model ORM, hằng số trạng thái và bảng phân quyền `ROLE_PERMISSIONS`.
  - `routes/`: Các Blueprint tách theo nghiệp vụ gồm `store.py` (giỏ hàng, thanh toán, voucher), `inventory.py` (sản phẩm, tồn kho, ảnh Base64) và `banners.py` (quản lý Hero Banner).
  - `security/`, `account_security_blueprint.py`: Đổi mật khẩu, chuyển vai trò và theo dõi đăng nhập gần nhất.
  - `customer*.py`, `appointment*.py`, `revenue_service.py`, `stock_log_service.py`: Lớp dịch vụ & repository cho CRM, lịch hẹn, doanh thu và biến động kho.
  - `templates/index.html`, `static/`: Giao diện web responsive cho Storefront, Tra cứu đơn và Cổng Quản trị.
  - `tests/`: Bộ kiểm thử tự động `pytest` cho phân quyền, CSDL, giỏ hàng/voucher, đơn hàng, lịch hẹn và storefront/admin.
