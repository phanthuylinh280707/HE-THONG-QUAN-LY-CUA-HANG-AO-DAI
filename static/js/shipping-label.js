
/**
 * DAY 5 - SHIPPING LABEL
 * Chức năng in phiếu giao hàng cho đơn Online.
 * Độc lập với chức năng in hóa đơn hiện tại.
 */

async function getShippingLabelOrder(orderId) {
  // Lấy đơn từ cache nếu có
  let order = Array.isArray(adminOrdersCache)
    ? adminOrdersCache.find(
        (item) => Number(item.id) === Number(orderId)
      )
    : null;

  // Nếu chưa có dữ liệu chi tiết sản phẩm thì gọi API
  if (!order || !Array.isArray(order.items)) {
    const data = await apiFetch(`/api/orders/${orderId}`);
    order = data.order || data;
  }

  if (!order) {
    throw new Error("Không tìm thấy thông tin đơn hàng.");
  }

  return order;
}

// Escape dữ liệu để tránh lỗi HTML khi in
function escapeShippingLabel(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };

    return entities[char];
  });
}

// Hàm được gọi từ nút 📦 In phiếu giao hàng
async function printShippingLabel(orderId) {
  // Mở cửa sổ ngay khi click để tránh trình duyệt chặn popup
  const printWindow = window.open("", "_blank");

  if (!printWindow) {
    alert("Trình duyệt đã chặn cửa sổ in. Vui lòng cho phép popup.");
    return;
  }

  try {
    const order = await getShippingLabelOrder(orderId);

    if (order.kenh_ban !== "Online") {
      throw new Error("Chỉ hỗ trợ in phiếu giao hàng cho đơn Online.");
    }

    const items = Array.isArray(order.items) ? order.items : [];

    const itemRows = items.map((item, index) => `
      <tr>
        <td>${index + 1}</td>
        <td>
          ${escapeShippingLabel(item.ten_sp)}
          <div class="sub">
            Mã SP: ${escapeShippingLabel(item.ma_sp)}
          </div>
        </td>
        <td>${escapeShippingLabel(item.kich_co)}</td>
        <td>${escapeShippingLabel(item.mau_sac)}</td>
        <td>${escapeShippingLabel(item.so_luong)}</td>
      </tr>
    `).join("");

    printWindow.document.open();

    printWindow.document.write(`
      <!DOCTYPE html>
      <html lang="vi">
      <head>
        <meta charset="UTF-8">
        <title>Phiếu giao hàng ${escapeShippingLabel(order.ma_don_hang)}</title>

        <style>
          * {
            box-sizing: border-box;
          }

          body {
            font-family: Arial, sans-serif;
            color: #222;
            margin: 0;
            padding: 25px;
          }

          .label {
            max-width: 750px;
            margin: auto;
            border: 2px solid #222;
            padding: 25px;
          }

          h1 {
            text-align: center;
            font-size: 24px;
            margin: 0 0 8px;
          }

          .subtitle {
            text-align: center;
            margin-bottom: 25px;
            font-size: 13px;
          }

          .section {
            margin-bottom: 20px;
          }

          .section h3 {
            border-bottom: 1px solid #555;
            padding-bottom: 8px;
            margin-bottom: 12px;
          }

          .info {
            line-height: 1.8;
          }

          table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 12px;
          }

          th, td {
            border: 1px solid #555;
            padding: 8px;
            text-align: left;
          }

          th {
            background: #eee;
          }

          .sub {
            font-size: 12px;
            color: #555;
            margin-top: 4px;
          }

          .footer {
            text-align: center;
            margin-top: 30px;
            font-weight: bold;
          }

          .print-btn {
            display: block;
            margin: 20px auto;
            padding: 10px 25px;
            cursor: pointer;
          }

          @media print {
            body {
              padding: 0;
            }

            .label {
              max-width: 100%;
            }

            .print-btn {
              display: none;
            }
          }
        </style>
      </head>

      <body>
        <div class="label">
          <h1>PHIẾU GIAO HÀNG</h1>
          <div class="subtitle">CỬA HÀNG ÁO DÀI</div>

          <div class="section">
            <h3>THÔNG TIN ĐƠN HÀNG</h3>

            <div class="info">
              <b>Mã đơn hàng:</b>
              ${escapeShippingLabel(order.ma_don_hang)}
              <br>

              <b>Ngày đặt:</b>
              ${escapeShippingLabel(order.ngay_dat)}
              <br>

              <b>Trạng thái:</b>
              ${escapeShippingLabel(order.trang_thai)}
            </div>
          </div>

          <div class="section">
            <h3>THÔNG TIN NGƯỜI NHẬN</h3>

            <div class="info">
              <b>Người nhận:</b>
              ${escapeShippingLabel(order.ten_khach_hang)}
              <br>

              <b>Số điện thoại:</b>
              ${escapeShippingLabel(order.so_dien_thoai_nhan)}
              <br>

              <b>Địa chỉ giao hàng:</b>
              ${escapeShippingLabel(order.dia_chi_giao)}
            </div>
          </div>

          <div class="section">
            <h3>CHI TIẾT SẢN PHẨM</h3>

            <table>
              <thead>
                <tr>
                  <th>STT</th>
                  <th>Sản phẩm</th>
                  <th>Size</th>
                  <th>Màu sắc</th>
                  <th>SL</th>
                </tr>
              </thead>

              <tbody>
                ${itemRows}
              </tbody>
            </table>
          </div>

          <div class="footer">
            Cảm ơn quý khách!
          </div>
        </div>

        <button class="print-btn" onclick="window.print()">
          In phiếu giao hàng
        </button>
      </body>
      </html>
    `);

    printWindow.document.close();

  } catch (error) {
    printWindow.close();
    alert(error.message || "Không thể in phiếu giao hàng.");
  }
}
