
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
      <link rel="stylesheet" href="${window.location.origin}/static/css/shipping-label.css">
      </head>

      <body>
        <div class="label">
          <h1>PHIẾU GIAO HÀNG</h1>
          <div class="subtitle">CỬA HÀNG ÁO DÀI</div>

          <div class="section">
            <h3>THÔNG TIN ĐƠN HÀNG</h3>

            <div class="info">
              <b>Mã đơn hàng:</b>
<span id="shippingOrderCode">${escapeShippingLabel(order.ma_don_hang)}</span>
<button type="button" class="copy-btn" onclick="copyShippingOrderCode()">
  📋 Sao chép mã đơn
</button>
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
<span id="shippingAddress">${escapeShippingLabel(order.dia_chi_giao)}</span>
<button type="button" class="copy-btn" onclick="copyShippingAddress()">
  📋 Sao chép địa chỉ
</button>
<br>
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
        <th>Số lượng</th>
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
function copyShippingOrderCode() {
  const orderCode = document.getElementById("shippingOrderCode")?.textContent?.trim();

  if (!orderCode) {
    alert("Không tìm thấy mã đơn hàng.");
    return;
  }

  navigator.clipboard.writeText(orderCode)
    .then(() => alert("Đã sao chép mã đơn hàng: " + orderCode))
    .catch(() => alert("Không thể sao chép mã đơn hàng."));
}
function copyShippingAddress() {
  const address = document.getElementById("shippingAddress")?.textContent?.trim();

  if (!address) {
    alert("Không tìm thấy địa chỉ giao hàng.");
    return;
  }

  navigator.clipboard.writeText(address)
    .then(() => alert("Đã sao chép địa chỉ giao hàng!"))
    .catch(() => alert("Không thể sao chép địa chỉ giao hàng."));
}