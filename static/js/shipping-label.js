
/**
 * DAY 5 - SHIPPING LABEL
 * Module lấy dữ liệu đơn hàng để tạo phiếu giao hàng.
 * Không can thiệp chức năng in hóa đơn hiện tại.
 */

async function getShippingLabelOrder(orderId) {
  // Tìm đơn hàng trong cache quản lý đơn hàng
  let order = Array.isArray(adminOrdersCache)
    ? adminOrdersCache.find((item) => Number(item.id) === Number(orderId))
    : null;

  // Nếu cache chưa có thì lấy chi tiết đơn từ API
  if (!order) {
    const data = await apiFetch(`/api/orders/${orderId}`);
    order = data.order || data;
  }

  if (!order) {
    throw new Error("Không tìm thấy thông tin đơn hàng.");
  }

  return order;
}
