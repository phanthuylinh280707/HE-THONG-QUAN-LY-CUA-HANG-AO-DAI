const CART_STORAGE_KEY = "aodai_store_cart_v2";
const WISHLIST_STORAGE_KEY = "aodai_store_wishlist_v1";
const CUSTOMER_INFO_STORAGE_KEY = "aodai_customer_info_v1";
const RECENT_ORDERS_STORAGE_KEY = "aodai_recent_orders_v1";
const RECENTLY_VIEWED_STORAGE_KEY = "aodai_recently_viewed_v1";
const VN_PHONE_REGEX = /^0(?:3|5|7|8|9)\d{8}$/;
const EMAIL_REGEX = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const ORDER_STATUSES = [
  "Chờ xác nhận",
  "Đã xác nhận",
  "Đang chuẩn bị hàng",
  "Đang giao hàng",
  "Hoàn thành",
  "Đã hủy",
];

let storeProducts = [];
let featuredProducts = [];
let adminProducts = [];
let activeStoreVouchers = [];
let adminVouchers = [];
let shippingFeeAmount = 30000;
let freeShippingThreshold = 1500000;
let vatRatePercent = 8;
let freeGiftQtyThreshold = 5;
const CART_SIZE_OPTIONS = ["S", "M", "L", "XL"];
let bankTransferConfig = {
  bank_id: "VCB",
  bank_name: "Vietcombank",
  account_no: "1028688999",
  account_name: "TIEM AO DAI DI SAN",
};
let cartSyncWarnings = [];
let isSubmittingCheckout = false;
let pendingCheckoutPayload = null;
let currentUser = null;
let cart = [];
let wishlist = [];
let showWishlistOnly = false;
let activeDetailProductId = null;
let currentPage = 1;
let pageSize = 6;
let selectedSizes = {};
let selectedReviewStars = 5;
let sharedProductHandled = false;
let appliedVoucher = { code: "", discount: 0 };
let lastOrderCode = "";
let filtersInitialized = false;
let recentlyViewed = [];
let heroSlideIndex = 0;
let heroSlideTimer = null;
let storeLoadSeq = 0;

const AVAILABLE_SIZES = ["S", "M", "L", "XL", "May đo"];
const customMeasurementsByProduct = {};

const SIZE_GUIDE_ROWS = [
  { size: "S", height: "1m50 – 1m58", weight: "42 – 48 kg", bust: "80 – 84 cm", waist: "62 – 66 cm", hip: "86 – 90 cm" },
  { size: "M", height: "1m56 – 1m63", weight: "49 – 54 kg", bust: "85 – 89 cm", waist: "67 – 71 cm", hip: "91 – 95 cm" },
  { size: "L", height: "1m60 – 1m67", weight: "55 – 61 kg", bust: "90 – 94 cm", waist: "72 – 76 cm", hip: "96 – 100 cm" },
  { size: "XL", height: "1m64 – 1m72", weight: "62 – 68 kg", bust: "95 – 100 cm", waist: "77 – 82 cm", hip: "101 – 106 cm" },
];

function getSelectedSize(product) {
  if (!product) return "M";
  return selectedSizes[product.id] || product.kich_co || "M";
}

function getSizeDisplayLabel(sz) {
  return sz === "May đo" ? "📏 Số đo riêng" : sz;
}

function formatCustomMeasureSummary(productId) {
  const m = customMeasurementsByProduct[productId];
  if (!m) return "";
  const parts = [];
  if (m.height) parts.push(`Cao ${m.height}cm`);
  if (m.weight) parts.push(`Nặng ${m.weight}kg`);
  const rounds = [m.bust ? `N${m.bust}` : "", m.waist ? `E${m.waist}` : "", m.hip ? `M${m.hip}` : ""].filter(Boolean);
  if (rounds.length) parts.push(`3 vòng ${rounds.join("/")}`);
  if (m.note) parts.push(m.note);
  return parts.join(" • ");
}

function syncCustomMeasureInputs(productId) {
  const height = (document.getElementById("cmHeight")?.value || "").trim();
  const weight = (document.getElementById("cmWeight")?.value || "").trim();
  const bust = (document.getElementById("cmBust")?.value || "").trim();
  const waist = (document.getElementById("cmWaist")?.value || "").trim();
  const hip = (document.getElementById("cmHip")?.value || "").trim();
  const note = (document.getElementById("cmNote")?.value || "").trim();
  customMeasurementsByProduct[productId] = { height, weight, bust, waist, hip, note };
}

function selectProductSize(productId, size, event) {
  if (event) event.stopPropagation();
  selectedSizes[productId] = size;
  renderStoreGrid();
  if (activeDetailProductId === productId) {
    document.querySelectorAll("#detailSizePicker .size-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.size === size);
    });
    document.querySelectorAll("#detailSizeTable tbody tr").forEach((tr) => {
      const rowSize = tr.dataset.size;
      const isMatch = rowSize === size;
      tr.classList.toggle("size-row-active", isMatch);
      const firstTd = tr.querySelector("td");
      if (firstTd) firstTd.textContent = isMatch ? `${rowSize} ★` : rowSize;
    });
    const customBox = document.getElementById("customMeasureBox");
    if (customBox) {
      customBox.classList.toggle("open", size === "May đo");
      if (size === "May đo") {
        const copyVal = (srcId, dstId) => {
          const src = document.getElementById(srcId);
          const dst = document.getElementById(dstId);
          if (src && dst && src.value && !dst.value) dst.value = src.value;
        };
        copyVal("mHeight", "cmHeight");
        copyVal("mWeight", "cmWeight");
        copyVal("mBust", "cmBust");
        copyVal("mWaist", "cmWaist");
        copyVal("mHip", "cmHip");
        syncCustomMeasureInputs(productId);
      }
    }
  }
}

function suggestSizeByMeasurements(productId) {
  const height = Number(document.getElementById("mHeight")?.value || 0);
  const weight = Number(document.getElementById("mWeight")?.value || 0);
  const bust = Number(document.getElementById("mBust")?.value || 0);
  const waist = Number(document.getElementById("mWaist")?.value || 0);
  const hip = Number(document.getElementById("mHip")?.value || 0);
  const resultEl = document.getElementById("measureResult");

  if (!height && !weight && !bust && !waist && !hip) {
    showToast("Vui lòng nhập ít nhất 1 thông số (chiều cao, cân nặng, ngực, eo hoặc mông).", "error");
    return;
  }

  // Tính điểm bậc size (1=S, 2=M, 3=L, 4=XL, 5=May đo) dựa trên 5 số đo đã nhập
  const scores = [];
  if (weight > 0) {
    if (weight < 42 || weight > 68) scores.push(5);
    else if (weight <= 48) scores.push(1);
    else if (weight <= 54) scores.push(2);
    else if (weight <= 61) scores.push(3);
    else scores.push(4);
  }
  if (bust > 0) {
    if (bust < 78 || bust > 100) scores.push(5);
    else if (bust <= 84) scores.push(1);
    else if (bust <= 89) scores.push(2);
    else if (bust <= 94) scores.push(3);
    else scores.push(4);
  }
  if (waist > 0) {
    if (waist < 60 || waist > 82) scores.push(5);
    else if (waist <= 66) scores.push(1);
    else if (waist <= 71) scores.push(2);
    else if (waist <= 76) scores.push(3);
    else scores.push(4);
  }
  if (hip > 0) {
    if (hip < 84 || hip > 106) scores.push(5);
    else if (hip <= 90) scores.push(1);
    else if (hip <= 95) scores.push(2);
    else if (hip <= 100) scores.push(3);
    else scores.push(4);
  }
  if (height > 0 && scores.length === 0) {
    if (height < 148 || height > 175) scores.push(5);
    else if (height <= 156) scores.push(1);
    else if (height <= 162) scores.push(2);
    else if (height <= 167) scores.push(3);
    else scores.push(4);
  }

  // Ưu tiên mức lớn nhất để áo dài mặc thoải mái, không bị chật ngực/eo/mông
  const level = Math.max(...scores);
  const mapSize = { 1: "S", 2: "M", 3: "L", 4: "XL", 5: "May đo" };
  const recommended = mapSize[level] || "M";

  selectProductSize(productId, recommended);

  if (resultEl) {
    const desc =
      recommended === "May đo"
        ? `Số đo của bạn nên chọn <strong>Số đo riêng (May đo)</strong> để lên phom áo dài chuẩn đẹp nhất (đã mở sẵn ô nhập số đo bên trên).`
        : `Dựa trên 5 thông số vừa nhập, hệ thống gợi ý và đã chọn sẵn <strong>Size ${recommended}</strong> cho bạn!`;
    resultEl.innerHTML = `✅ ${desc}`;
    resultEl.classList.add("show");
  }
}

// ==================== UTILITIES ====================
function fmtMoney(val) {
  return new Intl.NumberFormat("vi-VN").format(Number(val) || 0) + " đ";
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function showToast(msg, type = "success") {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `toast show ${type}`;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => {
    el.className = "toast";
  }, 3200);
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.message || "Có lỗi xảy ra, vui lòng thử lại.");
  }
  return data;
}

function hasPerm(perm) {
  return Boolean(currentUser && Array.isArray(currentUser.permissions) && currentUser.permissions.includes(perm));
}

function statusBadge(status) {
  const map = {
    "Chờ xác nhận": "badge-warn",
    "Đã xác nhận": "badge-info",
    "Đang chuẩn bị hàng": "badge-purple",
    "Đang giao hàng": "badge-info",
    "Hoàn thành": "badge-ok",
    "Đã hủy": "badge-err",
  };
  return `<span class="badge ${map[status] || "badge-info"}">${escapeHtml(status)}</span>`;
}

// ==================== NAVIGATION ====================
function switchView(view) {
  document.querySelectorAll(".section-view").forEach((s) => s.classList.remove("active"));
  document.getElementById(`view-${view}`).classList.add("active");

  document.getElementById("navStore").classList.toggle("active", view === "store");
  document.getElementById("navTrack").classList.toggle("active", view === "track");
  document.getElementById("navAdmin").classList.toggle("active", view === "admin");

  if (view === "store") loadStoreProducts();
  if (view === "track" && typeof renderTrackRecentOrders === "function") renderTrackRecentOrders();
  if (view === "admin") checkAdminSession();
}

// ==================== WISHLIST (YÊU THÍCH) ====================
function loadWishlist() {
  try {
    wishlist = JSON.parse(localStorage.getItem(WISHLIST_STORAGE_KEY) || "[]");
    if (!Array.isArray(wishlist)) wishlist = [];
  } catch {
    wishlist = [];
  }
  updateWishlistUI();
}

function saveWishlist() {
  localStorage.setItem(WISHLIST_STORAGE_KEY, JSON.stringify(wishlist));
  updateWishlistUI();
}

function isWishlisted(productId) {
  return wishlist.includes(productId);
}

function updateWishlistUI() {
  const countEl = document.getElementById("wishlistCount");
  const btn = document.getElementById("btnFilterWishlist");
  if (countEl) countEl.textContent = wishlist.length;
  if (btn) {
    btn.classList.toggle("active", showWishlistOnly);
    btn.innerHTML = `${showWishlistOnly ? "❤️" : "🤍"} Yêu thích (<span id="wishlistCount">${wishlist.length}</span>)`;
  }
}

function toggleWishlist(productId, event) {
  if (event) event.stopPropagation();
  const idx = wishlist.indexOf(productId);
  if (idx === -1) {
    wishlist.push(productId);
    showToast("Đã thêm mẫu áo dài vào danh sách yêu thích ❤️");
  } else {
    wishlist.splice(idx, 1);
    showToast("Đã bỏ khỏi danh sách yêu thích.");
  }
  saveWishlist();
  renderStoreGrid();
  if (activeDetailProductId === productId) {
    openProductDetail(productId);
  }
}

function toggleWishlistFilter() {
  showWishlistOnly = !showWishlistOnly;
  currentPage = 1;
  updateWishlistUI();
  renderStoreGrid();
}

function onStoreSearchInput() {
  const input = document.getElementById("storeSearch");
  const clearBtn = document.getElementById("clearSearchBtn");
  if (clearBtn) {
    clearBtn.classList.toggle("visible", input.value.length > 0);
  }
  currentPage = 1;
  loadStoreProducts();
}

function clearStoreSearch() {
  const input = document.getElementById("storeSearch");
  const clearBtn = document.getElementById("clearSearchBtn");
  input.value = "";
  if (clearBtn) clearBtn.classList.remove("visible");
  input.focus();
  currentPage = 1;
  loadStoreProducts();
}

function onFilterChanged() {
  currentPage = 1;
  loadStoreProducts();
}

function selectQuickCategory(cat) {
  const catSel = document.getElementById("storeCategory");
  if (catSel) catSel.value = cat;
  document.querySelectorAll("#quickCategoryTabs .cat-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.cat === cat);
  });
  currentPage = 1;
  loadStoreProducts();
}

function onCategorySelectChange() {
  const cat = document.getElementById("storeCategory").value;
  document.querySelectorAll("#quickCategoryTabs .cat-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.cat === cat);
  });
  onFilterChanged();
}

function getProductShareUrl(product) {
  if (!product) return window.location.href;
  return `${window.location.origin}${window.location.pathname}?sp=${encodeURIComponent(product.ma_sp)}`;
}

function shareProduct(productId, event) {
  if (event) event.stopPropagation();
  const p =
    storeProducts.find((item) => item.id === productId) ||
    featuredProducts.find((item) => item.id === productId) ||
    recentlyViewed.find((item) => item.id === productId);
  if (!p) return;

  const shareUrl = getProductShareUrl(p);
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard
      .writeText(shareUrl)
      .then(() => showToast(`Đã sao chép link chia sẻ "${p.ten_sp}" (?sp=${p.ma_sp})!`))
      .catch(() => prompt("Sao chép link sản phẩm:", shareUrl));
  } else {
    prompt("Sao chép link sản phẩm:", shareUrl);
  }
}

function renderStarsText(rating) {
  const full = Math.round(Number(rating) || 0);
  return "★".repeat(Math.max(0, Math.min(5, full))) + "☆".repeat(Math.max(0, 5 - full));
}

function onPageSizeChange() {
  pageSize = parseInt(document.getElementById("storePageSize").value, 10) || 6;
  currentPage = 1;
  renderStoreGrid();
}

function goToStorePage(page) {
  currentPage = page;
  renderStoreGrid();
  const anchor = document.getElementById("catalogAnchor");
  if (anchor) anchor.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ==================== HERO SLIDER ====================
function goToHeroSlide(index) {
  const track = document.getElementById("heroSlidesTrack");
  const slides = document.querySelectorAll("#heroSlidesTrack .hero-slide");
  const dots = document.querySelectorAll("#heroSliderDots .hero-dot");
  if (!track || !slides.length) return;

  heroSlideIndex = ((index % slides.length) + slides.length) % slides.length;
  track.style.transform = `translateX(-${heroSlideIndex * 100}%)`;

  slides.forEach((slide, idx) => slide.classList.toggle("active", idx === heroSlideIndex));
  dots.forEach((dot, idx) => dot.classList.toggle("active", idx === heroSlideIndex));
}

function nextHeroSlide() {
  goToHeroSlide(heroSlideIndex + 1);
}

function prevHeroSlide() {
  goToHeroSlide(heroSlideIndex - 1);
}

function stopHeroAutoSlide() {
  if (heroSlideTimer) {
    clearInterval(heroSlideTimer);
    heroSlideTimer = null;
  }
}

function startHeroAutoSlide() {
  stopHeroAutoSlide();
  const slides = document.querySelectorAll("#heroSlidesTrack .hero-slide");
  if (slides.length <= 1) return;
  heroSlideTimer = setInterval(() => {
    nextHeroSlide();
  }, 5000);
}

function exploreCollection(category) {
  selectQuickCategory(category);
  const anchor = document.getElementById("catalogAnchor");
  if (anchor) {
    anchor.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function scrollToAppointmentForm() {
  switchView("store");
  const sec = document.getElementById("publicAppointmentSection") || document.getElementById("publicAppointmentForm");
  if (sec) {
    sec.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function renderHeroSlides(banners) {
  const track = document.getElementById("heroSlidesTrack");
  const dotsWrap = document.getElementById("heroSliderDots");
  if (!track || !dotsWrap || !Array.isArray(banners) || !banners.length) return;

  const allowedThemes = new Set(["theme-tet", "theme-wedding", "theme-heritage"]);
  track.innerHTML = banners
    .map((b, idx) => {
      const theme = allowedThemes.has(b.theme) ? b.theme : "theme-tet";
      const safeImg = sanitizeImageUrl(b.image_url || "");
      const catEsc = escapeHtml(b.cta_category || "");
      return `
        <div class="hero-slide ${theme} ${idx === 0 ? "active" : ""}" data-slide-index="${idx}">
          ${
            safeImg
              ? `<img class="hero-slide-bg" src="${escapeHtml(safeImg)}" alt="${escapeHtml(b.title || "Áo Dài Di Sản")}" loading="${idx === 0 ? "eager" : "lazy"}" />`
              : ""
          }
          <div class="hero-slide-scrim"></div>
          <div class="hero-slide-content">
            <span class="hero-badge">${escapeHtml(b.badge || "✨ Bộ Sưu Tập")}</span>
            <h2>${escapeHtml(b.title || "Bộ Sưu Tập Áo Dài")}</h2>
            <p>${escapeHtml(b.description || "")}</p>
            <div class="hero-actions">
              <button type="button" class="btn-hero-primary" data-category="${catEsc}" onclick="exploreCollection(this.dataset.category || '')">
                ${escapeHtml(b.cta_label || "Khám phá ngay →")}
              </button>
              <button type="button" class="btn-hero-secondary" onclick="scrollToAppointmentForm()">
                📅 Đặt lịch thử áo dài
              </button>
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  dotsWrap.innerHTML = banners
    .map(
      (b, idx) => `
        <button type="button" class="hero-dot ${idx === 0 ? "active" : ""}" data-slide="${idx}" aria-label="${escapeHtml(b.title || `Cảnh ${idx + 1}`)}"></button>
      `
    )
    .join("");

  goToHeroSlide(0);
  startHeroAutoSlide();
}

async function loadStoreBanners() {
  try {
    const data = await apiFetch("/api/store/banners");
    if (Array.isArray(data.banners) && data.banners.length) {
      renderHeroSlides(data.banners);
    }
  } catch (_) {
    // Giữ nguyên 3 cảnh mặc định trong HTML nếu API chưa sẵn sàng
  }
}

function initHeroSlider() {
  const slider = document.getElementById("heroSlider");
  const prevBtn = document.getElementById("heroPrevBtn");
  const nextBtn = document.getElementById("heroNextBtn");
  const dotsWrap = document.getElementById("heroSliderDots");
  if (!slider) return;

  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      prevHeroSlide();
      startHeroAutoSlide();
    });
  }
  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      nextHeroSlide();
      startHeroAutoSlide();
    });
  }
  if (dotsWrap) {
    dotsWrap.addEventListener("click", (e) => {
      const dot = e.target.closest(".hero-dot");
      if (!dot) return;
      const idx = parseInt(dot.dataset.slide || "0", 10);
      goToHeroSlide(idx);
      startHeroAutoSlide();
    });
  }

  slider.addEventListener("mouseenter", stopHeroAutoSlide);
  slider.addEventListener("mouseleave", startHeroAutoSlide);

  let touchStartX = 0;
  slider.addEventListener(
    "touchstart",
    (e) => {
      touchStartX = e.changedTouches?.[0]?.clientX || 0;
    },
    { passive: true }
  );
  slider.addEventListener(
    "touchend",
    (e) => {
      const touchEndX = e.changedTouches?.[0]?.clientX || 0;
      const diff = touchStartX - touchEndX;
      if (Math.abs(diff) > 40) {
        if (diff > 0) nextHeroSlide();
        else prevHeroSlide();
        startHeroAutoSlide();
      }
    },
    { passive: true }
  );

  goToHeroSlide(0);
  startHeroAutoSlide();
}

// ==================== SKELETON LOADING ====================
function renderStoreSkeleton(count = 6) {
  const grid = document.getElementById("storeGrid");
  const pagBar = document.getElementById("storePaginationBar");
  if (!grid) return;
  if (pagBar) pagBar.style.display = "none";

  grid.innerHTML = Array.from({ length: count })
    .map(
      () => `
        <div class="skeleton-card" aria-hidden="true">
          <div class="skeleton-media"></div>
          <div class="skeleton-body">
            <div class="skeleton-line w-40"></div>
            <div class="skeleton-line w-80"></div>
            <div class="skeleton-line w-60"></div>
            <div class="skeleton-pill-row">
              <div class="skeleton-pill"></div>
              <div class="skeleton-pill"></div>
              <div class="skeleton-pill"></div>
            </div>
          </div>
        </div>
      `
    )
    .join("");
}

function renderFeaturedSkeleton(count = 3) {
  const section = document.getElementById("featuredSection");
  const grid = document.getElementById("featuredGrid");
  if (!section || !grid) return;
  section.style.display = "block";

  grid.innerHTML = Array.from({ length: count })
    .map(
      () => `
        <div class="featured-skeleton-card" aria-hidden="true">
          <div class="skeleton-media"></div>
          <div style="flex:1;display:flex;flex-direction:column;gap:8px;">
            <div class="skeleton-line w-40"></div>
            <div class="skeleton-line w-80"></div>
            <div class="skeleton-line w-60"></div>
          </div>
        </div>
      `
    )
    .join("");
}

// ==================== RECENTLY VIEWED ====================
function loadRecentlyViewed() {
  try {
    const parsed = JSON.parse(localStorage.getItem(RECENTLY_VIEWED_STORAGE_KEY) || "[]");
    recentlyViewed = Array.isArray(parsed) ? parsed.slice(0, 6) : [];
  } catch {
    recentlyViewed = [];
  }
  renderRecentlyViewed();
}

function saveRecentlyViewed() {
  try {
    localStorage.setItem(RECENTLY_VIEWED_STORAGE_KEY, JSON.stringify(recentlyViewed.slice(0, 6)));
  } catch {
    // Ignore storage quota errors
  }
}

function recordRecentlyViewed(product) {
  if (!product || !product.id) return;
  const snapshot = {
    id: product.id,
    ma_sp: product.ma_sp,
    ten_sp: product.ten_sp,
    loai_sp: product.loai_sp,
    chat_lieu: product.chat_lieu,
    kich_co: product.kich_co,
    mau_sac: product.mau_sac,
    gia_ban: product.gia_ban,
    so_luong_ton: product.so_luong_ton,
    mau_hex: product.mau_hex || "#8b1e24",
    image_url: product.image_url || "",
    mo_ta: product.mo_ta || "",
  };
  recentlyViewed = [snapshot, ...recentlyViewed.filter((item) => item.id !== product.id)].slice(0, 6);
  saveRecentlyViewed();
  renderRecentlyViewed();
}

function syncRecentlyViewedWithStore() {
  if (!recentlyViewed.length || !storeProducts.length) return;
  let updated = false;
  recentlyViewed = recentlyViewed.map((item) => {
    const live =
      storeProducts.find((p) => p.id === item.id) ||
      featuredProducts.find((p) => p.id === item.id);
    if (live) {
      updated = true;
      return {
        ...item,
        ma_sp: live.ma_sp,
        ten_sp: live.ten_sp,
        loai_sp: live.loai_sp,
        chat_lieu: live.chat_lieu,
        kich_co: live.kich_co,
        mau_sac: live.mau_sac,
        gia_ban: live.gia_ban,
        so_luong_ton: live.so_luong_ton,
        mau_hex: live.mau_hex || "#8b1e24",
        image_url: live.image_url || "",
        mo_ta: live.mo_ta || "",
      };
    }
    return item;
  });
  if (updated) saveRecentlyViewed();
}

function renderRecentlyViewed() {
  const section = document.getElementById("recentlyViewedSection");
  const grid = document.getElementById("recentlyViewedGrid");
  if (!section || !grid) return;

  if (!recentlyViewed.length) {
    section.classList.add("hidden");
    grid.innerHTML = "";
    return;
  }

  section.classList.remove("hidden");
  grid.innerHTML = recentlyViewed
    .map((p) => {
      const hex = escapeHtml(p.mau_hex || "#8b1e24");
      const imgHtml = p.image_url
        ? `<img src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.ten_sp)}" loading="lazy" onerror="this.style.display='none'" />`
        : "";
      const stockText = p.so_luong_ton > 0 ? `Còn ${p.so_luong_ton}` : "Hết hàng";
      return `
        <div class="recent-card" onclick="openProductDetail(${p.id})">
          <div class="recent-thumb" style="background: linear-gradient(135deg, ${hex} 0%, #2b1817 100%);">
            ${imgHtml}
            <span class="recent-code">${escapeHtml(p.ma_sp)}</span>
          </div>
          <div class="recent-body">
            <div class="recent-title" title="${escapeHtml(p.ten_sp)}">${escapeHtml(p.ten_sp)}</div>
            <div class="recent-price">${fmtMoney(p.gia_ban)}</div>
            <div class="recent-meta">Size ${escapeHtml(p.kich_co)} • ${stockText}</div>
          </div>
        </div>
      `;
    })
    .join("");
}

function clearRecentlyViewed() {
  recentlyViewed = [];
  saveRecentlyViewed();
  renderRecentlyViewed();
  showToast("Đã xóa lịch sử sản phẩm vừa xem.");
}

// ==================== SCROLL TO TOP ====================
function scrollToPageTop() {
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function initScrollToTop() {
  const btn = document.getElementById("scrollToTopBtn");
  if (!btn) return;
  const toggleVisibility = () => {
    btn.classList.toggle("show", window.scrollY > 320);
  };
  window.addEventListener("scroll", toggleVisibility, { passive: true });
  toggleVisibility();
}

// ==================== EMPTY STATE & FILTER RESET ====================
function renderEmptyState({
  icon = "🌸",
  title = "Chưa có dữ liệu",
  description = "",
  descriptionHtml = "",
  actionLabel = "",
  actionOnClick = "",
  compact = false,
  fullGrid = false,
}) {
  const descContent = descriptionHtml || escapeHtml(description);
  const actionHtml =
    actionLabel && actionOnClick
      ? `<div class="empty-state-actions">
          <button type="button" class="btn btn-primary btn-sm" onclick="${actionOnClick}">
            ${escapeHtml(actionLabel)}
          </button>
        </div>`
      : "";
  const gridStyle = fullGrid ? ' style="grid-column: 1 / -1;"' : "";
  return `
    <div class="empty-state-card${compact ? " compact" : ""}"${gridStyle}>
      <div class="empty-state-icon" aria-hidden="true">${icon}</div>
      <h4 class="empty-state-title">${escapeHtml(title)}</h4>
      ${descContent ? `<p class="empty-state-desc">${descContent}</p>` : ""}
      ${actionHtml}
    </div>
  `;
}

function resetStoreFilters() {
  const searchEl = document.getElementById("storeSearch");
  const clearBtn = document.getElementById("clearSearchBtn");
  if (searchEl) searchEl.value = "";
  if (clearBtn) clearBtn.classList.remove("visible");

  const resetDefaults = {
    storeCategory: "Tất cả",
    storeMaterial: "Tất cả",
    storeColor: "Tất cả",
    storeSize: "Tất cả",
    storeStock: "",
    storePriceRange: "",
    storeSort: "default",
  };
  Object.entries(resetDefaults).forEach(([id, val]) => {
    const el = document.getElementById(id);
    if (el) el.value = val;
  });

  document.querySelectorAll("#quickCategoryTabs .cat-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.cat === "Tất cả");
  });

  showWishlistOnly = false;
  currentPage = 1;
  updateWishlistUI();
  loadStoreProducts();
}

// ==================== STOREFRONT ====================
async function loadStoreProducts() {
  const reqSeq = ++storeLoadSeq;
  renderStoreSkeleton(pageSize);
  if (!featuredProducts.length) {
    renderFeaturedSkeleton(3);
  }

  const params = new URLSearchParams({
    q: document.getElementById("storeSearch").value.trim(),
    loai_sp: document.getElementById("storeCategory").value,
    chat_lieu: document.getElementById("storeMaterial")?.value || "Tất cả",
    mau_sac: document.getElementById("storeColor")?.value || "Tất cả",
    kich_co: document.getElementById("storeSize").value,
    stock: document.getElementById("storeStock").value,
    price_range: document.getElementById("storePriceRange").value,
    sort: document.getElementById("storeSort").value,
  });

  try {
    const data = await apiFetch(`/api/store/products?${params.toString()}`);
    if (reqSeq !== storeLoadSeq) return;

    storeProducts = data.products || [];
    featuredProducts = data.featured_products || [];
    activeStoreVouchers = data.vouchers || [];
    if (typeof data.shipping_fee === "number") shippingFeeAmount = data.shipping_fee;
    if (typeof data.free_shipping_threshold === "number") freeShippingThreshold = data.free_shipping_threshold;
    if (data.bank_info) bankTransferConfig = { ...bankTransferConfig, ...data.bank_info };

    if (!filtersInitialized) {
      filtersInitialized = true;
      const catSel = document.getElementById("storeCategory");
      const quickTabs = document.getElementById("quickCategoryTabs");
      (data.categories || []).forEach((c) => {
        catSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`);
        if (quickTabs) {
          quickTabs.insertAdjacentHTML(
            "beforeend",
            `<button type="button" class="cat-tab" data-cat="${escapeHtml(c)}" onclick="selectQuickCategory('${escapeHtml(c)}')">${escapeHtml(c)}</button>`
          );
        }
      });
      const matSel = document.getElementById("storeMaterial");
      if (matSel) {
        (data.materials || []).forEach((m) => {
          matSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`);
        });
      }
      const colorSel = document.getElementById("storeColor");
      if (colorSel) {
        (data.colors || []).forEach((cl) => {
          colorSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(cl)}">${escapeHtml(cl)}</option>`);
        });
      }
      const sizeSel = document.getElementById("storeSize");
      (data.sizes || []).forEach((s) => {
        sizeSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(s)}">Size ${escapeHtml(s)}</option>`);
      });
    }

    renderHeroVoucherStrip();
    renderFeaturedProducts();
    renderStoreGrid();
    syncRecentlyViewedWithStore();
    renderRecentlyViewed();

    if (!sharedProductHandled) {
      sharedProductHandled = true;
      const params = new URLSearchParams(window.location.search);
      const sharedCode = params.get("sp") || params.get("product");
      if (sharedCode) {
        const matched = storeProducts.find(
          (item) => item.ma_sp.toLowerCase() === sharedCode.trim().toLowerCase()
        );
        if (matched) openProductDetail(matched.id);
      }
    }
  } catch (err) {
    if (reqSeq !== storeLoadSeq) return;
    const grid = document.getElementById("storeGrid");
    if (grid) {
      grid.innerHTML = renderEmptyState({
        icon: "⚠️",
        title: "Không thể tải danh sách sản phẩm",
        description: "Kết nối đang gián đoạn. Vui lòng thử tải lại sau giây lát.",
        actionLabel: "Thử tải lại",
        actionOnClick: "loadStoreProducts()",
        fullGrid: true,
      });
    }
    if (!featuredProducts.length) {
      const featSection = document.getElementById("featuredSection");
      if (featSection) featSection.style.display = "none";
    }
    showToast(err.message, "error");
  }
}

function renderFeaturedProducts() {
  const section = document.getElementById("featuredSection");
  const grid = document.getElementById("featuredGrid");
  if (!section || !grid) return;

  if (!featuredProducts.length) {
    section.style.display = "none";
    return;
  }

  section.style.display = "block";
  grid.innerHTML = featuredProducts
    .map((p, idx) => {
      const hex = escapeHtml(p.mau_hex || "#8b1e24");
      const imgHtml = p.image_url
        ? `<img src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.ten_sp)}" loading="lazy" onerror="this.style.display='none'" />`
        : "";
      const soldLabel = p.da_ban > 0 ? `Đã bán ${p.da_ban}` : `Top #${idx + 1} nổi bật`;

      return `
        <div class="featured-card" onclick="openProductDetail(${p.id})">
          <div class="featured-thumb" style="background: linear-gradient(135deg, ${hex} 0%, #2b1817 100%);">
            ${imgHtml}
            <span style="position:relative;z-index:2;background:rgba(0,0,0,0.45);padding:2px 6px;border-radius:6px;">${escapeHtml(p.ma_sp)}</span>
          </div>
          <div class="featured-info">
            <span class="badge badge-warn" style="font-size:10px;">🔥 ${soldLabel}</span>
            <div class="featured-title" title="${escapeHtml(p.ten_sp)}">${escapeHtml(p.ten_sp)}</div>
            <div class="featured-price">${fmtMoney(p.gia_ban)}</div>
            <div class="featured-sub">Size ${escapeHtml(p.kich_co)} • ${escapeHtml(p.mau_sac)} • Còn ${p.so_luong_ton}</div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderStoreGrid() {
  const grid = document.getElementById("storeGrid");
  const pagBar = document.getElementById("storePaginationBar");
  const displayList = showWishlistOnly
    ? storeProducts.filter((p) => isWishlisted(p.id))
    : storeProducts;

  if (!displayList.length) {
    grid.innerHTML = showWishlistOnly
      ? renderEmptyState({
          icon: "🤍",
          title: "Chưa có mẫu áo dài yêu thích",
          description:
            "Hãy nhấn biểu tượng trái tim trên các mẫu áo dài bạn ưng ý để lưu lại xem sau.",
          actionLabel: "Khám phá tất cả áo dài",
          actionOnClick: "resetStoreFilters()",
          fullGrid: true,
        })
      : renderEmptyState({
          icon: "🌸",
          title: "Không tìm thấy mẫu áo dài phù hợp",
          description:
            "Thử thay đổi từ khóa tìm kiếm, khoảng giá hoặc đặt lại bộ lọc để xem toàn bộ bộ sưu tập.",
          actionLabel: "Xóa bộ lọc & xem tất cả",
          actionOnClick: "resetStoreFilters()",
          fullGrid: true,
        });
    if (pagBar) pagBar.style.display = "none";
    return;
  }

  const totalItems = displayList.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  if (currentPage > totalPages) currentPage = totalPages;

  const startIdx = (currentPage - 1) * pageSize;
  const pageItems = displayList.slice(startIdx, startIdx + pageSize);

  const featuredIdSet = new Set((featuredProducts || []).map((item) => item.id));

  grid.innerHTML = pageItems
    .map((p) => {
      const outOfStock = p.so_luong_ton <= 0;
      const liked = isWishlisted(p.id);
      const isBestSeller = featuredIdSet.has(p.id) || Number(p.da_ban || 0) > 0;
      const stockBadge = outOfStock
        ? `<span class="badge badge-err">Hết hàng</span>`
        : p.can_canh_bao
        ? `<span class="badge badge-warn">Sắp hết (${p.so_luong_ton})</span>`
        : `<span class="badge badge-ok">Còn hàng (${p.so_luong_ton})</span>`;
      const bestSellerTag = isBestSeller
        ? `<span class="tag-bestseller">🔥 Bán chạy${Number(p.da_ban || 0) > 0 ? ` • ${p.da_ban}` : ""}</span>`
        : "";
      const hex = escapeHtml(p.mau_hex || "#8b1e24");
      const imgHtml = p.image_url
        ? `<img class="product-visual-img" src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.ten_sp)}" loading="lazy" onerror="this.style.display='none'" />`
        : "";

      return `
        <article class="product-card">
          <div class="product-visual" style="background: linear-gradient(135deg, ${hex} 0%, #2b1817 100%);" onclick="openProductDetail(${p.id})">
            ${imgHtml}
            <div class="product-visual-overlay"></div>
            <div class="product-visual-top">
              <div class="product-visual-left">
                <div class="product-visual-badges-row">
                  <span class="product-code">${escapeHtml(p.ma_sp)}</span>
                  ${stockBadge}
                </div>
                ${bestSellerTag}
              </div>
              <div class="product-visual-right">
                <button type="button" class="share-icon-btn" title="Chia sẻ link sản phẩm" aria-label="Chia sẻ link ${escapeHtml(p.ten_sp)}" onclick="shareProduct(${p.id}, event)">
                  🔗
                </button>
                <button type="button" class="wishlist-btn ${liked ? "active" : ""}" title="${liked ? "Bỏ yêu thích" : "Thêm vào yêu thích"}" aria-label="${liked ? "Bỏ yêu thích" : "Yêu thích"} ${escapeHtml(p.ten_sp)}" aria-pressed="${liked ? "true" : "false"}" onclick="toggleWishlist(${p.id}, event)">
                  ${liked ? "❤️" : "🤍"}
                </button>
              </div>
            </div>
            <div class="product-motif">
              <span>${escapeHtml(p.mau_sac)}</span>
              <div class="product-visual-quickbar">
                <button type="button" class="card-quick-btn" onclick="openProductDetail(${p.id}); event.stopPropagation();">
                  👁️ Xem chi tiết
                </button>
                <button type="button" class="card-quick-btn quick-add" ${outOfStock ? "disabled" : ""} onclick="event.stopPropagation(); addToCart(${p.id}, false)">
                  ⚡ Thêm nhanh
                </button>
              </div>
            </div>
          </div>
          <div class="product-body">
            <div class="product-cat">${escapeHtml(p.loai_sp)}</div>
            <h3 class="product-title" title="${escapeHtml(p.ten_sp)}" onclick="openProductDetail(${p.id})">${escapeHtml(p.ten_sp)}</h3>
            <div class="card-rating">
              ${
                p.review_count > 0
                  ? `⭐ ${p.avg_rating}/5 <span style="color:var(--muted);font-weight:400;">(${p.review_count} đánh giá)</span>`
                  : `<span style="color:var(--muted);font-weight:400;">☆ Chưa có đánh giá</span>`
              }
            </div>
            <div class="product-meta">
              <span class="meta-tag">🧵 ${escapeHtml(p.chat_lieu)}</span>
              <span class="meta-tag">📏 Size ${escapeHtml(p.kich_co)}</span>
              <span class="meta-tag">🎨 ${escapeHtml(p.mau_sac)}</span>
            </div>
            <p class="product-desc">${escapeHtml(p.mo_ta || "Thiết kế tinh tế, tôn dáng truyền thống Việt Nam.")}</p>
            <div class="size-picker-row">
              <span class="size-picker-label">Chọn size:</span>
              ${AVAILABLE_SIZES.map((sz) => {
                const isSel = getSelectedSize(p) === sz;
                return `<button type="button" class="size-pill ${isSel ? "active" : ""}" onclick="selectProductSize(${p.id}, '${sz}', event)">${sz}</button>`;
              }).join("")}
            </div>
            <div class="product-price-row">
              <span class="product-price">${fmtMoney(p.gia_ban)}</span>
            </div>
            <div class="product-actions">
              <button type="button" class="btn btn-outline" ${outOfStock ? "disabled" : ""} onclick="addToCart(${p.id}, false)">
                + Thêm vào giỏ hàng
              </button>
              <button type="button" class="btn btn-primary" ${outOfStock ? "disabled" : ""} onclick="addToCart(${p.id}, true)">
                Mua ngay
              </button>
            </div>
          </div>
        </article>
      `;
    })
    .join("");

  renderPagination(totalItems, totalPages, startIdx + 1, Math.min(startIdx + pageSize, totalItems));
}

function renderPagination(totalItems, totalPages, fromIdx, toIdx) {
  const pagBar = document.getElementById("storePaginationBar");
  const summaryEl = document.getElementById("paginationSummary");
  const controlsEl = document.getElementById("paginationControls");
  if (!pagBar || !summaryEl || !controlsEl) return;

  pagBar.style.display = "flex";
  summaryEl.textContent = `Đang xem ${fromIdx}–${toIdx} trên tổng ${totalItems} mẫu áo dài`;

  let html = `<button type="button" class="page-btn" ${currentPage <= 1 ? "disabled" : ""} onclick="goToStorePage(${currentPage - 1})">« Trước</button>`;
  for (let i = 1; i <= totalPages; i++) {
    html += `<button type="button" class="page-btn ${i === currentPage ? "active" : ""}" onclick="goToStorePage(${i})">${i}</button>`;
  }
  html += `<button type="button" class="page-btn" ${currentPage >= totalPages ? "disabled" : ""} onclick="goToStorePage(${currentPage + 1})">Sau »</button>`;
  controlsEl.innerHTML = html;
}

function toggleDetailZoom(event) {
  if (event) event.stopPropagation();
  const media = document.getElementById("detailZoomStage");
  const btn = document.getElementById("detailZoomToggleBtn");
  if (!media) return;
  const next = !media.classList.contains("is-zoomed");
  media.classList.toggle("is-zoomed", next);
  if (btn) btn.textContent = next ? "🔍 Thu gọn" : "🔍 Phóng to 2x";
}

function moveDetailZoomLens(event) {
  const media = document.getElementById("detailZoomStage");
  if (!media || !media.classList.contains("is-zoomed")) return;
  const rect = media.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const x = Math.max(0, Math.min(100, ((event.clientX - rect.left) / rect.width) * 100));
  const y = Math.max(0, Math.min(100, ((event.clientY - rect.top) / rect.height) * 100));
  media.style.setProperty("--zoom-x", `${x.toFixed(1)}%`);
  media.style.setProperty("--zoom-y", `${y.toFixed(1)}%`);
}

let activeDetailGallerySlides = [];

function selectDetailGallerySlide(index) {
  const slide = activeDetailGallerySlides[index];
  const stage = document.getElementById("detailZoomStage");
  const captionSub = document.getElementById("detailGallerySlideLabel");
  if (!slide || !stage) return;

  stage.classList.remove("is-zoomed");
  const btn = document.getElementById("detailZoomToggleBtn");
  if (btn) btn.textContent = "🔍 Phóng to 2x";

  const img = stage.querySelector("img");
  if (img) {
    if (slide.showImage && slide.src) {
      img.src = slide.src;
      img.style.display = "block";
      stage.style.setProperty("--img-pos", slide.pos || "center 15%");
      stage.style.setProperty("--base-scale", String(slide.scale || 1));
    } else {
      img.style.display = "none";
    }
  }
  if (captionSub) captionSub.textContent = slide.caption || "";
  document.querySelectorAll("#detailGalleryThumbs .detail-thumb-btn").forEach((el, idx) => {
    el.classList.toggle("active", idx === index);
  });
}

function openProductDetail(productId) {
  const p =
    storeProducts.find((item) => item.id === productId) ||
    featuredProducts.find((item) => item.id === productId) ||
    recentlyViewed.find((item) => item.id === productId);
  if (!p) return;
  activeDetailProductId = productId;
  recordRecentlyViewed(p);

  const outOfStock = p.so_luong_ton <= 0;
  const liked = isWishlisted(p.id);
  const hex = escapeHtml(p.mau_hex || "#8b1e24");
  const hasPhoto = Boolean(p.image_url);
  const safeImg = escapeHtml(p.image_url || "");
  const shareUrl = getProductShareUrl(p);

  activeDetailGallerySlides = [
    {
      label: "Toàn dáng",
      caption: `${p.ma_sp} • Toàn dáng 3:4`,
      src: p.image_url || "",
      showImage: hasPhoto,
      pos: "center 15%",
      scale: 1,
    },
    {
      label: "Cận cổ áo",
      caption: `${p.ma_sp} • Cận họa tiết cổ & ngực`,
      src: p.image_url || "",
      showImage: hasPhoto,
      pos: "center 24%",
      scale: 1.38,
    },
    {
      label: "Tà & chất vải",
      caption: `${p.chat_lieu || "Lụa tơ tằm"} • ${p.mau_sac || ""}`,
      src: p.image_url || "",
      showImage: hasPhoto,
      pos: "center 72%",
      scale: 1.28,
    },
  ];

  const imgHtml = hasPhoto
    ? `<img src="${safeImg}" alt="${escapeHtml(p.ten_sp)}" onerror="this.style.display='none'" />`
    : "";

  const thumbsHtml = activeDetailGallerySlides
    .map(
      (s, idx) => `
      <button type="button" class="detail-thumb-btn ${idx === 0 ? "active" : ""}" onclick="selectDetailGallerySlide(${idx})">
        <div class="detail-thumb-visual" style="background: linear-gradient(135deg, ${hex} 0%, #2b1817 100%);">
          ${
            s.showImage && safeImg
              ? `<img src="${safeImg}" alt="${escapeHtml(s.label)}" style="object-position:${s.pos};transform:scale(${s.scale});" onerror="this.style.display='none'" />`
              : `<span>${escapeHtml(p.ma_sp)}</span>`
          }
        </div>
        <span class="detail-thumb-label">${escapeHtml(s.label)}</span>
      </button>
    `
    )
    .join("");

  const chosenSize = getSelectedSize(p);
  const customMeasure = customMeasurementsByProduct[p.id] || {};
  const sizeRowsHtml = SIZE_GUIDE_ROWS.map((row) => {
    const isCurrent = row.size.toUpperCase() === chosenSize.toUpperCase();
    return `
      <tr data-size="${row.size}" class="${isCurrent ? "size-row-active" : ""}">
        <td>${row.size}${isCurrent ? " ★" : ""}</td>
        <td>${row.height}</td>
        <td>${row.weight}</td>
        <td>${row.bust}</td>
        <td>${row.waist}</td>
        <td>${row.hip}</td>
      </tr>
    `;
  }).join("");

  const detailSizePillsHtml = AVAILABLE_SIZES.map((sz) => {
    const isSel = chosenSize === sz;
    return `<button type="button" data-size="${sz}" class="size-pill ${isSel ? "active" : ""}" onclick="selectProductSize(${p.id}, '${sz}', event)">${getSizeDisplayLabel(sz)}</button>`;
  }).join("");

  document.getElementById("productDetailContent").innerHTML = `
    <div class="detail-layout">
      <div class="detail-gallery-col">
        <div id="detailZoomStage" class="detail-media" style="background: linear-gradient(135deg, ${hex} 0%, #2b1817 100%);" onclick="toggleDetailZoom(event)" onmousemove="moveDetailZoomLens(event)" onmouseleave="if(this.classList.contains('is-zoomed')) toggleDetailZoom()">
          <button id="detailZoomToggleBtn" type="button" class="detail-zoom-btn" onclick="toggleDetailZoom(event)">🔍 Phóng to 2x</button>
          ${imgHtml}
          <div class="product-visual-overlay"></div>
          <div class="detail-media-caption">
            <div id="detailGallerySlideLabel" style="font-size:12px;font-family:'Be Vietnam Pro',sans-serif;opacity:0.9;">${escapeHtml(p.ma_sp)} • Toàn dáng 3:4</div>
            <div>${escapeHtml(p.mau_sac)}</div>
          </div>
        </div>
        <div id="detailGalleryThumbs" class="detail-gallery-thumbs" aria-label="Bộ ảnh góc nhìn sản phẩm">
          ${thumbsHtml}
        </div>
      </div>
      <div class="detail-info">
        <div>
          <div class="product-cat">${escapeHtml(p.loai_sp)}</div>
          <h3 style="font-family:'Playfair Display',serif;font-size:23px;color:var(--text);">${escapeHtml(p.ten_sp)}</h3>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
          <span style="font-size:24px;font-weight:700;color:var(--crimson);">${fmtMoney(p.gia_ban)}</span>
          <span class="badge ${outOfStock ? "badge-err" : p.can_canh_bao ? "badge-warn" : "badge-ok"}">
            ${escapeHtml(p.trang_thai_ton)} (Còn ${p.so_luong_ton})
          </span>
        </div>
        <div class="detail-specs">
          <div><strong>Mã SP:</strong> ${escapeHtml(p.ma_sp)}</div>
          <div><strong>Size chuẩn:</strong> ${escapeHtml(p.kich_co)}</div>
          <div><strong>Chất liệu:</strong> ${escapeHtml(p.chat_lieu)}</div>
          <div><strong>Màu sắc:</strong> ${escapeHtml(p.mau_sac)}</div>
        </div>
        <p style="font-size:13px;color:var(--muted);line-height:1.6;">
          ${escapeHtml(p.mo_ta || "Thiết kế áo dài thủ công tinh xảo, tôn dáng thanh lịch cho mọi dịp lễ, cưới hỏi và sự kiện.")}
        </p>

        <div id="detailSizePicker" class="size-picker-row" style="margin-bottom:2px;">
          <span class="size-picker-label">Chọn size / may đo:</span>
          ${detailSizePillsHtml}
        </div>

        <div id="customMeasureBox" class="custom-measure-box ${chosenSize === "May đo" ? "open" : ""}">
          <div class="custom-measure-title">✂️ Nhập số đo riêng của bạn (đính kèm trực tiếp vào đơn hàng)</div>
          <div class="measure-inputs" style="margin-bottom:6px;">
            <div>
              <label for="cmHeight">Cao (cm)</label>
              <input id="cmHeight" type="number" min="130" max="200" placeholder="160" value="${escapeHtml(customMeasure.height || "")}" oninput="syncCustomMeasureInputs(${p.id})" />
            </div>
            <div>
              <label for="cmWeight">Nặng (kg)</label>
              <input id="cmWeight" type="number" min="30" max="120" placeholder="52" value="${escapeHtml(customMeasure.weight || "")}" oninput="syncCustomMeasureInputs(${p.id})" />
            </div>
            <div>
              <label for="cmBust">Ngực (cm)</label>
              <input id="cmBust" type="number" min="65" max="130" placeholder="86" value="${escapeHtml(customMeasure.bust || "")}" oninput="syncCustomMeasureInputs(${p.id})" />
            </div>
            <div>
              <label for="cmWaist">Eo (cm)</label>
              <input id="cmWaist" type="number" min="50" max="115" placeholder="68" value="${escapeHtml(customMeasure.waist || "")}" oninput="syncCustomMeasureInputs(${p.id})" />
            </div>
            <div>
              <label for="cmHip">Mông (cm)</label>
              <input id="cmHip" type="number" min="70" max="140" placeholder="92" value="${escapeHtml(customMeasure.hip || "")}" oninput="syncCustomMeasureInputs(${p.id})" />
            </div>
          </div>
          <input id="cmNote" type="text" maxlength="160" placeholder="Ghi chú riêng (VD: tay lỡ 40cm, tà qua mắt cá...)" value="${escapeHtml(customMeasure.note || "")}" oninput="syncCustomMeasureInputs(${p.id})" style="width:100%;padding:6px 8px;border:1px solid var(--border);border-radius:7px;font-family:inherit;font-size:12px;background:#fff;" />
        </div>

        <div class="measure-advisor">
          <div class="measure-advisor-title">✨ Tư vấn chọn size theo số đo (Cao / Nặng / 3 vòng)</div>
          <div class="measure-inputs">
            <div>
              <label for="mHeight">Chiều cao (cm)</label>
              <input id="mHeight" type="number" min="130" max="200" placeholder="160" />
            </div>
            <div>
              <label for="mWeight">Cân nặng (kg)</label>
              <input id="mWeight" type="number" min="30" max="120" placeholder="52" />
            </div>
            <div>
              <label for="mBust">Vòng ngực (cm)</label>
              <input id="mBust" type="number" min="65" max="130" placeholder="86" />
            </div>
            <div>
              <label for="mWaist">Vòng eo (cm)</label>
              <input id="mWaist" type="number" min="50" max="115" placeholder="68" />
            </div>
            <div>
              <label for="mHip">Vòng mông (cm)</label>
              <input id="mHip" type="number" min="70" max="140" placeholder="92" />
            </div>
          </div>
          <button type="button" class="btn btn-gold btn-sm" onclick="suggestSizeByMeasurements(${p.id})">
            📏 Tư vấn &amp; chọn size phù hợp
          </button>
          <div id="measureResult" class="measure-result"></div>
        </div>

        <div class="size-guide">
          <strong>📏 Bảng hướng dẫn chọn size Áo Dài (S / M / L / XL)</strong>
          <div class="table-wrap">
            <table id="detailSizeTable" class="size-table">
              <thead>
                <tr>
                  <th>Size</th>
                  <th>Chiều cao</th>
                  <th>Cân nặng</th>
                  <th>Vòng ngực</th>
                  <th>Vòng eo</th>
                  <th>Vòng mông</th>
                </tr>
              </thead>
              <tbody>${sizeRowsHtml}</tbody>
            </table>
          </div>
        </div>

        <div class="share-link-bar">
          <span style="font-size:12px;font-weight:700;color:var(--crimson);white-space:nowrap;">🔗 Link chia sẻ:</span>
          <input id="detailShareLinkInput" type="text" readonly value="${escapeHtml(shareUrl)}" aria-label="Link chia sẻ sản phẩm" onclick="this.select()" />
          <button type="button" class="btn btn-outline btn-sm" onclick="shareProduct(${p.id})">Sao chép</button>
        </div>

        <div class="detail-actions">
          <button type="button" class="btn btn-outline ${liked ? "wishlist-filter-btn active" : ""}" onclick="toggleWishlist(${p.id})">
            ${liked ? "❤️ Đã thích" : "🤍 Yêu thích"}
          </button>
          <button type="button" class="btn btn-outline" onclick="shareProduct(${p.id})">
            🔗 Chia sẻ (?sp=${escapeHtml(p.ma_sp)})
          </button>
          <button type="button" class="btn btn-outline" style="flex:1;" ${outOfStock ? "disabled" : ""} onclick="addToCart(${p.id}, false)">
            + Thêm vào giỏ
          </button>
          <button type="button" class="btn btn-primary" style="flex:1;" ${outOfStock ? "disabled" : ""} onclick="closeProductDetail(); addToCart(${p.id}, true)">
            Mua ngay
          </button>
        </div>

        <div class="reviews-section">
          <div class="reviews-head">
            <h4>⭐ Đánh giá 1–5 sao từ khách hàng</h4>
            <span id="detailReviewSummary" style="font-size:12px;color:var(--muted);">Đang tải đánh giá...</span>
          </div>
          <div id="detailReviewBoxHero" class="review-summary-box" style="display:none;">
            <span id="detailReviewScoreBig" class="review-score-big">5.0</span>
            <div>
              <div id="detailReviewStarsBig" class="review-stars">★★★★★</div>
              <div id="detailReviewCountLabel" style="font-size:11.5px;color:var(--muted);"></div>
            </div>
          </div>
          <form class="review-form" onsubmit="submitProductReview(event, ${p.id})">
            <div class="star-picker" id="reviewStarPicker">
              <span style="font-size:12px;color:var(--muted);margin-right:4px;">Chấm điểm:</span>
              ${[1, 2, 3, 4, 5]
                .map(
                  (n) =>
                    `<button type="button" class="star-btn ${n <= 5 ? "active" : ""}" data-star="${n}" aria-label="Chấm ${n} sao" onclick="setReviewStars(${n})">★</button>`
                )
                .join("")}
              <span id="reviewStarLabel" class="star-picker-label">Tuyệt vời (5/5)</span>
            </div>
            <div class="grid-2" style="margin-bottom:8px;">
              <input id="rvName" type="text" required placeholder="Tên của bạn *" style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-family:inherit;font-size:13px;" />
              <input id="rvComment" type="text" maxlength="500" placeholder="Cảm nhận về chất vải, phom dáng..." style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-family:inherit;font-size:13px;" />
            </div>
            <button type="submit" class="btn btn-primary btn-sm">Gửi đánh giá</button>
          </form>
          <div id="detailReviewList" class="review-list"></div>
        </div>
      </div>
    </div>
  `;

  selectedReviewStars = 5;
  document.getElementById("productDetailModal").classList.add("open");
  loadProductReviews(p.id);
}

const STAR_LABELS = {
  1: "Chưa hài lòng (1/5)",
  2: "Tạm được (2/5)",
  3: "Bình thường (3/5)",
  4: "Hài lòng (4/5)",
  5: "Tuyệt vời (5/5)",
};

function setReviewStars(starCount) {
  selectedReviewStars = starCount;
  document.querySelectorAll("#reviewStarPicker .star-btn").forEach((btn) => {
    btn.classList.toggle("active", Number(btn.dataset.star) <= starCount);
  });
  const labelEl = document.getElementById("reviewStarLabel");
  if (labelEl) labelEl.textContent = STAR_LABELS[starCount] || `${starCount}/5`;
}

async function loadProductReviews(productId) {
  const summaryEl = document.getElementById("detailReviewSummary");
  const listEl = document.getElementById("detailReviewList");
  const heroBox = document.getElementById("detailReviewBoxHero");
  if (!summaryEl || !listEl) return;

  try {
    const data = await apiFetch(`/api/store/products/${productId}/reviews`);
    const reviews = data.reviews || [];
    summaryEl.innerHTML =
      data.review_count > 0
        ? `<strong style="color:#b45309;">⭐ ${data.avg_rating}/5</strong> (${data.review_count} lượt đánh giá)`
        : "Chưa có đánh giá nào — hãy là người đầu tiên!";

    if (heroBox) {
      if (data.review_count > 0) {
        heroBox.style.display = "flex";
        const scoreEl = document.getElementById("detailReviewScoreBig");
        const starsEl = document.getElementById("detailReviewStarsBig");
        const countEl = document.getElementById("detailReviewCountLabel");
        if (scoreEl) scoreEl.textContent = Number(data.avg_rating).toFixed(1);
        if (starsEl) starsEl.textContent = renderStarsText(data.avg_rating);
        if (countEl) countEl.textContent = `Dựa trên ${data.review_count} đánh giá thực tế`;
      } else {
        heroBox.style.display = "none";
      }
    }

    if (!reviews.length) {
      listEl.innerHTML = `<div class="empty-state-inline"><span>✨</span><span>Chưa có nhận xét nào cho mẫu áo dài này — hãy là người đầu tiên!</span></div>`;
      return;
    }

    listEl.innerHTML = reviews
      .map(
        (r) => `
        <div class="review-item">
          <div class="review-item-top">
            <strong>${escapeHtml(r.ten_khach)}</strong>
            <span class="review-stars">${renderStarsText(r.so_sao)}</span>
          </div>
          ${r.binh_luan ? `<div style="color:var(--text);margin-bottom:3px;">${escapeHtml(r.binh_luan)}</div>` : ""}
          <div style="font-size:11px;color:var(--muted);">${escapeHtml(r.ngay_tao)}</div>
        </div>`
      )
      .join("");
  } catch (err) {
    summaryEl.textContent = "Không tải được đánh giá.";
  }
}

async function submitProductReview(event, productId) {
  event.preventDefault();
  const nameEl = document.getElementById("rvName");
  const commentEl = document.getElementById("rvComment");
  const ten_khach = nameEl.value.trim();
  const binh_luan = commentEl.value.trim();
  if (!ten_khach) {
    showToast("Vui lòng nhập tên của bạn.", "error");
    return;
  }

  try {
    const data = await apiFetch(`/api/store/products/${productId}/reviews`, {
      method: "POST",
      body: JSON.stringify({
        ten_khach,
        so_sao: selectedReviewStars,
        binh_luan,
      }),
    });
    nameEl.value = "";
    commentEl.value = "";
    setReviewStars(5);
    showToast(data.message || "Đã gửi đánh giá!");
    await loadProductReviews(productId);
    const target = storeProducts.find((x) => x.id === productId);
    if (target) {
      target.avg_rating = data.avg_rating;
      target.review_count = data.review_count;
      renderStoreGrid();
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function closeProductDetail() {
  activeDetailProductId = null;
  document.getElementById("productDetailModal").classList.remove("open");
}

function renderHeroVoucherStrip() {
  const voucherStrip = document.getElementById("voucherStrip");
  if (!voucherStrip) return;
  voucherStrip.innerHTML = (activeStoreVouchers || [])
    .map(
      (v) =>
        `<button type="button" class="voucher-chip" onclick="pickVoucher('${escapeHtml(v.code)}')">🏷️ <strong>${escapeHtml(v.code)}</strong> — ${escapeHtml(v.label)}</button>`
    )
    .join("");
}

function pickVoucher(code) {
  const input = document.getElementById("voucherInput");
  if (input) input.value = code;
  if (cart.length > 0) {
    openCheckoutModal().then(() => applyVoucher());
  } else {
    showToast(`Đã chọn mã ${code}. Hãy thêm áo dài vào giỏ hàng để áp dụng!`);
  }
}

// ==================== SHOPPING CART & CHECKOUT (TV2) ====================
function normalizeVnPhone(raw) {
  let cleaned = String(raw || "").replace(/[\s.\-()]+/g, "");
  if (cleaned.startsWith("+84") && cleaned.length === 12) {
    cleaned = "0" + cleaned.slice(3);
  } else if (cleaned.startsWith("84") && cleaned.length === 11) {
    cleaned = "0" + cleaned.slice(2);
  }
  return cleaned;
}

function validateCheckoutPhoneInline() {
  const input = document.getElementById("coPhone");
  const errEl = document.getElementById("coPhoneError");
  if (!input || !errEl) return true;
  const raw = input.value.trim();
  if (!raw) {
    errEl.textContent = "";
    input.classList.remove("input-invalid");
    return false;
  }
  const normalized = normalizeVnPhone(raw);
  const ok = VN_PHONE_REGEX.test(normalized);
  errEl.textContent = ok ? "" : "SĐT VN gồm 10 số, bắt đầu bằng 03, 05, 07, 08 hoặc 09.";
  input.classList.toggle("input-invalid", !ok);
  return ok;
}

function validateCheckoutEmailInline() {
  const input = document.getElementById("coEmail");
  const errEl = document.getElementById("coEmailError");
  if (!input || !errEl) return true;
  const raw = input.value.trim();
  if (!raw) {
    errEl.textContent = "";
    input.classList.remove("input-invalid");
    return true;
  }
  const ok = EMAIL_REGEX.test(raw);
  errEl.textContent = ok ? "" : "Email không đúng định dạng (VD: ten@gmail.com).";
  input.classList.toggle("input-invalid", !ok);
  return ok;
}

function getShippingFee(subtotal) {
  if (subtotal <= 0 || subtotal >= freeShippingThreshold) return 0;
  return shippingFeeAmount;
}

function buildVietQrUrl(amount, content) {
  const amt = Math.max(0, Math.round(Number(amount) || 0));
  const bankId = encodeURIComponent(bankTransferConfig.bank_id || "VCB");
  const accNo = encodeURIComponent(bankTransferConfig.account_no || "1028688999");
  const accName = encodeURIComponent(bankTransferConfig.account_name || "TIEM AO DAI DI SAN");
  const addInfo = encodeURIComponent(content || "TT DON HANG AO DAI");
  return `https://img.vietqr.io/image/${bankId}-${accNo}-compact2.png?amount=${amt}&addInfo=${addInfo}&accountName=${accName}`;
}

async function copyTextValue(text, label = "nội dung", btnEl = null) {
  const clean = String(text || "").trim();
  if (!clean) return;
  let copied = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(clean);
      copied = true;
    }
  } catch {
    copied = false;
  }
  if (!copied) {
    try {
      const ta = document.createElement("textarea");
      ta.value = clean;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      copied = document.execCommand("copy");
      document.body.removeChild(ta);
    } catch {
      copied = false;
    }
  }
  if (copied) {
    showToast(`Đã sao chép ${label}: ${clean}`);
    if (btnEl && btnEl.classList) {
      const prevHtml = btnEl.dataset.origLabel || btnEl.innerHTML;
      btnEl.dataset.origLabel = prevHtml;
      btnEl.classList.add("copied");
      btnEl.textContent = "✓ Đã sao chép";
      clearTimeout(btnEl._copyTimer);
      btnEl._copyTimer = setTimeout(() => {
        btnEl.classList.remove("copied");
        btnEl.innerHTML = btnEl.dataset.origLabel || prevHtml;
      }, 1800);
    }
  } else {
    showToast(`Vui lòng sao chép thủ công: ${clean}`);
  }
}

function loadSavedCustomerInfo() {
  try {
    const saved = JSON.parse(localStorage.getItem(CUSTOMER_INFO_STORAGE_KEY) || "null");
    const clearBtn = document.getElementById("btnClearSavedCustomer");
    if (!saved || typeof saved !== "object") {
      if (clearBtn) clearBtn.style.display = "none";
      return;
    }
    const setIfEmpty = (id, val) => {
      const el = document.getElementById(id);
      if (el && val && !el.value) el.value = val;
    };
    setIfEmpty("coName", saved.ho_ten);
    setIfEmpty("coPhone", saved.so_dien_thoai);
    setIfEmpty("coEmail", saved.email);
    setIfEmpty("coAddress", saved.dia_chi_giao);
    if (saved.phuong_thuc_tt) {
      const payEl = document.getElementById("coPayment");
      if (payEl) payEl.value = saved.phuong_thuc_tt;
    }
    if (clearBtn) clearBtn.style.display = "inline-block";
    onPaymentMethodChange();
  } catch {
    // Bỏ qua nếu localStorage lỗi
  }
}

function saveCustomerInfo(info) {
  try {
    localStorage.setItem(
      CUSTOMER_INFO_STORAGE_KEY,
      JSON.stringify({
        ho_ten: info.ho_ten || "",
        so_dien_thoai: info.so_dien_thoai || "",
        email: info.email || "",
        dia_chi_giao: info.dia_chi_giao || "",
        phuong_thuc_tt: info.phuong_thuc_tt || "Thanh toán khi nhận hàng (COD)",
      })
    );
    const clearBtn = document.getElementById("btnClearSavedCustomer");
    if (clearBtn) clearBtn.style.display = "inline-block";
  } catch {
    // Bỏ qua
  }
}

function clearSavedCustomerInfo() {
  localStorage.removeItem(CUSTOMER_INFO_STORAGE_KEY);
  document.getElementById("checkoutForm").reset();
  document.getElementById("coPhoneError").textContent = "";
  document.getElementById("coEmailError").textContent = "";
  document.getElementById("giftCardField").style.display = "none";
  const clearBtn = document.getElementById("btnClearSavedCustomer");
  if (clearBtn) clearBtn.style.display = "none";
  onPaymentMethodChange();
  showToast("Đã xóa thông tin khách hàng đã lưu.");
}

function getRecentOrders() {
  try {
    const rows = JSON.parse(localStorage.getItem(RECENT_ORDERS_STORAGE_KEY) || "[]");
    return Array.isArray(rows) ? rows : [];
  } catch {
    return [];
  }
}

function saveRecentOrder(order) {
  if (!order || !order.ma_don_hang) return;
  const list = getRecentOrders().filter((x) => x.ma_don_hang !== order.ma_don_hang);
  list.unshift({
    ma_don_hang: order.ma_don_hang,
    thanh_toan: order.thanh_toan,
    ngay_dat: order.ngay_dat,
    phuong_thuc_tt: order.phuong_thuc_tt,
  });
  try {
    localStorage.setItem(RECENT_ORDERS_STORAGE_KEY, JSON.stringify(list.slice(0, 50)));
  } catch {
    // Bỏ qua nếu localStorage đầy
  }
  renderRecentOrders();
}

function renderRecentOrders() {
  const box = document.getElementById("cartRecentOrders");
  if (!box) return;
  const rows = getRecentOrders();
  if (!rows.length) {
    box.style.display = "none";
    return;
  }
  box.style.display = "block";
  box.innerHTML = `
    <div class="recent-orders-head">
      <strong>🕘 Đơn hàng bạn vừa đặt gần đây</strong>
      <button type="button" class="link-btn" onclick="clearRecentOrders()">Xóa lịch sử</button>
    </div>
    <div class="recent-orders-list">
      ${rows
        .map(
          (o) => `
          <div class="recent-order-row">
            <div>
              <strong style="color:var(--crimson);">${escapeHtml(o.ma_don_hang)}</strong>
              <div style="font-size:11px;color:var(--muted);">${escapeHtml(o.ngay_dat || "")} • ${fmtMoney(o.thanh_toan)}</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" onclick="quickTrackOrder('${escapeHtml(o.ma_don_hang)}')">🔍 Xem</button>
          </div>
        `
        )
        .join("")}
    </div>
  `;
}

function clearRecentOrders() {
  localStorage.removeItem(RECENT_ORDERS_STORAGE_KEY);
  renderRecentOrders();
}

function quickTrackOrder(code) {
  closeCart();
  switchView("track");
  document.getElementById("trackInput").value = code;
  document.getElementById("trackForm").requestSubmit();
}

function toggleGiftWrapBox() {
  const checked = document.getElementById("coGiftWrap").checked;
  document.getElementById("giftCardField").style.display = checked ? "block" : "none";
  const giftSummaryRow = document.getElementById("coGiftSummaryRow");
  if (giftSummaryRow) giftSummaryRow.style.display = checked ? "flex" : "none";
  updateGiftCharCount();
}

function updateGiftCharCount() {
  const txt = document.getElementById("coGiftMessage");
  const counter = document.getElementById("giftCharCount");
  if (txt && counter) counter.textContent = String(txt.value.length);
}

function getCartTotalQty() {
  return cart.reduce((sum, item) => sum + (item.out_of_stock || item.unavailable ? 0 : item.so_luong), 0);
}

function getCartPricing() {
  const subtotal = getCartSubtotal();
  const discount = Math.min(appliedVoucher.discount || 0, subtotal);
  const taxable = Math.max(0, subtotal - discount);
  const shippingFee = getShippingFee(subtotal);
  const vatAmount = taxable > 0 ? Math.round((taxable * vatRatePercent) / 100) : 0;
  const grandTotal = taxable + shippingFee + vatAmount;
  const totalQty = getCartTotalQty();
  const autoGiftBonus = totalQty >= freeGiftQtyThreshold;
  return { subtotal, discount, taxable, shippingFee, vatAmount, grandTotal, totalQty, autoGiftBonus };
}

function copyCheckoutTransferAmount() {
  const { grandTotal } = getCartPricing();
  copyTextValue(String(Math.round(grandTotal)), "số tiền chuyển khoản");
}

function onPaymentMethodChange() {
  const select = document.getElementById("coPayment");
  const box = document.getElementById("bankTransferBox");
  if (!select || !box) return;
  const isBank = select.value === "Chuyển khoản ngân hàng";
  box.style.display = isBank ? "block" : "none";
  if (isBank) {
    updateBankTransferPreview();
  }
}

function updateBankTransferPreview() {
  const box = document.getElementById("bankTransferBox");
  if (!box || box.style.display === "none") return;
  const { grandTotal } = getCartPricing();
  const phone = normalizeVnPhone(document.getElementById("coPhone")?.value || "");
  const content = phone ? `TT AO DAI ${phone}` : "TT DON HANG AO DAI";

  document.getElementById("btBankName").textContent = bankTransferConfig.bank_name || "Vietcombank";
  document.getElementById("btAccountNo").textContent = bankTransferConfig.account_no || "1028688999";
  document.getElementById("btAccountName").textContent = bankTransferConfig.account_name || "TIEM AO DAI DI SAN";
  document.getElementById("btAmount").textContent = fmtMoney(grandTotal);
  document.getElementById("btContent").textContent = content;
  document.getElementById("btQrImg").src = buildVietQrUrl(grandTotal, content);
}

function loadCart() {
  try {
    cart = JSON.parse(localStorage.getItem(CART_STORAGE_KEY) || "[]");
    if (!Array.isArray(cart)) cart = [];
  } catch {
    cart = [];
  }
  updateCartBadge();
}

function saveCart() {
  try {
    const compactCart = cart.map((item) => ({
      ...item,
      image_url:
        item.image_url && item.image_url.length <= 1000 && !item.image_url.startsWith("data:")
          ? item.image_url
          : "",
    }));
    localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(compactCart));
  } catch {
    // Tránh vỡ luồng thêm vào giỏ / mở giỏ hàng nếu trình duyệt chặn hoặc đầy localStorage
  }
  updateCartBadge();
}

function updateCartBadge() {
  const totalCount = cart.reduce((sum, item) => sum + (item.out_of_stock ? 0 : item.so_luong), 0);
  document.getElementById("cartBadge").textContent = totalCount;
}

function getCartProductTotalQty(productId) {
  return cart
    .filter((item) => item.product_id === productId)
    .reduce((sum, item) => sum + item.so_luong, 0);
}

function addToCart(productId, openImmediately = false) {
  const prod =
    storeProducts.find((p) => p.id === productId) ||
    featuredProducts.find((p) => p.id === productId) ||
    recentlyViewed.find((p) => p.id === productId);
  if (!prod || prod.so_luong_ton <= 0) {
    showToast("Sản phẩm đã hết hàng.", "error");
    return;
  }

  const chosenSize = getSelectedSize(prod);
  const customMeasureText = chosenSize === "May đo" ? formatCustomMeasureSummary(prod.id) : "";
  const currentProductTotal = getCartProductTotalQty(productId);
  if (currentProductTotal >= prod.so_luong_ton) {
    showToast(`Bạn đã chọn tối đa số lượng tồn kho (${prod.so_luong_ton}) của mẫu này.`, "error");
    return;
  }

  const existing = cart.find(
    (item) => item.product_id === productId && item.kich_co === chosenSize
  );
  if (existing) {
    existing.so_luong += 1;
    existing.max_stock = prod.so_luong_ton;
    existing.gia_ban = prod.gia_ban;
    if (customMeasureText) existing.so_do_rieng = customMeasureText;
    existing.image_url = prod.image_url || existing.image_url || "";
    existing.mau_hex = prod.mau_hex || existing.mau_hex || "#8b1e24";
    existing.out_of_stock = false;
    existing.unavailable = false;
    existing.warning = "";
  } else {
    cart.push({
      product_id: prod.id,
      ma_sp: prod.ma_sp,
      ten_sp: prod.ten_sp,
      kich_co: chosenSize,
      so_do_rieng: customMeasureText,
      mau_sac: prod.mau_sac,
      mau_hex: prod.mau_hex || "#8b1e24",
      image_url: prod.image_url || "",
      gia_ban: prod.gia_ban,
      so_luong: 1,
      max_stock: prod.so_luong_ton,
      out_of_stock: false,
      unavailable: false,
      warning: "",
    });
  }

  saveCart();
  if (openImmediately) {
    openCart();
  } else {
    showToast(`Đã thêm "${prod.ten_sp}" (Size ${chosenSize}) vào giỏ hàng!`);
  }
}

async function refreshActiveStoreVouchers() {
  try {
    const data = await apiFetch("/api/store/vouchers");
    activeStoreVouchers = data.vouchers || [];
    if (typeof data.shipping_fee === "number") shippingFeeAmount = data.shipping_fee;
    if (typeof data.free_shipping_threshold === "number") freeShippingThreshold = data.free_shipping_threshold;
    if (typeof data.vat_rate === "number") vatRatePercent = data.vat_rate;
    if (typeof data.free_gift_qty_threshold === "number") freeGiftQtyThreshold = data.free_gift_qty_threshold;
    if (data.bank_info) bankTransferConfig = { ...bankTransferConfig, ...data.bank_info };
    renderHeroVoucherStrip();
    renderCartVoucherList();
  } catch {
    // Giữ danh sách voucher đang có
  }
}

async function syncCartWithServer() {
  if (!cart.length) {
    cartSyncWarnings = [];
    renderCartSyncAlert();
    return;
  }
  try {
    const data = await apiFetch("/api/store/cart/sync", {
      method: "POST",
      body: JSON.stringify({
        items: cart.map((i) => ({
          product_id: i.product_id,
          kich_co: i.kich_co,
          so_luong: i.so_luong,
          gia_ban: i.gia_ban,
        })),
      }),
    });
    const prevCart = cart.slice();
    cart = (data.items || []).map((item) => {
      const old = prevCart.find(
        (p) =>
          p.product_id === item.product_id &&
          String(p.kich_co || "").toUpperCase() === String(item.kich_co || "").toUpperCase()
      );
      return old && old.so_do_rieng ? { ...item, so_do_rieng: old.so_do_rieng } : item;
    });
    cartSyncWarnings = data.warnings || [];
    if (typeof data.shipping_fee === "number") shippingFeeAmount = data.shipping_fee;
    if (typeof data.free_shipping_threshold === "number") freeShippingThreshold = data.free_shipping_threshold;
    if (typeof data.vat_rate === "number") vatRatePercent = data.vat_rate;
    if (typeof data.free_gift_qty_threshold === "number") freeGiftQtyThreshold = data.free_gift_qty_threshold;
    if (data.bank_info) bankTransferConfig = { ...bankTransferConfig, ...data.bank_info };
    saveCart();
    renderCart();
    renderCheckoutModalSummary();
    if (appliedVoucher.code) {
      await applyVoucher(true);
    }
    if (cartSyncWarnings.length > 0) {
      showToast("Giỏ hàng vừa được cập nhật theo giá & tồn kho mới nhất.", "error");
    }
  } catch {
    // Không chặn mở giỏ nếu lỗi mạng tạm thời
  }
}

function renderCartSyncAlert() {
  const el = document.getElementById("cartSyncAlert");
  if (!el) return;
  if (!cartSyncWarnings.length) {
    el.style.display = "none";
    el.innerHTML = "";
    return;
  }
  el.style.display = "block";
  el.innerHTML = `
    <strong>⚠️ Lưu ý cập nhật giá & tồn kho mới nhất:</strong>
    <ul>${cartSyncWarnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>
  `;
}

async function openCart(skipVoucherReset = false) {
  if (!skipVoucherReset && !appliedVoucher.code) {
    const msgEl = document.getElementById("voucherMsg");
    if (msgEl) msgEl.textContent = "";
  }
  renderCart();
  renderRecentOrders();
  document.getElementById("cartDrawer").classList.add("open");
  document.body.classList.add("drawer-open");

  await Promise.all([refreshActiveStoreVouchers(), syncCartWithServer()]);
}

function closeCart() {
  document.getElementById("cartDrawer").classList.remove("open");
  document.body.classList.remove("drawer-open");
}

async function openCheckoutModal() {
  if (!cart.length) {
    showToast("Giỏ hàng đang trống.", "error");
    return;
  }
  const invalidItems = cart.filter((i) => i.out_of_stock || i.unavailable);
  if (invalidItems.length > 0) {
    showToast("Vui lòng xóa các sản phẩm đã hết hàng / ngừng kinh doanh trước khi thanh toán.", "error");
    return;
  }

  closeCart();
  document.getElementById("checkoutTwoColGrid").style.display = "grid";
  document.getElementById("checkoutSuccessBox").style.display = "none";
  document.getElementById("checkoutConfirmStep").style.display = "none";
  document.getElementById("checkoutFormWrapper").style.display = "block";

  loadSavedCustomerInfo();
  const hasSaved = Boolean(localStorage.getItem(CUSTOMER_INFO_STORAGE_KEY));
  const savedBadge = document.getElementById("savedCustomerBadge");
  if (savedBadge) savedBadge.style.display = hasSaved ? "inline-flex" : "none";

  renderCheckoutModalSummary();
  document.getElementById("checkoutModal").classList.add("open");
  document.body.classList.add("drawer-open");
  await refreshActiveStoreVouchers();
  renderCheckoutModalSummary();
}

function closeCheckoutModal() {
  document.getElementById("checkoutModal").classList.remove("open");
  document.body.classList.remove("drawer-open");
}

function changeCartItemSize(productId, oldSize, newSize) {
  const cleanNew = String(newSize || "").trim().toUpperCase();
  if (!cleanNew || cleanNew === oldSize) return;
  const idx = cart.findIndex((i) => i.product_id === productId && i.kich_co === oldSize);
  if (idx === -1) return;

  const duplicateIdx = cart.findIndex((i) => i.product_id === productId && i.kich_co === cleanNew);
  if (duplicateIdx !== -1 && duplicateIdx !== idx) {
    cart[duplicateIdx].so_luong += cart[idx].so_luong;
    cart.splice(idx, 1);
  } else {
    cart[idx].kich_co = cleanNew;
  }

  saveCart();
  renderCart();
  renderCheckoutModalSummary();
  showToast(`Đã đổi kích cỡ sang Size ${cleanNew}.`);
}

function clearCart() {
  if (!cart.length) return;
  if (!confirm("Bạn có chắc muốn xóa toàn bộ sản phẩm trong giỏ hàng?")) return;
  cart = [];
  cartSyncWarnings = [];
  appliedVoucher = { code: "", discount: 0 };
  pendingCheckoutPayload = null;
  document.getElementById("voucherInput").value = "";
  document.getElementById("voucherMsg").textContent = "";
  document.getElementById("checkoutConfirmStep").style.display = "none";
  document.getElementById("checkoutFormWrapper").style.display = "block";
  saveCart();
  renderCart();
  showToast("Đã xóa toàn bộ giỏ hàng.");
}

function changeCartQty(productId, kichCo, delta) {
  const idx = cart.findIndex((i) => i.product_id === productId && i.kich_co === kichCo);
  if (idx === -1) return;
  const item = cart[idx];
  const nextQty = item.so_luong + delta;

  if (nextQty <= 0) {
    cart.splice(idx, 1);
  } else {
    const liveProd = storeProducts.find((p) => p.id === productId);
    const maxStock = liveProd ? liveProd.so_luong_ton : item.max_stock || 99;
    if (maxStock <= 0) {
      showToast("Sản phẩm này đã hết hàng, vui lòng xóa khỏi giỏ.", "error");
      return;
    }
    const totalOtherSizes = getCartProductTotalQty(productId) - item.so_luong;
    if (totalOtherSizes + nextQty > maxStock) {
      showToast(`Chỉ còn ${maxStock} sản phẩm trong kho.`, "error");
      return;
    }
    item.so_luong = nextQty;
    item.warning = "";
    item.stock_adjusted = false;
  }

  appliedVoucher = { code: "", discount: 0 };
  document.getElementById("voucherMsg").textContent = "";
  document.getElementById("checkoutConfirmStep").style.display = "none";
  document.getElementById("checkoutFormWrapper").style.display = "block";
  saveCart();
  renderCart();
}

function removeCartItem(productId, kichCo) {
  cart = cart.filter((i) => !(i.product_id === productId && i.kich_co === kichCo));
  if (!cart.length) cartSyncWarnings = [];
  appliedVoucher = { code: "", discount: 0 };
  document.getElementById("voucherMsg").textContent = "";
  document.getElementById("checkoutConfirmStep").style.display = "none";
  document.getElementById("checkoutFormWrapper").style.display = "block";
  saveCart();
  renderCart();
}

function getCartSubtotal() {
  return cart.reduce((sum, item) => sum + (item.out_of_stock || item.unavailable ? 0 : item.gia_ban * item.so_luong), 0);
}

function renderCartVoucherList() {
  const container = document.getElementById("cartVoucherList");
  if (!container) return;
  if (!activeStoreVouchers.length) {
    container.innerHTML = "";
    return;
  }
  const subtotal = getCartSubtotal();
  container.innerHTML = `
    <div class="cart-voucher-title">🎟️ Mã ưu đãi đang hoạt động (chọn nhanh 1 chạm):</div>
    <div class="cart-voucher-items">
      ${activeStoreVouchers
        .map((v) => {
          const minOrder = Number(v.min_order || 0);
          const eligible = subtotal >= minOrder;
          const isSelected = appliedVoucher.code === v.code;
          const metaParts = [];
          if (v.remaining_uses !== null && v.remaining_uses !== undefined) {
            metaParts.push(`Còn ${v.remaining_uses} lượt`);
          }
          if (v.expires_date) {
            metaParts.push(`HSD: ${v.expires_date}`);
          }
          return `
            <button
              type="button"
              class="cart-voucher-card ${isSelected ? "selected" : ""} ${!eligible ? "ineligible" : ""}"
              onclick="selectVoucherFromCart('${escapeHtml(v.code)}')"
            >
              <div class="cart-voucher-code">
                <span>${escapeHtml(v.code)}</span>
                <span class="cart-voucher-action">${isSelected ? "✓ Đang dùng" : eligible ? "Dùng ngay" : "Chưa đủ đk"}</span>
              </div>
              <div class="cart-voucher-desc">${escapeHtml(v.label)}</div>
              ${metaParts.length ? `<div class="cart-voucher-meta">${escapeHtml(metaParts.join(" • "))}</div>` : ""}
            </button>
          `;
        })
        .join("")}
    </div>
  `;
}

function selectVoucherFromCart(code) {
  if (appliedVoucher.code === code) {
    appliedVoucher = { code: "", discount: 0 };
    const input = document.getElementById("voucherInput");
    const msg = document.getElementById("voucherMsg");
    if (input) input.value = "";
    if (msg) msg.textContent = "";
    renderCart();
    renderCheckoutModalSummary();
    return;
  }
  const input = document.getElementById("voucherInput");
  if (input) input.value = code;
  applyVoucher();
}

function _getItemThumbHtml(item) {
  const liveProd = storeProducts.find((p) => p.id === item.product_id);
  const imgUrl = item.image_url || liveProd?.image_url || "";
  const hex = escapeHtml(item.mau_hex || liveProd?.mau_hex || "#8b1e24");
  if (imgUrl) {
    return `<div class="cart-thumb" style="background:linear-gradient(135deg, ${hex}, #2b1817);"><img src="${escapeHtml(imgUrl)}" alt="${escapeHtml(item.ten_sp)}" onerror="this.style.display='none'" /></div>`;
  }
  return `<div class="cart-thumb" style="background:linear-gradient(135deg, ${hex}, #2b1817);"><span>${escapeHtml(item.ma_sp)}</span></div>`;
}

function renderCart() {
  const listEl = document.getElementById("cartItemsList");
  const checkoutArea = document.getElementById("cartCheckoutArea");
  const clearBtn = document.getElementById("clearCartBtn");
  const shipWrap = document.getElementById("freeShipProgressWrap");

  renderCartSyncAlert();
  renderRecentOrders();

  if (clearBtn) {
    clearBtn.style.display = cart.length > 0 ? "inline-flex" : "none";
  }

  if (!cart.length) {
    listEl.innerHTML = renderEmptyState({
      icon: "🛍️",
      title: "Giỏ hàng của bạn đang trống",
      description: "Hãy chọn cho mình một mẫu áo dài ưng ý để bắt đầu đặt hàng nhé!",
      actionLabel: "Tiếp tục xem áo dài",
      actionOnClick: "closeCart()",
      compact: true,
    });
    checkoutArea.style.display = "none";
    if (shipWrap) shipWrap.style.display = "none";
    return;
  }

  checkoutArea.style.display = "block";
  if (shipWrap) shipWrap.style.display = "block";

  listEl.innerHTML = cart
    .map((item) => {
      const hasIssue = Boolean(item.out_of_stock || item.unavailable);
      const priceNote = item.price_changed
        ? `<div class="cart-item-warn">💲 Giá mới: ${fmtMoney(item.gia_ban)} (cũ: ${fmtMoney(item.old_price)})</div>`
        : "";
      const stockNote = item.warning
        ? `<div class="cart-item-warn ${hasIssue ? "danger" : ""}">⚠️ ${escapeHtml(item.warning)}</div>`
        : "";
      const sizeOpts = Array.from(new Set([...CART_SIZE_OPTIONS, item.kich_co || "M"]));
      return `
        <div class="cart-item cart-item-v2 ${hasIssue ? "cart-item-issue" : ""}">
          ${_getItemThumbHtml(item)}
          <div class="cart-item-main">
            <div class="cart-item-title">${escapeHtml(item.ten_sp)}</div>
            <div class="cart-item-sub">${escapeHtml(item.ma_sp)} • ${escapeHtml(item.mau_sac)}</div>
            ${item.so_do_rieng ? `<div style="font-size:11.5px;color:var(--crimson);margin-top:2px;">✂️ ${escapeHtml(item.so_do_rieng)}</div>` : ""}
            <div class="cart-item-controls-inline">
              <label class="cart-size-select-wrap">
                <span>Size:</span>
                <select class="cart-size-select" ${hasIssue ? "disabled" : ""} onchange="changeCartItemSize(${item.product_id}, '${escapeHtml(item.kich_co)}', this.value)">
                  ${sizeOpts
                    .map(
                      (sz) =>
                        `<option value="${escapeHtml(sz)}" ${sz === item.kich_co ? "selected" : ""}>${escapeHtml(sz)}</option>`
                    )
                    .join("")}
                </select>
              </label>
              <div class="qty-box">
                <button type="button" class="qty-btn" ${hasIssue ? "disabled" : ""} onclick="changeCartQty(${item.product_id}, '${escapeHtml(item.kich_co)}', -1)">−</button>
                <strong style="min-width:22px;text-align:center;">${item.so_luong}</strong>
                <button type="button" class="qty-btn" ${hasIssue ? "disabled" : ""} onclick="changeCartQty(${item.product_id}, '${escapeHtml(item.kich_co)}', 1)">+</button>
              </div>
            </div>
            <div class="cart-item-price-bar">
              <div class="cart-item-price">${fmtMoney(item.gia_ban * item.so_luong)}</div>
              <button type="button" class="link-btn" style="font-size:11px;" onclick="removeCartItem(${item.product_id}, '${escapeHtml(item.kich_co)}')">Xóa</button>
            </div>
            ${priceNote}
            ${stockNote}
          </div>
        </div>
      `;
    })
    .join("");

  const { subtotal, discount, shippingFee, vatAmount, grandTotal, totalQty, autoGiftBonus } = getCartPricing();

  document.getElementById("cartSubtotal").textContent = fmtMoney(subtotal);
  const shipEl = document.getElementById("cartShippingFee");
  if (shipEl) {
    shipEl.textContent = shippingFee === 0 ? "Miễn phí" : fmtMoney(shippingFee);
    shipEl.style.color = shippingFee === 0 ? "var(--success)" : "var(--text)";
  }
  document.getElementById("cartDiscount").textContent = discount > 0 ? `- ${fmtMoney(discount)}` : "0 đ";
  const vatEl = document.getElementById("cartVatAmount");
  if (vatEl) vatEl.textContent = fmtMoney(vatAmount);
  document.getElementById("cartTotal").textContent = fmtMoney(grandTotal);

  const shipNotice = document.getElementById("freeShipNotice");
  const shipBar = document.getElementById("freeShipProgressBar");
  const pct = Math.min(100, Math.round((subtotal / Math.max(1, freeShippingThreshold)) * 100));
  if (shipBar) {
    shipBar.style.width = `${pct}%`;
    shipBar.classList.toggle("achieved", subtotal >= freeShippingThreshold);
  }
  if (shipNotice) {
    if (subtotal >= freeShippingThreshold) {
      shipNotice.className = "freeship-progress-text achieved";
      shipNotice.innerHTML = "🎉 <strong>Chúc mừng!</strong> Đơn hàng của bạn đã được <strong>Miễn phí vận chuyển</strong>.";
    } else {
      const remain = Math.max(0, freeShippingThreshold - subtotal);
      shipNotice.className = "freeship-progress-text";
      shipNotice.innerHTML = `🚚 Mua thêm <strong>${fmtMoney(remain)}</strong> để được <strong>Miễn phí vận chuyển</strong> (${pct}%)`;
    }
  }

  const giftBanner = document.getElementById("giftBonusBanner");
  if (giftBanner) {
    giftBanner.style.display = "block";
    if (autoGiftBonus) {
      giftBanner.className = "gift-bonus-mini achieved";
      giftBanner.innerHTML = `🎁 Đủ <strong>${totalQty} áo dài</strong> — Tặng kèm <strong>Hộp quà cao cấp &amp; Thiệp chúc mừng</strong> miễn phí!`;
    } else {
      const needMore = Math.max(0, freeGiftQtyThreshold - totalQty);
      giftBanner.className = "gift-bonus-mini";
      giftBanner.innerHTML = `🎁 Mua thêm <strong>${needMore} áo dài</strong> nữa để nhận <strong>Hộp quà + Thiệp chúc miễn phí</strong> (từ ${freeGiftQtyThreshold} áo dài).`;
    }
  }

  renderCartVoucherList();
  renderCheckoutModalSummary();
  updateBankTransferPreview();
}

function renderCheckoutModalSummary() {
  const previewEl = document.getElementById("checkoutItemsPreview");
  if (!previewEl) return;
  const { subtotal, discount, shippingFee, vatAmount, grandTotal, totalQty, autoGiftBonus } = getCartPricing();

  previewEl.innerHTML = cart
    .map(
      (item) => `
      <div class="co-mini-item">
        ${_getItemThumbHtml(item)}
        <div class="co-mini-info">
          <div class="co-mini-title">${escapeHtml(item.ten_sp)}</div>
          <div class="co-mini-sub">Size ${escapeHtml(item.kich_co)} • ${escapeHtml(item.mau_sac)} • SL: <strong>${item.so_luong}</strong></div>
        </div>
        <strong class="co-mini-price">${fmtMoney(item.gia_ban * item.so_luong)}</strong>
      </div>
    `
    )
    .join("");

  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  };
  setTxt("coItemCount", String(totalQty));
  setTxt("coSubtotal", fmtMoney(subtotal));
  setTxt("coDiscount", discount > 0 ? `- ${fmtMoney(discount)}` : "0 đ");
  const coShip = document.getElementById("coShippingFee");
  if (coShip) {
    coShip.textContent = shippingFee === 0 ? "Miễn phí" : fmtMoney(shippingFee);
    coShip.style.color = shippingFee === 0 ? "var(--success)" : "var(--text)";
  }
  setTxt("coVatAmount", fmtMoney(vatAmount));
  setTxt("coGrandTotal", fmtMoney(grandTotal));

  // Tự động kích hoạt & thông báo ưu đãi hộp quà từ 5 áo dài
  const giftCb = document.getElementById("coGiftWrap");
  const giftNote = document.getElementById("giftAutoTierNote");
  const giftSummaryRow = document.getElementById("coGiftSummaryRow");
  if (giftNote) {
    if (autoGiftBonus) {
      giftNote.className = "gift-tier-note achieved";
      giftNote.innerHTML = `✨ Đơn của bạn có <strong>${totalQty} áo dài</strong> — Hệ thống tự động <strong>tặng kèm Hộp quà + Thiệp chúc miễn phí!</strong>`;
      if (giftCb && !giftCb.checked) {
        giftCb.checked = true;
        toggleGiftWrapBox();
      }
    } else {
      const rem = Math.max(0, freeGiftQtyThreshold - totalQty);
      giftNote.className = "gift-tier-note";
      giftNote.innerHTML = `💡 Mua từ <strong>${freeGiftQtyThreshold} áo dài</strong> (còn thiếu ${rem}) được tặng kèm hộp quà cao cấp tự động.`;
    }
  }
  if (giftSummaryRow) {
    giftSummaryRow.style.display = giftCb && giftCb.checked ? "flex" : "none";
  }

  renderCartVoucherList();
  updateBankTransferPreview();
}

async function applyVoucher(silent = false) {
  const code = document.getElementById("voucherInput").value.trim();
  const msgEl = document.getElementById("voucherMsg");
  if (!code) {
    appliedVoucher = { code: "", discount: 0 };
    msgEl.textContent = "";
    renderCart();
    return;
  }

  try {
    const data = await apiFetch("/api/store/voucher", {
      method: "POST",
      body: JSON.stringify({ code, subtotal: getCartSubtotal() }),
    });
    appliedVoucher = { code: data.code, discount: data.discount };
    msgEl.style.color = "var(--success)";
    msgEl.textContent = data.message;
    renderCart();
  } catch (err) {
    appliedVoucher = { code: "", discount: 0 };
    msgEl.style.color = "var(--danger)";
    msgEl.textContent = err.message;
    if (!silent) showToast(err.message, "error");
    renderCart();
  }
}

document.getElementById("checkoutForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!cart.length) return;

  const invalidItems = cart.filter((i) => i.out_of_stock || i.unavailable);
  if (invalidItems.length > 0) {
    showToast("Vui lòng xóa các sản phẩm đã hết hàng / ngừng kinh doanh trước khi đặt hàng.", "error");
    return;
  }

  const hoTen = document.getElementById("coName").value.trim();
  const rawPhone = document.getElementById("coPhone").value.trim();
  const phoneNormalized = normalizeVnPhone(rawPhone);
  const email = document.getElementById("coEmail").value.trim();
  const diaChi = document.getElementById("coAddress").value.trim();
  const phuongThucTt = document.getElementById("coPayment").value;
  const goiQua = document.getElementById("coGiftWrap").checked;
  const loiChucThiep = goiQua ? document.getElementById("coGiftMessage").value.trim() : "";
  const ghiChu = document.getElementById("coNote").value.trim();

  if (!hoTen || !rawPhone || !diaChi) {
    showToast("Vui lòng nhập đầy đủ họ tên, số điện thoại và địa chỉ giao hàng.", "error");
    return;
  }
  if (!validateCheckoutPhoneInline()) {
    showToast("Số điện thoại Việt Nam không hợp lệ (10 số, bắt đầu 03/05/07/08/09).", "error");
    document.getElementById("coPhone").focus();
    return;
  }
  if (!validateCheckoutEmailInline()) {
    showToast("Địa chỉ email không đúng định dạng.", "error");
    document.getElementById("coEmail").focus();
    return;
  }

  // Nếu khách có gõ mã giảm giá nhưng chưa bấm Áp dụng -> kiểm tra luôn
  const typedVoucher = document.getElementById("voucherInput").value.trim().toUpperCase();
  if (typedVoucher && typedVoucher !== appliedVoucher.code) {
    await applyVoucher(true);
    if (!appliedVoucher.code) {
      return;
    }
  }

  const { subtotal, discount, shippingFee, vatAmount, grandTotal } = getCartPricing();

  const customMeasureNotes = cart
    .filter((i) => i.so_do_rieng)
    .map((i) => `[Số đo riêng ${i.ma_sp}: ${i.so_do_rieng}]`)
    .join(" | ");
  const combinedNote = [customMeasureNotes, ghiChu].filter(Boolean).join(" — ");

  pendingCheckoutPayload = {
    ho_ten: hoTen,
    so_dien_thoai: phoneNormalized,
    email,
    dia_chi_giao: diaChi,
    phuong_thuc_tt: phuongThucTt,
    goi_qua: goiQua,
    loi_chuc_thiep: loiChucThiep,
    ghi_chu: combinedNote,
    ma_giam_gia: appliedVoucher.code || "",
    apply_vat: true,
    vat_rate: vatRatePercent,
    items: cart.map((i) => ({ product_id: i.product_id, so_luong: i.so_luong, kich_co: i.kich_co })),
  };

  // Mở bước 2: Xác nhận tóm tắt đơn hàng trước khi gửi
  const summaryEl = document.getElementById("checkoutConfirmSummary");
  summaryEl.innerHTML = `
    <div class="confirm-block">
      <div><strong>Người nhận:</strong> ${escapeHtml(hoTen)} — ${escapeHtml(phoneNormalized)}</div>
      ${email ? `<div><strong>Email:</strong> ${escapeHtml(email)}</div>` : ""}
      <div><strong>Địa chỉ:</strong> ${escapeHtml(diaChi)}</div>
      <div><strong>Thanh toán:</strong> ${escapeHtml(phuongThucTt)}</div>
      ${goiQua ? `<div><strong>🎁 Hộp quà &amp; thiệp:</strong> Có${loiChucThiep ? ` — Lời chúc: "${escapeHtml(loiChucThiep)}"` : ""}</div>` : ""}
      ${ghiChu ? `<div><strong>Ghi chú:</strong> ${escapeHtml(ghiChu)}</div>` : ""}
    </div>
    <div class="confirm-items">
      ${cart
        .map(
          (i) => `
          <div class="confirm-item-row">
            <span>${escapeHtml(i.ten_sp)} (Size ${escapeHtml(i.kich_co)}) × ${i.so_luong}</span>
            <strong>${fmtMoney(i.gia_ban * i.so_luong)}</strong>
          </div>
        `
        )
        .join("")}
    </div>
    <div class="confirm-totals">
      <div><span>Tạm tính:</span><span>${fmtMoney(subtotal)}</span></div>
      ${discount > 0 ? `<div style="color:var(--success);"><span>Giảm giá (${escapeHtml(appliedVoucher.code)}):</span><span>- ${fmtMoney(discount)}</span></div>` : ""}
      <div><span>Phí vận chuyển:</span><span>${shippingFee === 0 ? "Miễn phí" : fmtMoney(shippingFee)}</span></div>
      <div><span>Thuế VAT (${vatRatePercent}%):</span><span>${fmtMoney(vatAmount)}</span></div>
      <div class="confirm-grand"><span>Tổng thanh toán:</span><span>${fmtMoney(grandTotal)}</span></div>
    </div>
  `;

  document.getElementById("checkoutFormWrapper").style.display = "none";
  document.getElementById("checkoutConfirmStep").style.display = "block";
});

function backToCheckoutForm() {
  if (isSubmittingCheckout) return;
  document.getElementById("checkoutConfirmStep").style.display = "none";
  document.getElementById("checkoutFormWrapper").style.display = "block";
}

async function confirmAndSubmitOrder() {
  if (isSubmittingCheckout || !pendingCheckoutPayload || !cart.length) return;
  isSubmittingCheckout = true;

  const btn = document.getElementById("checkoutSubmitBtn");
  const backBtn = document.getElementById("checkoutBackBtn");
  btn.disabled = true;
  if (backBtn) backBtn.disabled = true;
  btn.textContent = "⏳ Đang gửi đơn hàng...";

  try {
    const payload = pendingCheckoutPayload;
    const data = await apiFetch("/api/store/checkout", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    const order = data.order;
    const bankTransfer = data.bank_transfer;
    lastOrderCode = order.ma_don_hang;

    saveCustomerInfo(payload);
    saveRecentOrder(order);

    cart = [];
    cartSyncWarnings = [];
    appliedVoucher = { code: "", discount: 0 };
    pendingCheckoutPayload = null;
    saveCart();

    document.getElementById("voucherInput").value = "";
    document.getElementById("voucherMsg").textContent = "";
    document.getElementById("coGiftWrap").checked = false;
    document.getElementById("coGiftMessage").value = "";
    document.getElementById("giftCardField").style.display = "none";
    document.getElementById("coNote").value = "";

    document.getElementById("cartSyncAlert").style.display = "none";
    document.getElementById("cartItemsList").innerHTML = "";
    document.getElementById("cartCheckoutArea").style.display = "none";
    document.getElementById("checkoutConfirmStep").style.display = "none";
    document.getElementById("checkoutFormWrapper").style.display = "block";
    document.getElementById("clearCartBtn").style.display = "none";
    document.getElementById("checkoutTwoColGrid").style.display = "none";
    document.getElementById("checkoutSuccessBox").style.display = "block";
    document.getElementById("checkoutSuccessText").innerHTML = `
      Mã đơn hàng của bạn là <strong style="color:var(--crimson);">${escapeHtml(lastOrderCode)}</strong>
      <button type="button" class="copy-mini-btn" onclick="copyTextValue('${escapeHtml(lastOrderCode)}', 'mã đơn hàng')">📋 Sao chép mã</button><br/>
      Phí vận chuyển: <strong>${order.phi_ship > 0 ? fmtMoney(order.phi_ship) : "Miễn phí"}</strong> •
      Thuế VAT (${order.vat_rate || vatRatePercent}%): <strong>${fmtMoney(order.thue_vat || 0)}</strong><br/>
      Tổng thanh toán: <strong style="color:var(--crimson);font-size:17px;">${fmtMoney(order.thanh_toan)}</strong><br/>
      ${order.goi_qua ? `<span class="badge badge-ok" style="margin-top:6px;">🎁 ${data.auto_gift_bonus ? "Tặng kèm Hộp quà & Thiệp chúc (từ 5 áo dài)" : "Có Hộp quà & Thiệp chúc mừng"}</span><br/>` : ""}
      Cửa hàng sẽ sớm liên hệ xác nhận và giao hàng cho bạn!
    `;

    const qrBox = document.getElementById("checkoutSuccessQrBox");
    if (order.phuong_thuc_tt === "Chuyển khoản ngân hàng" && bankTransfer) {
      qrBox.style.display = "block";
      qrBox.innerHTML = `
        <div class="bank-transfer-head">
          <strong>🏦 Quét mã VietQR thanh toán đơn ${escapeHtml(order.ma_don_hang)}</strong>
        </div>
        <div class="bank-transfer-grid">
          <div class="bank-transfer-details">
            <div class="bt-line"><span>Ngân hàng:</span> <strong>${escapeHtml(bankTransfer.bank_name)}</strong></div>
            <div class="bt-line">
              <span>Số tài khoản:</span> <strong>${escapeHtml(bankTransfer.account_no)}</strong>
              <button type="button" class="copy-mini-btn" onclick="copyTextValue('${escapeHtml(bankTransfer.account_no)}', 'số tài khoản', this)">📋 Sao chép STK</button>
            </div>
            <div class="bt-line"><span>Chủ TK:</span> <strong>${escapeHtml(bankTransfer.account_name)}</strong></div>
            <div class="bt-line">
              <span>Số tiền CK:</span> <strong style="color:var(--crimson);">${fmtMoney(bankTransfer.amount)}</strong>
              <button type="button" class="copy-mini-btn" onclick="copyTextValue('${Math.round(Number(bankTransfer.amount) || 0)}', 'số tiền chuyển khoản', this)">📋 Sao chép tiền</button>
            </div>
            <div class="bt-line">
              <span>Nội dung CK:</span> <strong>${escapeHtml(bankTransfer.transfer_content)}</strong>
              <button type="button" class="copy-mini-btn" onclick="copyTextValue('${escapeHtml(bankTransfer.transfer_content)}', 'nội dung chuyển khoản', this)">📋 Sao chép ND</button>
            </div>
          </div>
          <div class="bank-qr-wrap">
            <img src="${escapeHtml(bankTransfer.qr_url)}" alt="VietQR ${escapeHtml(order.ma_don_hang)}" />
            <small>Mã QR đã điền sẵn số tiền &amp; mã đơn</small>
          </div>
        </div>
      `;
    } else {
      qrBox.style.display = "none";
      qrBox.innerHTML = "";
    }

    renderRecentOrders();
    showToast("Đặt hàng thành công!");
    loadStoreProducts();
    if (currentUser) {
      refreshAdminData();
    }
  } catch (err) {
    showToast(err.message, "error");
    // Đồng bộ lại tồn kho nếu lỗi do hết hàng giữa chừng
    syncCartWithServer();
  } finally {
    isSubmittingCheckout = false;
    btn.disabled = false;
    if (backBtn) backBtn.disabled = false;
    btn.textContent = "✅ Xác nhận gửi đơn";
  }
}

function goTrackLastOrder() {
  closeCart();
  closeCheckoutModal();
  switchView("track");
  document.getElementById("trackInput").value = lastOrderCode;
  document.getElementById("trackForm").requestSubmit();
}

// ==================== ORDER LOOKUP ====================
const ORDER_PROGRESS_STEPS = [
  "Chờ xác nhận",
  "Đã xác nhận",
  "Đang chuẩn bị hàng",
  "Đang giao hàng",
  "Hoàn thành",
];

let trackedOrdersCache = [];

function renderOrderProgressStepper(status) {
  if (status === "Đã hủy") {
    return `<div class="order-cancelled-banner">❌ Đơn hàng này đã được hủy và hoàn lại tồn kho sản phẩm.</div>`;
  }
  const currentIdx = Math.max(0, ORDER_PROGRESS_STEPS.indexOf(status));
  return `
    <div class="order-stepper" aria-label="Tiến trình đơn hàng">
      ${ORDER_PROGRESS_STEPS.map((label, idx) => {
        const stateClass = idx < currentIdx ? "done" : idx === currentIdx ? "active" : "pending";
        const icon = idx < currentIdx ? "✓" : idx + 1;
        return `
          <div class="stepper-step ${stateClass}">
            <div class="stepper-dot">${icon}</div>
            <div class="stepper-label">${escapeHtml(label)}</div>
          </div>
        `;
      }).join("")}
    </div>
  `;
}


function printTrackedInvoice(orderCode) {
  const order = trackedOrdersCache.find(
    (o) => o.ma_don_hang === orderCode
  );

  if (!order) {
    showToast("Không tìm thấy dữ liệu đơn hàng.", "error");
    return;
  }

  const invoiceWindow = window.open("", "_blank");

  if (!invoiceWindow) {
    showToast("Trình duyệt đã chặn cửa sổ hóa đơn. Hãy cho phép popup.", "error");
    return;
  }

  const productRows = (order.items || [])
    .map(
      (it) => `
        <tr>
          <td>${escapeHtml(it.ten_sp)} (${escapeHtml(it.ma_sp)})</td>
          <td>${escapeHtml(it.kich_co)} / ${escapeHtml(it.mau_sac)}</td>
          <td class="center">${it.so_luong}</td>
          <td class="right">${fmtMoney(it.don_gia)}</td>
          <td class="right">${fmtMoney(it.thanh_tien)}</td>
        </tr>
      `
    )
    .join("");

  const invoiceHtml = `
    <!DOCTYPE html>
    <html lang="vi">
    <head>
      <meta charset="UTF-8">
      <title>Hóa đơn ${escapeHtml(order.ma_don_hang)}</title>

      <style>
        body {
          font-family: Arial, sans-serif;
          max-width: 850px;
          margin: 30px auto;
          padding: 20px;
          color: #333;
        }

        h1, h2 {
          text-align: center;
        }

        h1 {
          color: #8b1e2d;
          font-size: 26px;
        }

        .info {
          line-height: 1.8;
          margin: 25px 0;
        }

        table {
          width: 100%;
          border-collapse: collapse;
          margin-top: 20px;
        }

        th, td {
          border: 1px solid #ccc;
          padding: 10px;
        }

        th {
          background: #f5e9eb;
        }

        .center {
          text-align: center;
        }

        .right {
          text-align: right;
        }

        .total {
          margin-top: 20px;
          text-align: right;
          line-height: 1.8;
        }

        .grand-total {
          font-size: 20px;
          font-weight: bold;
          color: #8b1e2d;
        }

        .footer {
          margin-top: 40px;
          text-align: center;
          font-style: italic;
        }

        .print-btn {
          display: block;
          margin: 25px auto;
          padding: 12px 25px;
          background: #8b1e2d;
          color: white;
          border: none;
          border-radius: 5px;
          cursor: pointer;
        }

        @media print {
          body {
            margin: 0;
            padding: 10px;
          }

          .print-btn {
            display: none;
          }
        }
      </style>
    </head>

    <body>
      <h1>HÓA ĐƠN BÁN HÀNG</h1>
      <h2>CỬA HÀNG ÁO DÀI</h2>

      <div class="info">
        <strong>Mã đơn hàng:</strong>
        ${escapeHtml(order.ma_don_hang)}<br>

        <strong>Ngày đặt:</strong>
        ${escapeHtml(order.ngay_dat)}<br>

        <strong>Khách hàng:</strong>
        ${escapeHtml(order.ten_khach_hang)}<br>

        <strong>Số điện thoại:</strong>
        ${escapeHtml(order.so_dien_thoai_nhan)}<br>

        <strong>Địa chỉ giao hàng:</strong>
        ${escapeHtml(order.dia_chi_giao)}<br>

        <strong>Phương thức thanh toán:</strong>
        ${escapeHtml(order.phuong_thuc_tt)}
      </div>

      <table>
        <thead>
          <tr>
            <th>Sản phẩm</th>
            <th>Size / Màu</th>
            <th>Số lượng</th>
            <th>Đơn giá</th>
            <th>Thành tiền</th>
          </tr>
        </thead>

        <tbody>
          ${productRows}
        </tbody>
      </table>

      <div class="total">
        ${
          order.phi_ship > 0
            ? `<div>Phí vận chuyển: ${fmtMoney(order.phi_ship)}</div>`
            : ""
        }

        ${
          order.giam_gia > 0
            ? `<div>Giảm giá (${escapeHtml(order.ma_giam_gia || "")}): -${fmtMoney(order.giam_gia)}</div>`
            : ""
        }

        <div class="grand-total">
          Tổng thanh toán: ${fmtMoney(order.thanh_toan)}
        </div>
      </div>

      <div class="footer">
        Cảm ơn quý khách đã mua hàng!
      </div>

      <button class="print-btn" onclick="window.print()">
        🖨️ In hóa đơn / Lưu PDF
      </button>
    </body>
    </html>
  `;

  invoiceWindow.document.open();
  invoiceWindow.document.write(invoiceHtml);
  invoiceWindow.document.close();
}

async function cancelTrackedOrder(orderCode, phone) {
  if (!confirm(`Bạn chắc chắn muốn hủy đơn hàng ${orderCode}? Tồn kho sản phẩm sẽ được hoàn lại.`)) {
    return;
  }
  try {
    const data = await apiFetch(`/api/store/orders/${encodeURIComponent(orderCode)}/cancel`, {
      method: "POST",
      body: JSON.stringify({ so_dien_thoai: phone }),
    });
    showToast(data.message || "Đã hủy đơn hàng thành công.");
    loadStoreProducts();
    document.getElementById("trackForm").requestSubmit();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderTrackRecentOrders() {
  const input = document.getElementById("trackInput");
  const box = document.getElementById("trackResults");
  if (!box) return;
  if (input && input.value.trim()) return;
  const rows = getRecentOrders();
  if (!rows.length) return;
  box.innerHTML = `
    <div class="recent-orders-box" style="display:block;margin-top:0;">
      <div class="recent-orders-head">
        <strong>🕘 Đơn hàng bạn vừa đặt trên trình duyệt này (bấm để xem chi tiết &amp; tiến độ):</strong>
      </div>
      <div class="recent-orders-list">
        ${rows
          .map(
            (o) => `
            <div class="recent-order-row">
              <div>
                <strong style="color:var(--crimson);">${escapeHtml(o.ma_don_hang)}</strong>
                <div style="font-size:11.5px;color:var(--muted);">${escapeHtml(o.ngay_dat || "")} • ${fmtMoney(o.thanh_toan)} • ${escapeHtml(o.phuong_thuc_tt || "")}</div>
              </div>
              <button type="button" class="btn btn-primary btn-sm" onclick="quickTrackOrder('${escapeHtml(o.ma_don_hang)}')">🔍 Xem đơn</button>
            </div>
          `
          )
          .join("")}
      </div>
    </div>
  `;
}

document.getElementById("trackForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = document.getElementById("trackInput").value.trim();
  const box = document.getElementById("trackResults");
  if (!q) return;

  try {
    const data = await apiFetch(`/api/store/orders/lookup?q=${encodeURIComponent(q)}`);
    const orders = data.orders || [];
    trackedOrdersCache = orders;
    if (!orders.length) {
      box.innerHTML = renderEmptyState({
        icon: "📦",
        title: "Không tìm thấy đơn hàng",
        descriptionHtml: `Không có đơn hàng nào khớp với mã/SĐT "<strong>${escapeHtml(q)}</strong>". Vui lòng kiểm tra lại số điện thoại hoặc mã đơn hàng.`,
        actionLabel: "Quay lại Cửa hàng",
        actionOnClick: "switchView('store')",
      });
      return;
    }

    box.innerHTML = orders
      .map(
        (o) => `
        <div class="order-card">
          <div class="order-card-head">
            <div>
              <strong style="color:var(--crimson);font-size:16px;">${escapeHtml(o.ma_don_hang)}</strong>
              <span style="font-size:12px;color:var(--muted);margin-left:8px;">Ngày đặt: ${escapeHtml(o.ngay_dat)}</span>
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
             ${statusBadge(o.trang_thai)}

<button
    type="button"
    class="btn btn-outline btn-sm"
    onclick="printTrackedInvoice('${o.ma_don_hang}')"
>
    🖨️ In hóa đơn
</button>
              ${
                o.trang_thai === "Chờ xác nhận"
                  ? `<button type="button" class="btn btn-danger btn-sm" onclick="cancelTrackedOrder('${escapeHtml(o.ma_don_hang)}', '${escapeHtml(o.so_dien_thoai_nhan)}')">❌ Hủy đơn</button>`
                  : ""
              }
            </div>
          </div>
          ${renderOrderProgressStepper(o.trang_thai)}
          <div style="font-size:13px;margin-bottom:10px;">
            <div><strong>Người nhận:</strong> ${escapeHtml(o.ten_khach_hang)} — ${escapeHtml(o.so_dien_thoai_nhan)}</div>
            <div><strong>Địa chỉ:</strong> ${escapeHtml(o.dia_chi_giao)}</div>
            <div><strong>Thanh toán:</strong> ${escapeHtml(o.phuong_thuc_tt)}</div>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Sản phẩm</th><th>Size / Màu</th><th>SL</th><th>Đơn giá</th><th>Thành tiền</th></tr>
              </thead>
              <tbody>
                ${(o.items || [])
                  .map(
                    (it) => `
                    <tr>
                      <td>${escapeHtml(it.ten_sp)} (${escapeHtml(it.ma_sp)})</td>
                      <td>${escapeHtml(it.kich_co)} / ${escapeHtml(it.mau_sac)}</td>
                      <td>${it.so_luong}</td>
                      <td>${fmtMoney(it.don_gia)}</td>
                      <td><strong>${fmtMoney(it.thanh_tien)}</strong></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
          <div style="text-align:right;margin-top:10px;font-size:14px;">
            ${o.phi_ship > 0 ? `<div>Phí ship: ${fmtMoney(o.phi_ship)}</div>` : ""}
            ${o.giam_gia > 0 ? `<div style="color:var(--success);">Giảm giá (${escapeHtml(o.ma_giam_gia)}): - ${fmtMoney(o.giam_gia)}</div>` : ""}
            <div>Tổng thanh toán: <strong style="color:var(--crimson);font-size:16px;">${fmtMoney(o.thanh_toan)}</strong></div>
          </div>
        </div>
      `
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
});

// ==================== ADMIN AUTH ====================
async function checkAdminSession() {
  try {
    const data = await apiFetch("/api/auth/me");
    currentUser = data.user;
    showAdminApp();
  } catch {
    currentUser = null;
    document.getElementById("adminLoginBox").style.display = "block";
    document.getElementById("adminAppBox").style.display = "none";
  }
}

function quickAdminLogin(u, p) {
  document.getElementById("loginUsername").value = u;
  document.getElementById("loginPassword").value = p;
  document.getElementById("adminLoginForm").requestSubmit();
}

document.getElementById("adminLoginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("loginUsername").value.trim(),
        password: document.getElementById("loginPassword").value,
      }),
    });
    currentUser = data.user;
    showToast("Đăng nhập quản trị thành công!");
    showAdminApp();
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function adminLogout() {
  await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
  currentUser = null;
  if (typeof clearAdminProfitUI === "function") clearAdminProfitUI();
  const storageBanner = document.getElementById("storagePersistenceBanner");
  if (storageBanner) {
    storageBanner.style.display = "none";
    storageBanner.innerHTML = "";
  }
  document.getElementById("adminAppBox").style.display = "none";
  document.getElementById("adminLoginBox").style.display = "block";
  showToast("Đã đăng xuất quản trị.");
}

const ROLE_SCOPE_DESCRIPTIONS = {
  admin:
    "Phạm vi công việc: Toàn quyền hệ thống — Tổng hợp doanh thu, quản lý sản phẩm & ảnh, nhập kho, đơn hàng, khách hàng, mã giảm giá và phân quyền tài khoản.",
  manager:
    "Phạm vi công việc: Quản lý kinh doanh — Xem tổng hợp doanh thu, quản lý sản phẩm & ảnh, nhập kho, xử lý đơn hàng, khách hàng và mã giảm giá.",
  employee:
    "Phạm vi công việc: Nhân viên bán hàng — Tiếp nhận & cập nhật trạng thái đơn hàng, chăm sóc khách hàng và tra cứu tồn kho sản phẩm.",
};

function canAccessAdminTab(tab) {
  if (tab === "dashboard") return true;
  if (tab === "products") return true;
  if (tab === "add-aodai") return hasPerm("manage_products");
  if (tab === "banners") return hasPerm("manage_products");
  if (tab === "receipts") return hasPerm("manage_inventory");
  if (tab === "stock-logs") return hasPerm("manage_inventory");
  if (tab === "orders") return hasPerm("manage_orders");
  if (tab === "customers") return hasPerm("manage_customers");
  if (tab === "appointments") return hasPerm("manage_customers");
  if (tab === "vouchers") return hasPerm("manage_products");
  if (tab === "users") return hasPerm("manage_accounts");
  return false;
}

function showAdminApp() {
  document.getElementById("adminLoginBox").style.display = "none";
  document.getElementById("adminAppBox").style.display = "block";
  document.getElementById("adminUserName").textContent = currentUser.full_name;
  document.getElementById("adminUserRole").textContent = currentUser.role_name;

  const scopeEl = document.getElementById("adminRoleScope");
  if (scopeEl) {
    scopeEl.textContent = ROLE_SCOPE_DESCRIPTIONS[currentUser.role] || "";
  }

  const canReports = hasPerm("view_reports");
  const canProducts = hasPerm("manage_products");
  const canInventory = hasPerm("manage_inventory");
  const canOrders = hasPerm("manage_orders");
  const canCustomers = hasPerm("manage_customers");
  const canAccounts = hasPerm("manage_accounts");
  document.getElementById("tabVouchersBtn").style.display = hasPerm("manage_products") ? "inline-block" : "none";
  document.getElementById("tabUsersBtn").style.display = hasPerm("manage_accounts") ? "inline-block" : "none";
  document.getElementById("btnOpenAddProduct").style.display = hasPerm("manage_products") ? "inline-block" : "none";
  const folderImgBtn = document.getElementById("btnOpenFolderImages");
  if (folderImgBtn) folderImgBtn.style.display = hasPerm("manage_products") ? "inline-block" : "none";
  document.getElementById("receiptFormPanel").style.display = hasPerm("manage_inventory") ? "block" : "none";

  const dashTabBtn = document.getElementById("tabDashboardBtn");
  if (dashTabBtn) {
    dashTabBtn.textContent = canReports ? "📊 Tổng quan & Doanh thu" : "📋 Công việc hôm nay";
  }
  const setDisplay = (id, show, mode = "inline-block") => {
    const el = document.getElementById(id);
    if (el) el.style.display = show ? mode : "none";
  };
  setDisplay("tabProductsBtn", true);
  setDisplay("tabAddAoDaiBtn", canProducts);
  setDisplay("tabBannersBtn", canProducts);
  setDisplay("tabReceiptsBtn", canInventory);
  setDisplay("tabStockLogsBtn", canInventory);
  setDisplay("tabOrdersBtn", canOrders);
  setDisplay("tabCustomersBtn", canCustomers);
  setDisplay("tabAppointmentsBtn", canCustomers);
  setDisplay("tabVouchersBtn", canProducts);
  setDisplay("tabUsersBtn", canAccounts);

  setDisplay("btnOpenAddProduct", canProducts);
  setDisplay("receiptFormPanel", canInventory, "block");

  if (typeof window.loadAccountSecurityStatus === "function") {
    window.loadAccountSecurityStatus(currentUser);
  }

  // Luôn reset về tab hợp lệ khi đăng nhập hoặc đổi chức vụ
  switchAdminTab("dashboard");
  refreshAdminData();
}

function switchAdminTab(tab) {
  if (!canAccessAdminTab(tab)) {
    tab = "dashboard";
  }
  document.querySelectorAll(".admin-tab-panel").forEach((el) => (el.style.display = "none"));
  const targetPanel = document.getElementById(`admin-tab-${tab}`);
  if (targetPanel) targetPanel.style.display = "block";
  document.querySelectorAll(".admin-tabs .tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  if (tab === "appointments") {
    loadAppointments();
  }
if (tab === "stock-logs") {
    loadStockLogs();
}}

async function refreshAdminData() {
  await Promise.all([
    loadDashboard(),
    loadAdminProducts(),
    hasPerm("manage_inventory") ? loadReceipts() : Promise.resolve(),
    hasPerm("manage_orders") ? loadAdminOrders() : Promise.resolve(),
    hasPerm("manage_customers") ? loadCustomers() : Promise.resolve(),
    hasPerm("manage_products") ? loadAdminAoDaiImages() : Promise.resolve(),
    hasPerm("manage_products") ? loadAdminBanners() : Promise.resolve(),
    hasPerm("manage_products") ? loadAdminVouchers() : Promise.resolve(),
    hasPerm("manage_accounts") ? loadUsers() : Promise.resolve(),
    hasPerm("manage_inventory") ? loadStockLogs() : Promise.resolve(),
  ]);
}

// ==================== ADMIN DASHBOARD ====================
function clearAdminProfitUI() {
  const kpiCard = document.getElementById("kpiProfitCard");
  const section = document.getElementById("adminProfitSection");
  if (kpiCard) kpiCard.style.display = "none";
  if (section) section.style.display = "none";
  const kpiVal = document.getElementById("kpiProfit");
  const kpiSub = document.getElementById("kpiProfitSub");
  const summaryEl = document.getElementById("profitSummaryCards");
  const noticeEl = document.getElementById("profitCostNotice");
  const bodyEl = document.getElementById("profitProductsBody");
  if (kpiVal) kpiVal.textContent = "0 đ";
  if (kpiSub) kpiSub.textContent = "";
  if (summaryEl) summaryEl.innerHTML = "";
  if (noticeEl) {
    noticeEl.style.display = "none";
    noticeEl.textContent = "";
  }
  if (bodyEl) {
    bodyEl.innerHTML = `<tr><td colspan="7" class="muted center">Chưa có dữ liệu lợi nhuận.</td></tr>`;
  }
}

function renderAdminProfitReportData(summary = {}, byProduct = [], updateKpiCard = true) {
  const isAdmin = currentUser?.role === "admin" && hasPerm("view_profit");
  if (!isAdmin) {
    clearAdminProfitUI();
    return;
  }

  const profit = Number(summary.profit || 0);
  const cost = Number(summary.total_cost || 0);
  const margin = Number(summary.profit_margin || 0);

  const kpiCard = document.getElementById("kpiProfitCard");
  if (updateKpiCard && kpiCard) {
    kpiCard.style.display = "";
    const kpiVal = document.getElementById("kpiProfit");
    const kpiSub = document.getElementById("kpiProfitSub");
    if (kpiVal) {
      kpiVal.textContent = fmtMoney(profit);
      kpiVal.className = `kpi-value ${profit < 0 ? "profit-negative" : ""}`;
    }
    if (kpiSub) {
      kpiSub.textContent = `Biên LN: ${margin.toFixed(1)}% • Giá vốn: ${fmtMoney(cost)}`;
    }
  }

  const section = document.getElementById("adminProfitSection");
  if (section) section.style.display = "block";

  const summaryEl = document.getElementById("profitSummaryCards");
  if (summaryEl) {
    summaryEl.innerHTML = `
      <div class="profit-mini-card">
        <div class="profit-mini-label">Doanh thu đơn hàng</div>
        <div class="profit-mini-value">${fmtMoney(summary.revenue || 0)}</div>
        <div class="profit-mini-sub">${summary.order_count || 0} đơn (${summary.completed_order_count || 0} hoàn thành)</div>
      </div>
      <div class="profit-mini-card">
        <div class="profit-mini-label">Giá vốn ước tính</div>
        <div class="profit-mini-value">${fmtMoney(cost)}</div>
        <div class="profit-mini-sub">Đơn hoàn thành: ${fmtMoney(summary.completed_cost || 0)}</div>
      </div>
      <div class="profit-mini-card profit-highlight">
        <div class="profit-mini-label">Lợi nhuận ước tính</div>
        <div class="profit-mini-value ${profit < 0 ? "negative" : ""}">${fmtMoney(profit)}</div>
        <div class="profit-mini-sub">Đơn hoàn thành: ${fmtMoney(summary.completed_profit || 0)}</div>
      </div>
      <div class="profit-mini-card">
        <div class="profit-mini-label">Biên lợi nhuận</div>
        <div class="profit-mini-value">${margin.toFixed(1)}%</div>
        <div class="profit-mini-sub">Giảm giá/CK: ${fmtMoney(summary.total_discount || 0)}</div>
      </div>
    `;
  }

  const noticeEl = document.getElementById("profitCostNotice");
  const missingCount = Number(summary.products_without_cost || 0);
  if (noticeEl) {
    if (missingCount > 0) {
      noticeEl.style.display = "block";
      noticeEl.textContent = `⚠️ Có ${missingCount} sản phẩm đã bán chưa có giá nhập (đang tính giá vốn = 0 đ). Vui lòng cập nhật Giá nhập trong tab Sản phẩm hoặc tạo Phiếu nhập kho để số liệu chính xác hơn.`;
    } else {
      noticeEl.style.display = "none";
      noticeEl.textContent = "";
    }
  }

  const bodyEl = document.getElementById("profitProductsBody");
  if (bodyEl) {
    if (!byProduct.length) {
      bodyEl.innerHTML = `<tr><td colspan="7" class="muted center">Không có dữ liệu bán hàng trong khoảng lọc đã chọn.</td></tr>`;
    } else {
      bodyEl.innerHTML = byProduct
        .map((item) => {
          const itemProfit = Number(item.loi_nhuan || 0);
          const itemMargin = Number(item.bien_loi_nhuan || 0);
          const costNote = item.has_cost
            ? ""
            : `<span class="profit-missing-cost">Chưa có giá nhập</span>`;
          return `
            <tr>
              <td><strong>${escapeHtml(item.ma_sp || "")}</strong></td>
              <td>${escapeHtml(item.ten_sp || "")}${costNote}</td>
              <td class="right">${Number(item.so_luong || 0)}</td>
              <td class="right">${fmtMoney(item.doanh_thu || 0)}</td>
              <td class="right">${fmtMoney(item.gia_von || 0)}</td>
              <td class="right ${itemProfit < 0 ? "profit-negative" : "profit-positive"}">${fmtMoney(itemProfit)}</td>
              <td class="right">${itemMargin.toFixed(1)}%</td>
            </tr>
          `;
        })
        .join("");
    }
  }
}

async function loadAdminProfitReport() {
  if (currentUser?.role !== "admin" || !hasPerm("view_profit")) {
    clearAdminProfitUI();
    return;
  }
  const fromDate = document.getElementById("profitFromDate")?.value || "";
  const toDate = document.getElementById("profitToDate")?.value || "";
  const onlyCompleted = Boolean(document.getElementById("profitOnlyCompleted")?.checked);
  if (fromDate && toDate && fromDate > toDate) {
    showToast("Từ ngày phải nhỏ hơn hoặc bằng Đến ngày.", true);
    return;
  }
  const params = new URLSearchParams();
  if (fromDate) params.set("from_date", fromDate);
  if (toDate) params.set("to_date", toDate);
  if (onlyCompleted) params.set("only_completed", "true");
  try {
    const res = await apiFetch(`/api/reports/profit?${params.toString()}`);
    renderAdminProfitReportData(res.summary || {}, res.by_product || [], false);
  } catch (err) {
    showToast(err.message || "Không thể tải báo cáo lợi nhuận.", true);
  }
}

function resetAdminProfitFilter() {
  const fromEl = document.getElementById("profitFromDate");
  const toEl = document.getElementById("profitToDate");
  const completedEl = document.getElementById("profitOnlyCompleted");
  if (fromEl) fromEl.value = "";
  if (toEl) toEl.value = "";
  if (completedEl) completedEl.checked = false;
  loadAdminProfitReport();
}

function renderStoragePersistenceBanner(status) {
  const el = document.getElementById("storagePersistenceBanner");
  if (!el || !status) return;
  el.style.display = "flex";
  el.classList.remove("is-ephemeral", "is-persistent");
  if (status.is_ephemeral_cloud) {
    el.classList.add("is-ephemeral");
    el.innerHTML = `
      <span>⚠️</span>
      <div>
        <strong>Đang dùng SQLite tạm thời trên Cloud (${escapeHtml(status.db_label || "SQLite")})</strong> —
        ${escapeHtml(status.message || "")}
      </div>
    `;
  } else {
    el.classList.add("is-persistent");
    el.innerHTML = `
      <span>✅</span>
      <div>
        <strong>Lưu trữ bền vững: ${escapeHtml(status.db_label || "")}</strong> •
        Chế độ ảnh: <strong>${escapeHtml(status.image_mode_label || "Database")}</strong> —
        ${escapeHtml(status.message || "")}
      </div>
    `;
  }
}

async function loadDashboard() {
  try {
    const data = await apiFetch("/api/dashboard");
    renderStoragePersistenceBanner(data.storage_status);
    const k = data.kpi || {};
    const canReports = Boolean(data.can_view_reports);
    const canProfit = Boolean(data.can_view_profit && currentUser?.role === "admin");

    const revSec = document.getElementById("revenueDashboardSection");
    const staffSec = document.getElementById("staffDashboardSection");
    if (revSec) revSec.style.display = canReports ? "block" : "none";
    if (staffSec) staffSec.style.display = canReports ? "none" : "block";

    if (canReports) {
      document.getElementById("kpiRevenue").textContent = fmtMoney(k.revenue || 0);
      const revSub = document.getElementById("kpiRevenueSub");
      if (revSub) {
        revSub.textContent = `Hoàn thành: ${fmtMoney(k.completed_revenue || 0)} • Đang xử lý: ${fmtMoney(k.processing_revenue || 0)}`;
      }

      const chVal = document.getElementById("kpiChannelRevenue");
      if (chVal) {
        chVal.textContent = `${fmtMoney(k.online_revenue || 0)} / ${fmtMoney(k.pos_revenue || 0)}`;
      }
      const chSub = document.getElementById("kpiChannelSub");
      if (chSub) {
        chSub.textContent = `Online: ${k.online_orders || 0} đơn • Tại quầy: ${k.pos_orders || 0} đơn`;
      }

      document.getElementById("kpiOrders").textContent = `${k.total_orders || 0} đơn`;
      document.getElementById("kpiPending").textContent = k.pending_orders || 0;
      document.getElementById("kpiStock").textContent = `${k.total_products || 0} mẫu / ${k.total_stock || 0}`;
      const stockSub = document.getElementById("kpiStockSub");
      if (stockSub) {
        stockSub.textContent = `Giá trị tồn kho: ${fmtMoney(k.inventory_value || 0)}`;
      }

      document.getElementById("kpiLowStock").textContent = k.low_stock_count || 0;
      const lowSub = document.getElementById("kpiLowStockSub");
      if (lowSub) {
        lowSub.textContent =
          (k.out_of_stock_count || 0) > 0
            ? `Khẩn cấp: ${k.out_of_stock_count} hết hàng`
            : (k.low_stock_count || 0) > 0
            ? "Cần lên phiếu nhập bổ sung"
            : "Tồn kho an toàn";
      }

      const avgEl = document.getElementById("kpiAvgOrder");
      if (avgEl) avgEl.textContent = `TB/đơn: ${fmtMoney(k.avg_order_value || 0)}`;

      if (canProfit && data.profit_summary) {
        renderAdminProfitReportData(
          data.profit_summary,
          data.profit_by_product || [],
          true
        );
      } else {
        clearAdminProfitUI();
      }

      renderRevenueChart(data.revenue_by_day || [], k);
      renderTopProductsTable(data.top_products || []);
      if (typeof window.initDashboardCharts === "function") {
        window.initDashboardCharts();
      }
      if (typeof window.renderTop5ProductsTable === "function") {
        window.renderTop5ProductsTable();
      }
    } else {
      const sp = document.getElementById("staffKpiPending");
      const so = document.getElementById("staffKpiOrders");
      const sc = document.getElementById("staffKpiCustomers");
      const sl = document.getElementById("staffKpiLowStock");
      if (sp) sp.textContent = k.pending_orders || 0;
      if (so) so.textContent = k.total_orders || 0;
      if (sc) sc.textContent = k.total_customers || 0;
      if (sl) sl.textContent = k.low_stock_count || 0;
    }

    const alerts = data.alerts || [];
    const summaryBadge = document.getElementById("alertsSummaryBadge");
    if (summaryBadge) {
      if (!alerts.length) {
        summaryBadge.className = "badge badge-ok";
        summaryBadge.textContent = "Tồn kho ổn định";
      } else {
        const oos = k.out_of_stock_count || 0;
        summaryBadge.className = oos > 0 ? "badge badge-err" : "badge badge-warn";
        summaryBadge.textContent = `${alerts.length} sản phẩm cần chú ý (${oos} hết hàng)`;
      }
    }

    const tbody = document.getElementById("alertsBody");
    if (!alerts.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="7" class="empty-state">
            Tồn kho ổn định, chưa có sản phẩm dưới ngưỡng cảnh báo.
          </td>
        </tr>`;
      return;
    }

    const canInv = hasPerm("manage_inventory");
    const canProd = hasPerm("manage_products");
    tbody.innerHTML = alerts
      .map(
        (p) => `
      <tr>
        <td><strong>${escapeHtml(p.ma_sp)}</strong></td>
        <td>${escapeHtml(p.ten_sp)}</td>
        <td><strong style="color:${p.so_luong_ton <= 0 ? "var(--danger)" : "var(--warning)"};">${p.so_luong_ton}</strong></td>
        <td>${p.nguong_toi_thieu}</td>
        <td>+${p.goi_y_nhap} sản phẩm</td>
        <td>
          <span class="badge ${p.so_luong_ton <= 0 ? "badge-err" : "badge-warn"}">
            ${escapeHtml(p.trang_thai_ton)}
          </span>
        </td>
        <td>
          ${
            canInv || canProd
              ? `<div style="display:flex;gap:6px;flex-wrap:wrap;">
                   ${canInv ? `<button type="button" class="btn btn-primary btn-sm" onclick="quickReceipt(${p.id}, ${p.goi_y_nhap})">📦 Nhập nhanh</button>` : ""}
                   ${canProd ? `<button type="button" class="btn btn-outline btn-sm" onclick="editAlertThreshold(${p.id}, ${p.nguong_toi_thieu})">⚙️ Chỉnh ngưỡng</button>` : ""}
                 </div>`
              : `<small style="color:var(--muted);">Báo quản lý nhập thêm</small>`
          }
        </td>
      </tr>
    `
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

const AO_DAI_REVENUE_THEME = {
  crimson: "#9B1C1C",
  crimsonSoft: "rgba(155, 28, 28, 0.16)",
  gold: "#C59B27",
  goldSoft: "rgba(197, 155, 39, 0.22)",
  ink: "#3B1515"
};

function renderRevenueChart(days, kpi) {
  const box = document.getElementById("revenueChartBox");
  const splitBox = document.getElementById("channelSplitBox");
  if (!box) return;

  const AO_DAI_REVENUE_PALETTE = Object.freeze({
  crimson: "#9B1C1C",
  gold: "#C59B27"
});
  const safeDays = Array.isArray(days) ? days : [];
  const safeKpi = kpi || {};
  const sanitizeDashboardLabel = (label, fallback = "") => {
    const cleaned = String(label ?? "").replace(/\s+/g, " ").trim();
    return cleaned || fallback;
  };
  const toSafeRevenue = (val) => {
    const num = Number(val);
    return Number.isFinite(num) ? num : 0;
  };
  const maxRev = Math.max(1, ...safeDays.map((d) => toSafeRevenue(d.revenue || 0)));

  box.innerHTML = `
    <div class="rev-bars" style="--brand-crimson:${AO_DAI_REVENUE_THEME.crimson};--brand-gold:${AO_DAI_REVENUE_THEME.gold};">
      ${safeDays
        .map((d) => {
          const rev = Number(d.revenue || 0);
          const orders = Number(d.orders || 0);
          const pct = rev > 0 ? Math.max(10, Math.round((rev / maxRev) * 100)) : 4;
          const shortVal =
            rev >= 1000000
              ? `${(rev / 1000000).toFixed(1)}tr`
              : rev > 0
                ? `${Math.round(rev / 1000)}k`
                : "0";
          const barColor =
            rev === 0 ? "transparent" : AO_DAI_REVENUE_THEME.crimson;
          return `
            <div class="rev-bar-col" title="${escapeHtml(d.label || "")}: ${fmtMoney(rev)} (${orders} đơn)">
              <div class="rev-bar-val">${shortVal}</div>
              <div class="rev-bar-track">
                <div class="rev-bar-fill ${rev === 0 ? "zero" : ""}" style="height:${pct}%;background:${barColor};border-top:2px solid ${AO_DAI_REVENUE_THEME.gold};"></div>
              </div>
              <div class="rev-bar-label">${escapeHtml(d.label || "")}</div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;

  if (splitBox) {
    const onRev = Number(safeKpi.online_revenue || 0);
    const posRev = Number(safeKpi.pos_revenue || 0);
    const total = onRev + posRev;
    const onPct = total > 0 ? Math.round((onRev / total) * 100) : 50;
    const posPct = 100 - onPct;
    splitBox.innerHTML = `
      <div class="channel-split-head">
        <span>Online: <strong>${fmtMoney(onRev)}</strong> (${onPct}%)</span>
        <span>Tại quầy: <strong>${fmtMoney(posRev)}</strong> (${posPct}%)</span>
      </div>
      <div class="channel-bar-track">
        <div class="channel-bar-online" style="width:${onPct}%;background:${AO_DAI_REVENUE_THEME.crimson};"></div>
        <div class="channel-bar-pos" style="width:${posPct}%;background:${AO_DAI_REVENUE_THEME.gold};"></div>
      </div>
    `;
  }
}

function renderTopProductsTable(rows) {
  const tbody = document.getElementById("topProductsBody");
  if (!tbody) return;

  const list = Array.isArray(rows) ? rows : [];
  if (!list.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="empty-state">Chưa có dữ liệu bán hàng.</td></tr>`;
    return;
  }

  tbody.innerHTML = list
    .map((item, idx) => {
      const code = escapeHtml(String(item?.ma_sp ?? "").trim());
      const name = escapeHtml(String(item?.ten_sp ?? "").trim());
      const toSafeNumber = (val) => {
        const num = Number(val);
        return Number.isFinite(num) ? num : 0;
      };
      const qty = toSafeNumber(item?.so_luong_ban);
      const revenue = toSafeNumber(item?.doanh_thu ?? item?.revenue);
      const status = escapeHtml(item?.trang_thai || "Đang bán");

      return `
        <tr>
          <td><strong>#${idx + 1}</strong></td>
          <td><strong>${code}</strong> — ${name}</td>
          <td><strong>${qty}</strong></td>
          <td>${fmtMoney(revenue)}</td>
          <td>${status}</td>
        </tr>
      `;
    })
    .join("");
}

async function quickReceipt(productId, suggestedQty) {
  try {
    if (!hasPerm("manage_inventory")) {
      showToast("Bạn không có quyền nhập kho!", "error");
      return;
    }

    const data = await apiFetch("/api/products");
    const products = data.products || [];

    const select = document.getElementById("rcProduct");

    select.innerHTML = products.map((p) => `
      <option value="${p.id}">
        ${escapeHtml(p.ma_sp)} — ${escapeHtml(p.ten_sp)} (tồn: ${p.so_luong_ton})
      </option>
    `).join("");

    select.value = String(productId);

    if (select.value !== String(productId)) {
      showToast("Không tìm thấy sản phẩm!", "error");
      return;
    }

    document.getElementById("rcQty").value =
      Math.max(1, Number(suggestedQty) || 1);

    switchAdminTab("receipts");

    showToast("Đã chọn sản phẩm. Hãy hoàn tất thông tin phiếu nhập!");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function editAlertThreshold(productId, currentThreshold) {
  try {
    if (!hasPerm("manage_products")) {
      showToast("Bạn không có quyền chỉnh sửa sản phẩm!", "error");
      return;
    }

    const input = prompt("Nhập ngưỡng tồn kho tối thiểu mới:", currentThreshold);

    if (input === null) return;

    const newThreshold = Number(input);

    if (!Number.isInteger(newThreshold) || newThreshold < 0) {
      showToast("Ngưỡng phải là số nguyên không âm!", "error");
      return;
    }

    const data = await apiFetch("/api/products");
    const products = data.products || [];
    const product = products.find(
      (p) => Number(p.id) === Number(productId)
    );

    if (!product) {
      showToast("Không tìm thấy sản phẩm!", "error");
      return;
    }

    await apiFetch(`/api/products/${productId}`, {
      method: "PUT",
      body: JSON.stringify({
        ma_sp: product.ma_sp,
        loai_sp: product.loai_sp,
        ten_sp: product.ten_sp,
        chat_lieu: product.chat_lieu,
        kich_co: product.kich_co,
        mau_sac: product.mau_sac,
        gia_ban: Number(product.gia_ban),
        so_luong_ton: Number(product.so_luong_ton),
        nguong_toi_thieu: newThreshold,
        mau_hex: product.mau_hex,
        image_url: product.image_url,
        trang_thai: product.trang_thai,
        mo_ta: product.mo_ta,
      }),
    });

    showToast("Cập nhật ngưỡng cảnh báo thành công!");
    await refreshAdminData();

  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==================== ADMIN PRODUCTS ====================
let allAdminProducts = [];
let pendingModalImageFile = null;
let pendingModalPreviewUrl = null;
let folderImageRows = [];

function findAdminProductById(prodId) {
  return (
    adminProducts.find((x) => x.id === prodId) ||
    allAdminProducts.find((x) => x.id === prodId)
  );
}

function updateAdminSortIndicators(sortVal) {
  const priceIcon = document.getElementById("sortPriceIcon");
  const stockIcon = document.getElementById("sortStockIcon");
  if (priceIcon) {
    priceIcon.textContent = sortVal === "price_asc" ? "▲" : sortVal === "price_desc" ? "▼" : "↕";
    priceIcon.closest(".th-sort-btn")?.classList.toggle("active", sortVal.startsWith("price_"));
  }
  if (stockIcon) {
    stockIcon.textContent = sortVal === "stock_asc" ? "▲" : sortVal === "stock_desc" ? "▼" : "↕";
    stockIcon.closest(".th-sort-btn")?.classList.toggle("active", sortVal.startsWith("stock_"));
  }
}

function renderAdminProdSummaryPills(summary, activeStatus) {
  const container = document.getElementById("adminProdSummaryPills");
  if (!container || !summary) return;
  const pills = [
    { key: "all", label: `Tất cả (${summary.total ?? 0})`, cls: "" },
    { key: "in_stock", label: `🟢 Còn hàng (${summary.in_stock ?? 0})`, cls: "ok" },
    { key: "low_stock", label: `🟡 Sắp hết (${summary.low_stock ?? 0})`, cls: "warn" },
    { key: "out_of_stock", label: `🔴 Hết hàng (${summary.out_of_stock ?? 0})`, cls: "err" },
    { key: "low_or_out", label: `⚠️ Cần nhập thêm (${summary.low_or_out ?? 0})`, cls: "warn" },
  ];
  container.innerHTML = pills
    .map(
      (p) =>
        `<button type="button" class="admin-pill-btn ${p.cls} ${activeStatus === p.key ? "active" : ""}" onclick="setAdminProdStockFilter('${p.key}')">${escapeHtml(p.label)}</button>`
    )
    .join("");
}

function onAdminProdFilterChange() {
  loadAdminProducts();
}

function setAdminProdStockFilter(status) {
  const sel = document.getElementById("adminProdStockFilter");
  if (sel) sel.value = status;
  loadAdminProducts();
}

function toggleAdminProdSort(field) {
  const sortSel = document.getElementById("adminProdSort");
  if (!sortSel) return;
  const cur = sortSel.value;
  if (field === "price") {
    sortSel.value = cur === "price_asc" ? "price_desc" : cur === "price_desc" ? "default" : "price_asc";
  } else if (field === "stock") {
    sortSel.value = cur === "stock_asc" ? "stock_desc" : cur === "stock_desc" ? "default" : "stock_asc";
  }
  loadAdminProducts();
}

function resetAdminProdFilters() {
  const qEl = document.getElementById("adminProdSearch");
  const stockEl = document.getElementById("adminProdStockFilter");
  const sortEl = document.getElementById("adminProdSort");
  if (qEl) qEl.value = "";
  if (stockEl) stockEl.value = "all";
  if (sortEl) sortEl.value = "default";
  loadAdminProducts();
}

function renderAdminReplenishBanner(summary, products, activeStatus) {
  const banner = document.getElementById("adminReplenishBanner");
  if (!banner) return;
  const needCount = Number(summary?.low_or_out || 0);
  if (!needCount) {
    banner.style.display = "none";
    banner.innerHTML = "";
    return;
  }

  const outCount = Number(summary?.out_of_stock || 0);
  const lowCount = Number(summary?.low_stock || 0);
  const sourceList = allAdminProducts.length ? allAdminProducts : products;
  const suggestedTotal = sourceList
    .filter((p) => p.so_luong_ton <= p.nguong_toi_thieu)
    .reduce((sum, p) => {
      const target = Math.max((p.nguong_toi_thieu || 0) * 2, 1);
      return sum + Math.max(0, p.goi_y_nhap || target - p.so_luong_ton);
    }, 0);

  const isFilteringLow = ["low_or_out", "low_stock", "out_of_stock"].includes(activeStatus);
  banner.style.display = "flex";
  banner.innerHTML = `
    <div>
      <strong>⚠️ Cảnh báo nhập bù:</strong>
      Hiện có <strong>${outCount}</strong> mẫu hết hàng và <strong>${lowCount}</strong> mẫu sắp hết
      (gợi ý nhập bù tổng cộng khoảng <strong>+${suggestedTotal}</strong> sản phẩm).
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;">
      ${
        !isFilteringLow
          ? `<button type="button" class="btn btn-gold btn-sm" onclick="setAdminProdStockFilter('low_or_out')">🔍 Lọc ngay hàng cần nhập (${needCount})</button>`
          : `<button type="button" class="btn btn-outline btn-sm" onclick="setAdminProdStockFilter('all')">Hiện tất cả sản phẩm</button>`
      }
    </div>
  `;
}

async function loadAdminProducts() {
  const q = (document.getElementById("adminProdSearch")?.value || "").trim();
  const stockStatus = document.getElementById("adminProdStockFilter")?.value || "all";
  const sortBy = document.getElementById("adminProdSort")?.value || "default";

  const resetBtn = document.getElementById("btnResetAdminProdFilter");
  if (resetBtn) {
    resetBtn.style.display = q || stockStatus !== "all" || sortBy !== "default" ? "inline-flex" : "none";
  }
  updateAdminSortIndicators(sortBy);

  try {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (stockStatus && stockStatus !== "all") params.set("stock_status", stockStatus);
    if (sortBy && sortBy !== "default") params.set("sort", sortBy);

    const data = await apiFetch(`/api/products?${params.toString()}`);
    adminProducts = data.products || [];
    if (!q && stockStatus === "all") {
      allAdminProducts = adminProducts.slice();
    }
    renderAdminProdSummaryPills(data.summary, stockStatus);
    renderAdminReplenishBanner(data.summary, adminProducts, stockStatus);
    const canManage = hasPerm("manage_products");
    const canInv = hasPerm("manage_inventory");

    const tbody = document.getElementById("adminProductsBody");
    if (!adminProducts.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">Không tìm thấy sản phẩm phù hợp với bộ lọc hiện tại.</td></tr>`;
    } else {
      tbody.innerHTML = adminProducts
        .map((p) => {
          const hex = escapeHtml(p.mau_hex || "#8b1e24");
          const thumbHtml = p.image_url
            ? `<div class="admin-prod-thumb" style="background:${hex};"><img src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.ten_sp)}" loading="lazy" onerror="this.style.display='none'" /></div>`
            : `<div class="admin-prod-thumb" style="background:${hex};">${escapeHtml((p.ma_sp || "").slice(0, 5))}</div>`;
          const isOut = p.so_luong_ton <= 0;
          const isLow = !isOut && p.so_luong_ton <= p.nguong_toi_thieu;
          const rowCls = isOut ? "prod-row-out" : isLow ? "prod-row-low" : "";
          const fillCls = isOut ? "out" : isLow ? "low" : "ok";
          const targetBase = Math.max((Number(p.nguong_toi_thieu) || 1) * 2, 1);
          const pct = isOut ? 0 : Math.min(100, Math.max(8, Math.round((p.so_luong_ton / targetBase) * 100)));
          const replenishQty =
            Number(p.goi_y_nhap) > 0
              ? Number(p.goi_y_nhap)
              : isOut || isLow
              ? Math.max(1, targetBase - p.so_luong_ton)
              : 0;
          const replenishChip =
            replenishQty > 0
              ? `<div class="replenish-hint-chip ${isOut ? "urgent" : ""}">💡 Gợi ý nhập +${replenishQty}</div>`
              : "";

          return `
        <tr class="${rowCls}">
          <td><span class="ref-code-pill">${escapeHtml(p.ma_sp)}</span></td>
          <td>
            <div class="admin-prod-cell">
              ${thumbHtml}
              <div>
                <div style="font-weight:600;">${escapeHtml(p.ten_sp)}</div>
                <small style="color:var(--muted);">${p.image_url ? "✓ Có ảnh" : "Chưa có ảnh"}</small>
              </div>
            </div>
          </td>
          <td>${escapeHtml(p.loai_sp)}<br/><small style="color:var(--muted);">${escapeHtml(p.chat_lieu)}</small></td>
          <td>Size ${escapeHtml(p.kich_co)} • ${escapeHtml(p.mau_sac)}</td>
          <td><strong>${fmtMoney(p.gia_ban)}</strong></td>
          <td>
            <div class="stock-cell-wrap">
              <div class="stock-cell-numbers">
                <strong>${p.so_luong_ton}</strong>
                <small style="color:var(--muted);">/ ngưỡng ${p.nguong_toi_thieu}</small>
              </div>
              <div class="stock-level-bar" title="Mức tồn kho so với mục tiêu ${targetBase}">
                <div class="stock-level-fill ${fillCls}" style="width:${pct}%;"></div>
              </div>
            </div>
          </td>
          <td>
            <span class="badge ${isOut ? "badge-err" : p.can_canh_bao || isLow ? "badge-warn" : "badge-ok"}">${escapeHtml(p.trang_thai_ton)}</span>
            ${replenishChip}
          </td>
          <td>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              ${
                canInv && replenishQty > 0
                  ? `<button type="button" class="btn btn-gold btn-sm" onclick="quickReceipt(${p.id}, ${replenishQty})">📦 Nhập bù +${replenishQty}</button>`
                  : ""
              }
              ${
                canManage
                  ? `<button class="btn btn-outline btn-sm" onclick="openProductModal(${p.id})">Sửa</button>
                     <button class="btn btn-primary btn-sm" onclick="openDuplicateProductModal(${p.id})">Nhân bản</button>
                     <button class="btn btn-danger btn-sm" onclick="deleteProduct(${p.id})">Xóa</button>`
                  : !canInv || replenishQty === 0
                  ? `<small style="color:var(--muted);">Chỉ xem</small>`
                  : ""
              }
            </div>
          </td>
        </tr>`;
        })
        .join("");
    }

    // Cập nhật dropdown nhập kho (ưu tiên danh sách đầy đủ)
    const rcSource = allAdminProducts.length ? allAdminProducts : adminProducts;
    const rcSel = document.getElementById("rcProduct");
    if (rcSel) {
      rcSel.innerHTML = rcSource
        .map((p) => `<option value="${p.id}">${escapeHtml(p.ma_sp)} — ${escapeHtml(p.ten_sp)} (tồn: ${p.so_luong_ton})</option>`)
        .join("");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function revokeModalPreviewUrl() {
  if (pendingModalPreviewUrl) {
    URL.revokeObjectURL(pendingModalPreviewUrl);
    pendingModalPreviewUrl = null;
  }
}

function setProductModalPreviewSrc(src) {
  const imgEl = document.getElementById("pmImagePreview");
  const placeholderEl = document.getElementById("pmImagePlaceholder");
  const clearBtn = document.getElementById("pmImageClearBtn");
  if (!imgEl || !placeholderEl) return;

  if (src) {
    imgEl.src = src;
    imgEl.style.display = "block";
    placeholderEl.style.display = "none";
    if (clearBtn) clearBtn.style.display = "inline-flex";
  } else {
    imgEl.removeAttribute("src");
    imgEl.style.display = "none";
    placeholderEl.style.display = "block";
    if (clearBtn) clearBtn.style.display = pendingModalImageFile ? "inline-flex" : "none";
  }
}

function updateProductModalImagePreview() {
  if (pendingModalImageFile && pendingModalPreviewUrl) {
    setProductModalPreviewSrc(pendingModalPreviewUrl);
    return;
  }
  const urlVal = (document.getElementById("pmImageUrl")?.value || "").trim();
  setProductModalPreviewSrc(urlVal);
}

const MAX_PRODUCT_IMAGE_BYTES = 2 * 1024 * 1024;
const TARGET_PRODUCT_IMAGE_BYTES = 180 * 1024;
const TARGET_BANNER_IMAGE_BYTES = 320 * 1024;

async function compressImageForWeb(file, maxDimension = 960, targetBytes = TARGET_PRODUCT_IMAGE_BYTES, maxBytes = MAX_PRODUCT_IMAGE_BYTES) {
  const rasterTypes = ["image/jpeg", "image/png", "image/webp"];

  // GIF và SVG giữ nguyên định dạng.
  if (!rasterTypes.includes(file.type)) {
    if (file.size > maxBytes) {
      throw new Error("Ảnh GIF hoặc SVG vượt quá giới hạn cho phép.");
    }
    return file;
  }

  if (file.size <= targetBytes) {
    return file;
  }

  const imageUrl = URL.createObjectURL(file);

  try {
    const img = new Image();

    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = () => reject(new Error("Không thể đọc ảnh đã chọn."));
      img.src = imageUrl;
    });

    const canvas = document.createElement("canvas");
    let scale = Math.min(1, maxDimension / Math.max(img.width, img.height));
    let result = null;

    for (let attempt = 0; attempt < 9; attempt++) {
      canvas.width = Math.max(1, Math.round(img.width * scale));
      canvas.height = Math.max(1, Math.round(img.height * scale));

      const ctx = canvas.getContext("2d");
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

      const quality = Math.max(0.45, 0.84 - attempt * 0.05);
      result = await new Promise((resolve) => {
        canvas.toBlob(resolve, "image/webp", quality);
      });

      if (result && result.size <= targetBytes) {
        break;
      }

      scale *= 0.82;
    }

    if (!result || result.size > maxBytes) {
      throw new Error("Không thể nén ảnh xuống dưới giới hạn tải lên.");
    }

    const newName = file.name.replace(/\.[^.]+$/, "") + ".webp";

    return new File([result], newName, {
      type: "image/webp",
      lastModified: Date.now(),
    });
  } finally {
    URL.revokeObjectURL(imageUrl);
  }
}

async function compressProductImage(file) {
  return compressImageForWeb(file, 960, TARGET_PRODUCT_IMAGE_BYTES, MAX_PRODUCT_IMAGE_BYTES);
}

async function compressBannerImage(file) {
  return compressImageForWeb(file, 1600, TARGET_BANNER_IMAGE_BYTES, 5 * 1024 * 1024);
}

async function onProductModalFileChange(event) {
  const input = event.target;
  const file = input.files?.[0];
  const fileNameEl = document.getElementById("pmImageFileName");

  revokeModalPreviewUrl();

  if (!file) {
    pendingModalImageFile = null;
    if (fileNameEl) fileNameEl.textContent = "";
    updateProductModalImagePreview();
    return;
  }

  const allowedExt = /\.(jpg|jpeg|png|webp|gif|svg)$/i;

  if (!allowedExt.test(file.name)) {
    showToast("Chỉ hỗ trợ JPG, PNG, WEBP, GIF hoặc SVG.", "error");
    input.value = "";
    pendingModalImageFile = null;
    return;
  }

  try {
    if (fileNameEl) {
      fileNameEl.textContent = "Đang tối ưu dung lượng ảnh...";
    }

    pendingModalImageFile = await compressProductImage(file);

    pendingModalPreviewUrl = URL.createObjectURL(pendingModalImageFile);

    const originalKB = Math.round(file.size / 1024);
    const finalKB = Math.round(pendingModalImageFile.size / 1024);

    if (fileNameEl) {
      fileNameEl.textContent =
        `Đã chọn: ${pendingModalImageFile.name} (${originalKB}KB → ${finalKB}KB WebP)`;
    }

    setProductModalPreviewSrc(pendingModalPreviewUrl);

  } catch (err) {
    pendingModalImageFile = null;
    input.value = "";

    if (fileNameEl) fileNameEl.textContent = "";

    showToast(err.message || "Không thể xử lý ảnh.", "error");
    updateProductModalImagePreview();
  }
}

function clearProductModalImage() {
  revokeModalPreviewUrl();
  pendingModalImageFile = null;
  const fileEl = document.getElementById("pmImageFile");
  const urlEl = document.getElementById("pmImageUrl");
  const fileNameEl = document.getElementById("pmImageFileName");
  if (fileEl) fileEl.value = "";
  if (urlEl) urlEl.value = "";
  if (fileNameEl) fileNameEl.textContent = "";
  setProductModalPreviewSrc("");
}

function openProductModal(prodId = null) {
  document.getElementById("productForm").reset();
  clearProductModalImage();
  document.getElementById("pmId").value = prodId || "";
  const codeInput = document.getElementById("pmCode");
  if (prodId) {
    const p = findAdminProductById(prodId);
    if (!p) return;
    document.getElementById("prodModalTitle").textContent = "Cập nhật sản phẩm Áo Dài";
    codeInput.value = p.ma_sp;
    codeInput.disabled = true;
    document.getElementById("pmType").value = p.loai_sp;
    document.getElementById("pmName").value = p.ten_sp;
    document.getElementById("pmMaterial").value = p.chat_lieu;
    document.getElementById("pmSize").value = p.kich_co;
    document.getElementById("pmColor").value = p.mau_sac;
    document.getElementById("pmPrice").value = p.gia_ban;
    document.getElementById("pmPurchasePrice").value = p.gia_nhap || 0;
    document.getElementById("pmStock").value = p.so_luong_ton;
    document.getElementById("pmThreshold").value = p.nguong_toi_thieu;
    document.getElementById("pmHex").value = p.mau_hex || "#8b1e24";
    document.getElementById("pmImageUrl").value = p.image_url || "";
    document.getElementById("pmStatus").value = p.trang_thai;
    document.getElementById("pmDesc").value = p.mo_ta || "";
    updateProductModalImagePreview();
  } else {
    document.getElementById("prodModalTitle").textContent = "Thêm sản phẩm Áo Dài mới";
    codeInput.disabled = false;
    updateProductModalImagePreview();
  }
  const fileInput = document.getElementById("pmImageFile");
  if (fileInput) fileInput.value = "";
  document.getElementById("productModal").classList.add("open");
}

function closeProductModal() {
  revokeModalPreviewUrl();
  pendingModalImageFile = null;
  document.getElementById("productModal").classList.remove("open");
}
// ==================== DUPLICATE PRODUCT ====================
function openDuplicateProductModal(prodId) {
  const p = findAdminProductById(prodId);

  if (!p) {
    showToast("Không tìm thấy sản phẩm.", "error");
    return;
  }

  // Mở form thêm sản phẩm mới với thông tin được sao chép
  openProductModal();

  document.getElementById("prodModalTitle").textContent =
    "Nhân bản sản phẩm áo dài";

  // Sao chép thông tin sản phẩm gốc
  document.getElementById("pmType").value = p.loai_sp;
  document.getElementById("pmName").value = p.ten_sp;
  document.getElementById("pmMaterial").value = p.chat_lieu;
  document.getElementById("pmPrice").value = p.gia_ban;
  document.getElementById("pmPurchasePrice").value = p.gia_nhap || 0;
  document.getElementById("pmThreshold").value = p.nguong_toi_thieu;
  document.getElementById("pmHex").value = p.mau_hex || "#8b1e24";
  document.getElementById("pmImageUrl").value = p.image_url || "";
  document.getElementById("pmStatus").value = p.trang_thai;
  document.getElementById("pmDesc").value = p.mo_ta || "";
  updateProductModalImagePreview();

  // Để trống mã sản phẩm mới
  document.getElementById("pmCode").value = "";

  // Cho phép nhập mã mới
  document.getElementById("pmCode").disabled = false;

  // Chọn size và màu mới
  document.getElementById("pmSize").value = "";
  document.getElementById("pmColor").value = "";

  // Số lượng tồn ban đầu bằng 0
  document.getElementById("pmStock").value = 0;

  showToast("Đã sao chép thông tin. Hãy nhập mã, size và màu mới.");
}

async function uploadProductImageFile(file, maSp = "") {
  const formData = new FormData();
  formData.append("image", file);
  if (maSp) formData.append("ma_sp", maSp);
  const res = await fetch("/api/products/upload-image", {
    method: "POST",
    credentials: "same-origin",
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.message || "Không thể tải ảnh sản phẩm lên.");
  }
  return data.image_url;
}

document.getElementById("productForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("pmId").value;
  const submitBtn = document.getElementById("pmSubmitBtn");
  if (submitBtn) submitBtn.disabled = true;

  try {
    let imageUrl = document.getElementById("pmImageUrl").value.trim();
    const maSp = document.getElementById("pmCode").value.trim();
    if (pendingModalImageFile) {
      imageUrl = await uploadProductImageFile(pendingModalImageFile, maSp);
    }

    const payload = {
      ma_sp: maSp,
      loai_sp: document.getElementById("pmType").value.trim(),
      ten_sp: document.getElementById("pmName").value.trim(),
      chat_lieu: document.getElementById("pmMaterial").value.trim(),
      kich_co: document.getElementById("pmSize").value.trim(),
      mau_sac: document.getElementById("pmColor").value.trim(),
      gia_ban: Number(document.getElementById("pmPrice").value),
      gia_nhap: Number(document.getElementById("pmPurchasePrice").value),
      so_luong_ton: Number(document.getElementById("pmStock").value),
      nguong_toi_thieu: Number(document.getElementById("pmThreshold").value),
      mau_hex: document.getElementById("pmHex").value,
      image_url: imageUrl,
      trang_thai: document.getElementById("pmStatus").value,
      mo_ta: document.getElementById("pmDesc").value.trim(),
    };

    if (id) {
      await apiFetch(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Đã cập nhật sản phẩm!");
    } else {
      await apiFetch("/api/products", { method: "POST", body: JSON.stringify(payload) });
      showToast("Đã thêm sản phẩm mới!");
    }
    closeProductModal();
    refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    if (submitBtn) submitBtn.disabled = false;
  }
});

// ==================== FOLDER BATCH IMAGE IMPORT ====================
let isUploadingFolderImages = false;

function clearFolderImageRows() {
  folderImageRows.forEach((row) => {
    if (row.previewUrl) URL.revokeObjectURL(row.previewUrl);
  });
  folderImageRows = [];
}

function resetFolderUploadProgressUI() {
  const wrap = document.getElementById("folderUploadProgressWrap");
  const bar = document.getElementById("folderUploadProgressBar");
  const track = wrap?.querySelector(".folder-progress-track");
  const textEl = document.getElementById("folderUploadProgressText");
  const pctEl = document.getElementById("folderUploadProgressPercent");
  const statsEl = document.getElementById("folderUploadProgressStats");
  const errBox = document.getElementById("folderUploadErrorBox");
  const errList = document.getElementById("folderUploadErrorList");
  const retryBtn = document.getElementById("btnRetryFailedFolderImages");

  if (wrap) wrap.style.display = "none";
  if (bar) {
    bar.style.width = "0%";
    bar.classList.remove("is-done", "is-has-error");
  }
  if (track) track.setAttribute("aria-valuenow", "0");
  if (textEl) textEl.textContent = "Đang chuẩn bị tải ảnh lên...";
  if (pctEl) pctEl.textContent = "0%";
  if (statsEl) statsEl.textContent = "";
  if (errBox) errBox.style.display = "none";
  if (errList) errList.innerHTML = "";
  if (retryBtn) retryBtn.style.display = "none";
}

function updateFolderUploadProgressUI({
  currentIndex = 0,
  total = 0,
  currentFileName = "",
  fileFraction = 0,
  okCount = 0,
  failCount = 0,
  done = false,
}) {
  const wrap = document.getElementById("folderUploadProgressWrap");
  const bar = document.getElementById("folderUploadProgressBar");
  const track = wrap?.querySelector(".folder-progress-track");
  const textEl = document.getElementById("folderUploadProgressText");
  const pctEl = document.getElementById("folderUploadProgressPercent");
  const statsEl = document.getElementById("folderUploadProgressStats");
  if (!wrap || !bar) return;

  wrap.style.display = "block";
  const pct = done
    ? 100
    : total > 0
    ? Math.min(100, Math.max(0, Math.round(((currentIndex + fileFraction) / total) * 100)))
    : 0;

  bar.style.width = `${pct}%`;
  bar.classList.toggle("is-done", done && failCount === 0);
  bar.classList.toggle("is-has-error", failCount > 0);
  if (track) track.setAttribute("aria-valuenow", String(pct));
  if (pctEl) pctEl.textContent = `${pct}%`;

  if (textEl) {
    if (done) {
      textEl.textContent =
        failCount > 0
          ? `Hoàn tất tải lên (${okCount}/${total} ảnh thành công, ${failCount} ảnh lỗi)`
          : `✅ Hoàn tất tải lên ${okCount}/${total} ảnh thành công!`;
    } else {
      const displayIdx = Math.min(total, currentIndex + 1);
      textEl.textContent = `Đang xử lý ảnh ${displayIdx}/${total}: ${currentFileName}`;
    }
  }

  if (statsEl) {
    const remaining = Math.max(0, total - okCount - failCount);
    statsEl.textContent = `Tổng: ${total} ảnh • Thành công: ${okCount} • Lỗi: ${failCount}${
      !done && remaining > 0 ? ` • Còn lại: ${remaining}` : ""
    }`;
  }
}

function renderFolderUploadErrorSummary() {
  const errBox = document.getElementById("folderUploadErrorBox");
  const errList = document.getElementById("folderUploadErrorList");
  const retryBtn = document.getElementById("btnRetryFailedFolderImages");
  if (!errBox || !errList) return;

  const errorRows = folderImageRows.filter((r) => r.status === "error");
  if (!errorRows.length) {
    errBox.style.display = "none";
    errList.innerHTML = "";
    if (retryBtn) retryBtn.style.display = "none";
    return;
  }

  const products = allAdminProducts.length ? allAdminProducts : adminProducts;
  errBox.style.display = "block";
  errList.innerHTML = errorRows
    .map((row) => {
      const prod = products.find((p) => String(p.id) === String(row.matchedProductId));
      const prodLabel = prod ? ` → ${escapeHtml(prod.ma_sp)}` : "";
      const reason = row.errorMessage || row.detailText || row.statusText || "Không rõ nguyên nhân";
      return `<li><strong>${escapeHtml(row.file.name)}</strong>${prodLabel}: ${escapeHtml(reason)}</li>`;
    })
    .join("");

  const retryable = errorRows.some((r) => r.canRetry !== false && r.matchedProductId);
  if (retryBtn) {
    retryBtn.style.display = retryable && !isUploadingFolderImages ? "inline-flex" : "none";
  }
}

async function openFolderImageModal() {
  if (isUploadingFolderImages) return;
  clearFolderImageRows();
  resetFolderUploadProgressUI();
  const folderIn = document.getElementById("folderImageInput");
  const multiIn = document.getElementById("multiImageInput");
  const summaryEl = document.getElementById("folderImageSummary");
  if (folderIn) folderIn.value = "";
  if (multiIn) multiIn.value = "";
  if (summaryEl) summaryEl.textContent = "";
  try {
    const data = await apiFetch("/api/products");
    allAdminProducts = data.products || [];
  } catch (err) {
    if (!allAdminProducts.length) {
      showToast(err.message, "error");
    }
  }
  renderFolderImageTable();
  document.getElementById("folderImageModal").classList.add("open");
}

function closeFolderImageModal() {
  if (isUploadingFolderImages) {
    showToast("Đang tải ảnh lên, vui lòng đợi hoàn tất.", "error");
    return;
  }
  clearFolderImageRows();
  resetFolderUploadProgressUI();
  document.getElementById("folderImageModal").classList.remove("open");
}

function escapeRegexForCode(text) {
  return String(text || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function matchProductForImageFilename(filename, products) {
  const rawBase = String(filename || "").replace(/\.[^.]+$/, "").trim().toUpperCase();
  if (!rawBase) return "";
  const compactBase = rawBase.replace(/[\s_-]+/g, "");
  const sorted = [...(products || [])].sort(
    (a, b) => (b.ma_sp || "").trim().length - (a.ma_sp || "").trim().length
  );

  // Ưu tiên 1: Khớp chính xác mã SP (VD: AD001.jpg, ad001.png, AD 001.webp)
  for (const p of sorted) {
    const code = (p.ma_sp || "").trim().toUpperCase();
    if (!code) continue;
    const compactCode = code.replace(/[\s_-]+/g, "");
    if (rawBase === code || compactBase === compactCode) {
      return p.id;
    }
  }

  // Ưu tiên 2: Khớp theo ranh giới từ/ký tự phân tách (VD: AD001_1.jpg, AD001-do.png, AD001 (2).jpg, mau_AD001.jpg)
  for (const p of sorted) {
    const code = (p.ma_sp || "").trim().toUpperCase();
    if (!code) continue;
    const boundaryRe = new RegExp(`(^|[^A-Z0-9])${escapeRegexForCode(code)}([^A-Z0-9]|$)`);
    if (boundaryRe.test(rawBase)) {
      return p.id;
    }
  }

  // Ưu tiên 3: Khớp tiền tố không nối tiếp bằng chữ số (VD: AD001sen.jpg khớp AD001, nhưng AD0010.jpg không khớp nhầm AD001)
  for (const p of sorted) {
    const code = (p.ma_sp || "").trim().toUpperCase();
    if (!code || code.length < 3) continue;
    const prefixRe = new RegExp(`^${escapeRegexForCode(code)}(?![0-9])`);
    if (prefixRe.test(rawBase)) {
      return p.id;
    }
  }

  return "";
}

function syncFolderDuplicateWarnings() {
  const counts = {};
  folderImageRows.forEach((row) => {
    if (row.selected && row.matchedProductId && row.canRetry !== false) {
      counts[row.matchedProductId] = (counts[row.matchedProductId] || 0) + 1;
    }
  });
  folderImageRows.forEach((row) => {
    if (row.status === "done" || row.status === "error" || row.status === "uploading") return;
    row.isDuplicateTarget = Boolean(
      row.selected && row.matchedProductId && counts[row.matchedProductId] > 1
    );
  });
}

function handleFolderImagesSelected(event) {
  const files = Array.from(event.target?.files || []);
  clearFolderImageRows();
  resetFolderUploadProgressUI();

  const allowedExt = /\.(jpg|jpeg|png|webp|gif|svg)$/i;
  const osJunkNames = /^(thumbs\.db|\.ds_store|desktop\.ini)$/i;
  const products = allAdminProducts.length ? allAdminProducts : adminProducts;

  let skippedOsJunk = 0;
  let invalidFileCount = 0;

  files.forEach((file, idx) => {
    if (osJunkNames.test(file.name)) {
      skippedOsJunk += 1;
      return;
    }

    const matchedId = matchProductForImageFilename(file.name, products);
    const matchedProd = products.find((p) => String(p.id) === String(matchedId));

    let validationErr = "";
    if (!allowedExt.test(file.name)) {
      validationErr = "Định dạng không hỗ trợ (chỉ nhận JPG, PNG, WEBP, GIF, SVG).";
    } else if (file.size === 0) {
      validationErr = "File ảnh bị rỗng (0 KB).";
    } else if (/\.(gif|svg)$/i.test(file.name) && file.size > MAX_PRODUCT_IMAGE_BYTES) {
      validationErr = `Ảnh ${file.name.split(".").pop().toUpperCase()} vượt quá giới hạn 2MB.`;
    }

    if (validationErr) {
      invalidFileCount += 1;
      folderImageRows.push({
        id: idx,
        file,
        relativePath: file.webkitRelativePath || file.name,
        previewUrl: "",
        matchedProductId: matchedId ? String(matchedId) : "",
        selected: false,
        canRetry: false,
        status: "error",
        statusText: "File không hợp lệ",
        errorMessage: validationErr,
        detailText: validationErr,
      });
      return;
    }

    folderImageRows.push({
      id: idx,
      file,
      relativePath: file.webkitRelativePath || file.name,
      previewUrl: URL.createObjectURL(file),
      matchedProductId: matchedId ? String(matchedId) : "",
      selected: Boolean(matchedId),
      canRetry: true,
      status: matchedId ? "ready" : "unmatched",
      statusText: matchedId ? "Khớp mã SP" : "Chưa chọn SP",
      errorMessage: "",
      detailText: matchedProd
        ? `Tự động ghép mã ${matchedProd.ma_sp}`
        : "Chưa tự khớp được mã SP — chọn thủ công",
    });
  });

  syncFolderDuplicateWarnings();

  const summaryEl = document.getElementById("folderImageSummary");
  if (summaryEl) {
    const validRows = folderImageRows.filter((r) => r.canRetry !== false);
    const matchedCount = validRows.filter((r) => r.matchedProductId).length;
    const parts = [];
    if (validRows.length) parts.push(`${validRows.length} ảnh hợp lệ (${matchedCount} tự khớp mã SP)`);
    if (invalidFileCount) parts.push(`${invalidFileCount} file lỗi định dạng/dung lượng`);
    if (skippedOsJunk) parts.push(`bỏ qua ${skippedOsJunk} file hệ thống`);
    summaryEl.textContent = folderImageRows.length
      ? `Đã quét ${parts.join(", ")}.`
      : "Không tìm thấy file ảnh nào trong lựa chọn.";
  }

  renderFolderImageTable();
  renderFolderUploadErrorSummary();
}

function renderFolderImageTable() {
  const wrap = document.getElementById("folderImagePreviewWrap");
  const emptyEl = document.getElementById("folderImageEmpty");
  const tbody = document.getElementById("folderImageBody");
  const uploadBtn = document.getElementById("btnUploadFolderImages");
  const products = allAdminProducts.length ? allAdminProducts : adminProducts;

  syncFolderDuplicateWarnings();

  if (!folderImageRows.length) {
    if (wrap) wrap.style.display = "none";
    if (emptyEl) emptyEl.style.display = "block";
    if (uploadBtn) uploadBtn.disabled = true;
    return;
  }

  if (wrap) wrap.style.display = "block";
  if (emptyEl) emptyEl.style.display = "none";

  tbody.innerHTML = folderImageRows
    .map((row, idx) => {
      const opts = `<option value="">-- Chọn sản phẩm --</option>` +
        products
          .map(
            (p) =>
              `<option value="${p.id}" ${String(p.id) === String(row.matchedProductId) ? "selected" : ""}>${escapeHtml(p.ma_sp)} — ${escapeHtml(p.ten_sp)}</option>`
          )
          .join("");
      const badgeCls =
        row.status === "done"
          ? "badge-ok"
          : row.status === "error"
          ? "badge-err"
          : row.status === "uploading"
          ? "badge-info"
          : row.matchedProductId
          ? "badge-info"
          : "badge-warn";
      const rowCls =
        row.status === "error"
          ? "folder-row-error"
          : row.status === "done"
          ? "folder-row-done"
          : "";
      const thumbHtml = row.previewUrl
        ? `<img class="folder-img-thumb" src="${row.previewUrl}" alt="${escapeHtml(row.file.name)}" />`
        : `<div class="folder-img-thumb" style="display:grid;place-items:center;background:#f8d7da;color:#842029;font-size:11px;font-weight:700;">LỖI</div>`;
      const detailMsg = row.errorMessage || row.detailText || "";
      const dupMsg = row.isDuplicateTarget
        ? `<div class="folder-row-detail" style="color:var(--warning);">⚠️ Trùng sản phẩm với ảnh khác (ảnh sau sẽ ghi đè)</div>`
        : "";
      const detailCls =
        row.status === "error" ? "err" : row.status === "done" ? "ok" : "";
      const disableCtrl = isUploadingFolderImages || row.canRetry === false;

      return `
        <tr class="${rowCls}">
          <td><input type="checkbox" ${row.selected ? "checked" : ""} ${disableCtrl ? "disabled" : ""} onchange="onFolderRowCheck(${idx}, this.checked)" /></td>
          <td>${thumbHtml}</td>
          <td>
            <div style="font-weight:600;font-size:13px;">${escapeHtml(row.file.name)}</div>
            <small style="color:var(--muted);">${escapeHtml(row.relativePath)} (${Math.max(0, Math.round(row.file.size / 1024))} KB)</small>
          </td>
          <td>
            <select ${disableCtrl ? "disabled" : ""} onchange="onFolderRowProductChange(${idx}, this.value)" style="width:100%;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px;">
              ${opts}
            </select>
          </td>
          <td>
            <span class="badge ${badgeCls}">${escapeHtml(row.statusText)}</span>
            ${detailMsg ? `<div class="folder-row-detail ${detailCls}">${escapeHtml(detailMsg)}</div>` : ""}
            ${dupMsg}
          </td>
        </tr>
      `;
    })
    .join("");

  updateFolderUploadButtonState();
}

function updateFolderUploadButtonState() {
  const uploadBtn = document.getElementById("btnUploadFolderImages");
  if (!uploadBtn) return;
  if (isUploadingFolderImages) {
    uploadBtn.disabled = true;
    uploadBtn.textContent = "⏳ Đang tải ảnh lên...";
    return;
  }
  const readyCount = folderImageRows.filter(
    (r) => r.selected && r.matchedProductId && r.canRetry !== false
  ).length;
  uploadBtn.disabled = readyCount === 0;
  uploadBtn.textContent =
    readyCount > 0 ? `⬆️ Tải lên & Cập nhật (${readyCount} ảnh)` : "⬆️ Tải lên & Cập nhật ảnh";
}

function onFolderRowCheck(idx, checked) {
  if (!folderImageRows[idx] || folderImageRows[idx].canRetry === false) return;
  folderImageRows[idx].selected = checked;
  renderFolderImageTable();
}

function onFolderRowProductChange(idx, prodId) {
  const row = folderImageRows[idx];
  if (!row || row.canRetry === false) return;
  const products = allAdminProducts.length ? allAdminProducts : adminProducts;
  const prod = products.find((p) => String(p.id) === String(prodId));
  row.matchedProductId = prodId;
  row.selected = Boolean(prodId);
  row.status = prodId ? "ready" : "unmatched";
  row.statusText = prodId ? "Sẵn sàng" : "Chưa chọn SP";
  row.errorMessage = "";
  row.detailText = prod ? `Sẵn sàng gán cho ${prod.ma_sp}` : "Vui lòng chọn sản phẩm để gán";
  renderFolderImageTable();
  renderFolderUploadErrorSummary();
}

function toggleAllFolderImageRows(checked) {
  if (isUploadingFolderImages) return;
  folderImageRows.forEach((row) => {
    row.selected = checked && Boolean(row.matchedProductId) && row.canRetry !== false;
  });
  renderFolderImageTable();
}

function uploadSingleProductImageWithProgress(productId, file, onProgress) {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append("image", file);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/products/${productId}/image`, true);
    xhr.withCredentials = true;

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && evt.total > 0 && typeof onProgress === "function") {
        onProgress(evt.loaded / evt.total);
      }
    };

    xhr.onload = () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        data = {};
      }

      if (xhr.status >= 200 && xhr.status < 300 && data.success) {
        resolve(data);
        return;
      }

      const fallbackMsg =
        xhr.status === 413
          ? "File ảnh vượt quá giới hạn dung lượng máy chủ."
          : xhr.status === 401
          ? "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại."
          : xhr.status === 403
          ? "Bạn không có quyền cập nhật ảnh sản phẩm."
          : xhr.status === 404
          ? "Không tìm thấy sản phẩm trong hệ thống."
          : `Máy chủ trả về lỗi HTTP ${xhr.status}`;

      reject(new Error(data.message || fallbackMsg));
    };

    xhr.onerror = () => {
      reject(new Error("Mất kết nối mạng hoặc không thể gửi ảnh tới máy chủ."));
    };

    xhr.ontimeout = () => {
      reject(new Error("Hết thời gian chờ khi tải ảnh lên."));
    };

    xhr.send(formData);
  });
}

async function uploadSelectedFolderImages(onlyRetry = false) {
  if (isUploadingFolderImages) return;

  const targets = folderImageRows.filter((r) =>
    onlyRetry
      ? r.status === "error" && r.canRetry !== false && Boolean(r.matchedProductId)
      : r.selected && Boolean(r.matchedProductId) && r.canRetry !== false
  );

  if (!targets.length) {
    showToast("Vui lòng chọn ít nhất 1 ảnh hợp lệ đã gán sản phẩm.", "error");
    return;
  }

  isUploadingFolderImages = true;
  const retryBtn = document.getElementById("btnRetryFailedFolderImages");
  if (retryBtn) retryBtn.style.display = "none";
  updateFolderUploadButtonState();

  const total = targets.length;
  let okCount = 0;
  let failCount = 0;

  updateFolderUploadProgressUI({
    currentIndex: 0,
    total,
    currentFileName: targets[0].file.name,
    fileFraction: 0,
    okCount: 0,
    failCount: 0,
    done: false,
  });

  try {
    for (let i = 0; i < targets.length; i++) {
      const row = targets[i];
      row.status = "uploading";
      row.statusText = "Đang xử lý...";
      row.errorMessage = "";
      row.detailText = "Đang kiểm tra & tối ưu dung lượng ảnh...";
      renderFolderImageTable();

      updateFolderUploadProgressUI({
        currentIndex: i,
        total,
        currentFileName: row.file.name,
        fileFraction: 0.1,
        okCount,
        failCount,
        done: false,
      });

      try {
        const origKB = Math.max(1, Math.round(row.file.size / 1024));
        const compressedFile = await compressProductImage(row.file);
        const finalKB = Math.max(1, Math.round(compressedFile.size / 1024));

        row.statusText = "Đang tải lên...";
        row.detailText =
          compressedFile !== row.file
            ? `Đã nén ${origKB} KB → ${finalKB} KB, đang gửi...`
            : `Đang gửi (${finalKB} KB)...`;
        renderFolderImageTable();

        const resData = await uploadSingleProductImageWithProgress(
          row.matchedProductId,
          compressedFile,
          (fraction) => {
            updateFolderUploadProgressUI({
              currentIndex: i,
              total,
              currentFileName: row.file.name,
              fileFraction: 0.15 + 0.85 * fraction,
              okCount,
              failCount,
              done: false,
            });
          }
        );

        row.status = "done";
        row.statusText = "Đã cập nhật";
        row.errorMessage = "";
        row.detailText =
          resData.message ||
          (compressedFile !== row.file
            ? `Hoàn tất (đã nén ${origKB} KB → ${finalKB} KB)`
            : "Đã tải ảnh thành công");
        row.selected = false;
        okCount += 1;
      } catch (err) {
        const reason = err?.message || "Lỗi không xác định khi tải ảnh.";
        row.status = "error";
        row.statusText = "Lỗi tải lên";
        row.errorMessage = reason;
        row.detailText = reason;
        row.selected = true;
        failCount += 1;
      }

      updateFolderUploadProgressUI({
        currentIndex: i + 1,
        total,
        currentFileName: row.file.name,
        fileFraction: 0,
        okCount,
        failCount,
        done: false,
      });
      renderFolderImageTable();
      renderFolderUploadErrorSummary();
    }

    updateFolderUploadProgressUI({
      currentIndex: total,
      total,
      currentFileName: "",
      fileFraction: 0,
      okCount,
      failCount,
      done: true,
    });

    if (okCount > 0) {
      showToast(
        `Đã cập nhật thành công ${okCount}/${total} ảnh sản phẩm!${
          failCount ? ` (${failCount} ảnh lỗi — xem chi tiết bên dưới)` : ""
        }`,
        failCount ? "error" : "success"
      );
      await refreshAdminData();
      await loadStoreProducts();
    } else if (failCount > 0) {
      showToast(`Tất cả ${failCount} ảnh đều tải lên thất bại. Vui lòng xem chi tiết lỗi.`, "error");
    }
  } finally {
    isUploadingFolderImages = false;
    renderFolderImageTable();
    renderFolderUploadErrorSummary();
    updateFolderUploadButtonState();
  }
}

function retryFailedFolderImages() {
  uploadSelectedFolderImages(true);
}

async function deleteProduct(id) {
  if (!confirm("Bạn có chắc muốn xóa sản phẩm này?")) return;
  try {
    await apiFetch(`/api/products/${id}`, { method: "DELETE" });
    showToast("Đã xóa sản phẩm.");
    refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}


// ==================== STOCK RECEIPTS ====================

// XÓA PHIẾU NHẬP KHO
async function deleteReceipt(receiptId) {
  const confirmed = confirm(
    "Bạn có chắc chắn muốn xóa phiếu nhập kho này?\n" +
    "Số lượng tồn kho sẽ được hoàn tác."
  );

  if (!confirmed) return;

  try {
    const data = await apiFetch(
      `/api/stock-receipts/${receiptId}`,
      {
        method: "DELETE"
      }
    );

    showToast(data.message || "Đã xóa phiếu nhập thành công!");

    // Tải lại danh sách phiếu nhập
    await loadReceipts();

    // Cập nhật dữ liệu kho và cửa hàng
    await refreshAdminData();
    await loadStoreProducts();

  } catch (err) {
    showToast(err.message, "error");
  }
}


// ==================== HIỂN THỊ LỊCH SỬ PHIẾU NHẬP ====================

async function loadReceipts() {
  try {
    // Lấy giá trị bộ lọc
    const supplier = document
      .getElementById("receiptSupplierFilter")
      .value.trim();

    const fromDate = document
      .getElementById("receiptFromDate")
      .value;

    const toDate = document
      .getElementById("receiptToDate")
      .value;

    // Tạo tham số tìm kiếm
    const params = new URLSearchParams();

    if (supplier) {
      params.append("nha_cung_cap", supplier);
    }

    if (fromDate) {
      params.append("from_date", fromDate);
    }

    if (toDate) {
      params.append("to_date", toDate);
    }

    // Gọi API lấy danh sách phiếu nhập
    const url = "/api/stock-receipts?" + params.toString();
    const data = await apiFetch(url);

    const tbody = document.getElementById("receiptsBody");
    const summaryBar = document.getElementById("receiptsSummaryBar");
    const rows = data.receipts || [];
    const summary = data.summary || {};

    if (summaryBar) {
      if (rows.length) {
        const totalQty = summary.total_quantity ?? rows.reduce((s, r) => s + Number(r.so_luong_nhap || 0), 0);
        const totalAmt = summary.total_amount ?? rows.reduce((s, r) => s + Number(r.tong_tien || 0), 0);
        summaryBar.style.display = "grid";
        summaryBar.innerHTML = `
          <div class="admin-mini-stat">
            <div class="admin-mini-stat-label">Số phiếu nhập hiển thị</div>
            <div class="admin-mini-stat-value">${summary.total_receipts ?? rows.length} phiếu</div>
          </div>
          <div class="admin-mini-stat">
            <div class="admin-mini-stat-label">Tổng số lượng đã nhập</div>
            <div class="admin-mini-stat-value" style="color:var(--success);">+${totalQty} sản phẩm</div>
          </div>
          <div class="admin-mini-stat">
            <div class="admin-mini-stat-label">Tổng giá trị nhập kho</div>
            <div class="admin-mini-stat-value">${fmtMoney(totalAmt)}</div>
          </div>
        `;
      } else {
        summaryBar.style.display = "none";
        summaryBar.innerHTML = "";
      }
    }

    // Không có dữ liệu
    if (!rows.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="8" class="empty-state">
            Không tìm thấy phiếu nhập kho phù hợp.
          </td>
        </tr>`;
      return;
    }

    // Hiển thị danh sách phiếu nhập
    tbody.innerHTML = rows
      .map(
        (r) => `
        <tr>
          <td>
            <span class="ref-code-pill">📦 ${escapeHtml(r.ma_phieu)}</span>
          </td>

          <td>${escapeHtml(r.ngay_nhap)}</td>

          <td><strong>${escapeHtml(r.nha_cung_cap)}</strong></td>

          <td>
            <span class="badge badge-info">${escapeHtml(r.ma_sp)}</span>
            <span style="margin-left:4px;">${escapeHtml(r.ten_sp)}</span>
            ${r.ghi_chu ? `<div style="font-size:11.5px;color:var(--muted);margin-top:2px;">📝 ${escapeHtml(r.ghi_chu)}</div>` : ""}
          </td>

          <td style="text-align:right;"><span class="delta-pill plus">+${r.so_luong_nhap}</span></td>

          <td style="text-align:right;">${fmtMoney(r.don_gia_nhap)}</td>
          <td style="text-align:right;"><strong style="color:var(--crimson);">${fmtMoney(r.tong_tien)}</strong></td>
          <td>
            ${
              hasPerm("manage_inventory")
                ? `<button type="button" class="btn btn-danger btn-sm" onclick="deleteStockReceipt(${Number(r.id)}, '${escapeHtml(r.ma_phieu)}')">🗑 Xóa</button>`
                : `<small style="color:var(--muted);">Chỉ xem</small>`
            }
          </td>
        </tr>`
      )
      .join("");

  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteStockReceipt(receiptId, maPhieu = "") {
  const label = maPhieu ? `"${maPhieu}"` : `#${receiptId}`;
  if (!confirm(`Bạn có chắc muốn xóa phiếu nhập kho ${label}? Số lượng nhập của phiếu này sẽ được trừ lại khỏi tồn kho.`)) {
    return;
  }
  try {
    const data = await apiFetch(`/api/stock-receipts/${receiptId}`, { method: "DELETE" });
    showToast(data.message || "Đã xóa phiếu nhập kho!");
    refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

window.deleteReceipt = deleteStockReceipt;

// ==================== SỰ KIỆN TÌM KIẾM PHIẾU NHẬP ====================
document.getElementById("btnFilterReceipts")
  .addEventListener("click", loadReceipts);


// ==================== SỰ KIỆN XÓA BỘ LỌC ====================

document.getElementById("btnResetReceiptFilter")
  .addEventListener("click", () => {

    document.getElementById("receiptSupplierFilter").value = "";
    document.getElementById("receiptFromDate").value = "";
    document.getElementById("receiptToDate").value = "";

    loadReceipts();
  });


// ==================== THÊM PHIẾU NHẬP KHO ====================

document.getElementById("receiptForm")
  .addEventListener("submit", async (e) => {
    e.preventDefault();

    try {
      await apiFetch("/api/stock-receipts", {
        method: "POST",
        body: JSON.stringify({
          ma_phieu: document.getElementById("rcMaPhieu").value.trim(),
          nha_cung_cap: document.getElementById("rcNcc").value.trim(),
          product_id: Number(document.getElementById("rcProduct").value),
          so_luong_nhap: Number(document.getElementById("rcQty").value),
          don_gia_nhap: Number(document.getElementById("rcPrice").value),
          ghi_chu: document.getElementById("rcNote").value.trim(),
        }),
      });

      document.getElementById("receiptForm").reset();

      showToast("Tạo phiếu nhập thành công và đã cộng tồn kho!");

      await loadReceipts();
      await refreshAdminData();
      await loadStoreProducts();

    } catch (err) {
      showToast(err.message, "error");
    }
  });

// ==================== ADMIN ORDERS ====================
let adminOrdersCache = [];
let posCustomersCache = [];

async function loadAdminOrders() {
  const status = document.getElementById("orderStatusFilter").value;
  const q = (document.getElementById("adminOrderSearch")?.value || "").trim();
  const channel = document.getElementById("orderChannelFilter")?.value || "";
  const fromDate = document.getElementById("orderFromDate")?.value || "";
  const toDate = document.getElementById("orderToDate")?.value || "";
  try {
        const params = new URLSearchParams();
    params.set("status", status);
    if (q) params.set("q", q);
    if (channel) params.set("channel", channel);
    if (fromDate) params.set("from_date", fromDate);
    if (toDate) params.set("to_date", toDate);
    const data = await apiFetch(`/api/orders?${params.toString()}`);
    ["pendingOrdersBadge", "pendingOrdersTabBadge"].forEach((badgeId) => {
      const badge = document.getElementById(badgeId);
      if (badge) {
        badge.textContent = data.pending_count || 0;
        badge.style.display = Number(data.pending_count) > 0 ? "inline-block" : "none";
      }
    });
  const rows = data.orders || [];
    adminOrdersCache = rows;
    const tbody = document.getElementById("adminOrdersBody");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-state">Không tìm thấy đơn hàng nào.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map(
        (o) => `
        <tr>
          <td>
            <button type="button" class="link-btn" style="font-weight:700;color:var(--crimson);padding:0;" onclick="openAdminOrderDetail(${o.id})">
              ${escapeHtml(o.ma_don_hang)}
            </button><br/>
            <span class="badge ${o.kenh_ban === "Online" ? "badge-purple" : "badge-info"}">${escapeHtml(o.kenh_ban)}</span>
            <div style="font-size:11px;color:var(--muted);margin-top:3px;">${escapeHtml(o.ngay_dat)}</div>
          </td>
          <td>
            <strong>${escapeHtml(o.ten_khach_hang)}</strong><br/>
            <small>${escapeHtml(o.so_dien_thoai_nhan)}</small><br/>
            <small style="color:var(--muted);">${escapeHtml(o.dia_chi_giao)}</small>
          </td>
          <td>
            ${(o.items || [])
              .map((it) => `<div>• ${escapeHtml(it.ten_sp)} <span class="badge badge-info" style="font-size:10px;">Size ${escapeHtml(it.kich_co)}</span> <strong>x${it.so_luong}</strong></div>`)
              .join("")}
            ${o.ghi_chu ? `<small style="color:var(--muted);">Ghi chú: ${escapeHtml(o.ghi_chu)}</small>` : ""}
          </td>
          <td>
            <strong style="color:var(--crimson);">${fmtMoney(o.thanh_toan)}</strong><br/>
            ${o.giam_gia > 0 ? `<small style="color:var(--success);">Giảm ${fmtMoney(o.giam_gia)}</small><br/>` : ""}
            <small style="color:var(--muted);">${escapeHtml(o.phuong_thuc_tt)}</small>
          </td>
          <td>${statusBadge(o.trang_thai)}</td>
          <td>
            <div style="display:flex;flex-direction:column;gap:6px;">
              <select onchange="updateOrderStatus(${o.id}, this.value)" style="padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px;">
                ${ORDER_STATUSES.map(
                  (st) => `<option value="${escapeHtml(st)}" ${st === o.trang_thai ? "selected" : ""}>${escapeHtml(st)}</option>`
                ).join("")}
              </select>
              <div style="display:flex;gap:6px;">
                <button type="button" class="btn btn-outline btn-sm" onclick="openAdminOrderDetail(${o.id})">🔍 Chi tiết</button>
                <button type="button" class="btn btn-outline btn-sm" onclick="printOrderInvoice(${o.id})">🖨️ In hóa đơn</button>
              </div>
            </div>
          </td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function printOrderInvoice(orderId) {
  let order = adminOrdersCache.find((x) => x.id === orderId) || trackedOrdersCache.find((x) => x.id === orderId);
  if (!order) {
    try {
      const data = await apiFetch(`/api/orders/${orderId}`);
      if (data && data.order) order = data.order;
    } catch (err) {
      showToast(err.message, "error");
      return;
    }
  }
  if (!order) return;

  const printArea = document.getElementById("printInvoiceArea");
  if (!printArea) return;

  const itemsRows = (order.items || [])
    .map(
      (it, idx) => `
      <tr>
        <td style="text-align:center;">${idx + 1}</td>
        <td>
          <strong>${escapeHtml(it.ten_sp)}</strong><br/>
          <small>${escapeHtml(it.ma_sp)} • Size ${escapeHtml(it.kich_co)}${it.mau_sac ? ` • ${escapeHtml(it.mau_sac)}` : ""}</small>
        </td>
        <td style="text-align:center;">${it.so_luong}</td>
        <td style="text-align:right;">${fmtMoney(it.don_gia)}</td>
        <td style="text-align:right;">${fmtMoney(it.thanh_tien)}</td>
      </tr>`
    )
    .join("");

  printArea.innerHTML = `
    <div class="invoice-header">
      <div class="invoice-store-name">TIỆM ÁO DÀI DI SẢN</div>
      <div style="font-size:12px;">128 Lê Lợi, Phường Phú Hội, TP. Huế • Hotline: 0905 888 999</div>
      <div class="invoice-title">HÓA ĐƠN BÁN LẺ</div>
      <div style="font-size:13px;">Mã đơn: <strong>${escapeHtml(order.ma_don_hang)}</strong> • Ngày: ${escapeHtml(order.ngay_dat || "-")}</div>
    </div>
    <div class="invoice-meta">
      <div>
        <div><strong>Khách hàng:</strong> ${escapeHtml(order.ten_khach_hang || "-")}</div>
        <div><strong>Điện thoại:</strong> ${escapeHtml(order.so_dien_thoai_nhan || "-")}</div>
        <div><strong>Địa chỉ:</strong> ${escapeHtml(order.dia_chi_giao || "-")}</div>
      </div>
      <div>
        <div><strong>Kênh bán:</strong> ${escapeHtml(order.kenh_ban || "-")}</div>
        <div><strong>Thanh toán:</strong> ${escapeHtml(order.phuong_thuc_tt || "-")}</div>
        <div><strong>Trạng thái:</strong> ${escapeHtml(order.trang_thai || "-")}</div>
      </div>
    </div>
    <table class="invoice-table">
      <thead>
        <tr>
          <th style="width:40px;text-align:center;">STT</th>
          <th>Tên sản phẩm</th>
          <th style="width:55px;text-align:center;">SL</th>
          <th style="width:110px;text-align:right;">Đơn giá</th>
          <th style="width:120px;text-align:right;">Thành tiền</th>
        </tr>
      </thead>
      <tbody>${itemsRows}</tbody>
    </table>
    <div class="invoice-summary">
      <div class="invoice-summary-row"><span>Tạm tính:</span><span>${fmtMoney(order.tong_tien)}</span></div>
      ${order.phi_ship > 0 ? `<div class="invoice-summary-row"><span>Phí vận chuyển:</span><span>${fmtMoney(order.phi_ship)}</span></div>` : ""}
      ${order.giam_gia > 0 ? `<div class="invoice-summary-row"><span>Giảm giá:</span><span>- ${fmtMoney(order.giam_gia)}</span></div>` : ""}
      <div class="invoice-summary-row invoice-summary-total"><span>TỔNG THANH TOÁN:</span><span>${fmtMoney(order.thanh_toan)}</span></div>
    </div>
    ${order.ghi_chu ? `<div style="margin-top:10px;font-size:12px;"><strong>Ghi chú:</strong> ${escapeHtml(order.ghi_chu)}</div>` : ""}
    <div class="invoice-footer">
      Cảm ơn Quý khách đã tin tưởng và đồng hành cùng Tiệm Áo Dài Di Sản!
    </div>
  `;
  window.print();
}

async function openAdminOrderDetail(orderId) {
  let order = adminOrdersCache.find((x) => x.id === orderId);
  try {
    const data = await apiFetch(`/api/orders/${orderId}`);
    if (data && data.order) order = data.order;
  } catch (err) {
    if (!order) {
      showToast(err.message, "error");
      return;
    }
  }
  if (!order) return;
  const historyHtml = (order.lich_su_trang_thai || [])
    .map(
      (h) => `
      <tr>
        <td>${escapeHtml(h.trang_thai_cu || "Khởi tạo")}</td>
        <td>${escapeHtml(h.trang_thai_moi || "")}</td>
        <td>${escapeHtml(h.nguoi_thuc_hien || "Khách hàng")}</td>
        <td>${escapeHtml(h.thoi_gian || "")}</td>
        <td>${escapeHtml(h.ghi_chu || "")}</td>
      </tr>`
    )
    .join("");
  const itemsHtml = (order.items || [])
    .map(
      (it, idx) => `
      <tr>
        <td>${idx + 1}</td>
        <td><strong>${escapeHtml(it.ten_sp)}</strong><br/><small style="color:var(--muted);">${escapeHtml(it.ma_sp)} • Size ${escapeHtml(it.kich_co)} • ${escapeHtml(it.mau_sac)}</small></td>
        <td style="text-align:right;">${fmtMoney(it.don_gia)}</td>
        <td style="text-align:center;">${it.so_luong}</td>
        <td style="text-align:right;"><strong>${fmtMoney(it.thanh_tien)}</strong></td>
      </tr>`
    )
    .join("");

  document.getElementById("adminOrderDetailContent").innerHTML = `
    <h3 style="margin-bottom:10px;">Chi tiết đơn hàng <span style="color:var(--crimson);">${escapeHtml(order.ma_don_hang)}</span></h3>
    <div class="admin-order-meta-grid">
      <div>
        <div><strong>Khách hàng:</strong> ${escapeHtml(order.ten_khach_hang || "-")}</div>
        <div><strong>SĐT:</strong> ${escapeHtml(order.so_dien_thoai_nhan || "-")}</div>
        <div><strong>Địa chỉ:</strong> ${escapeHtml(order.dia_chi_giao || "-")}</div>
      </div>
      <div>
        <div><strong>Ngày đặt:</strong> ${escapeHtml(order.ngay_dat || "-")}</div>
        <div><strong>Kênh bán:</strong> ${escapeHtml(order.kenh_ban || "-")}</div>
        <div><strong>Thanh toán:</strong> ${escapeHtml(order.phuong_thuc_tt || "-")}</div>
        <div><strong>Trạng thái:</strong> ${statusBadge(order.trang_thai)}</div>
      </div>
      ${order.ghi_chu ? `<div style="grid-column:1 / -1;"><strong>Ghi chú:</strong> ${escapeHtml(order.ghi_chu)}</div>` : ""}
      ${order.goi_qua ? `<div style="grid-column:1 / -1;"><strong>🎁 Gói quà:</strong> Có${order.loi_chuc_thiep ? ` — "${escapeHtml(order.loi_chuc_thiep)}"` : ""}</div>` : ""}
    </div>
    <div class="table-wrap" style="border:1px solid var(--border);border-radius:10px;margin-bottom:12px;">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Sản phẩm</th>
            <th style="text-align:right;">Đơn giá</th>
            <th style="text-align:center;">SL</th>
            <th style="text-align:right;">Thành tiền</th>
          </tr>
        </thead>
        <tbody>${itemsHtml || '<tr><td colspan="5" class="empty-state">Không có sản phẩm.</td></tr>'}</tbody>
      </table>
    </div>
        <h4 style="margin:16px 0 8px;">Lịch sử trạng thái đơn hàng</h4>
    <div class="table-wrap" style="border:1px solid var(--border);border-radius:10px;margin-bottom:12px;">
      <table>
        <thead>
          <tr>
            <th>Trạng thái cũ</th>
            <th>Trạng thái mới</th>
            <th>Người thực hiện</th>
            <th>Thời gian</th>
            <th>Ghi chú</th>
          </tr>
        </thead>
        <tbody>
          ${historyHtml || '<tr><td colspan="5" class="empty-state">Chưa có lịch sử thay đổi trạng thái.</td></tr>'}
        </tbody>
      </table>
    </div>
    <div style="display:flex;flex-direction:column;gap:4px;align-items:flex-end;font-size:14px;">
      <div>Tạm tính: <strong>${fmtMoney(order.tong_tien)}</strong></div>
      ${order.phi_ship > 0 ? `<div>Phí ship: <strong>${fmtMoney(order.phi_ship)}</strong></div>` : ""}
      ${order.giam_gia > 0 ? `<div style="color:var(--success);">Giảm giá${order.ma_giam_gia ? ` (${escapeHtml(order.ma_giam_gia)})` : ""}: <strong>- ${fmtMoney(order.giam_gia)}</strong></div>` : ""}
      <div style="font-size:17px;color:var(--crimson);">Tổng thanh toán: <strong>${fmtMoney(order.thanh_toan)}</strong></div>
    </div>
    <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px;">
      <button type="button" class="btn btn-outline" onclick="printOrderInvoice(${order.id})">🖨️ In hóa đơn</button>
      <button type="button" class="btn btn-primary" onclick="closeAdminOrderDetail()">Đóng</button>
    </div>
  `;
  document.getElementById("adminOrderDetailModal").classList.add("open");
}

function closeAdminOrderDetail() {
  document.getElementById("adminOrderDetailModal").classList.remove("open");
}

async function openPosOrderModal(customerId = null) {
  document.getElementById("posOrderForm").reset();
  document.getElementById("posCustomerName").value = "Khách lẻ";
  document.getElementById("posAddress").value = "Mua tại cửa hàng";
  document.getElementById("posDiscount").value = "0";
  document.getElementById("posOrderItemsBody").innerHTML = "";

  try {
    const [prodData, custData] = await Promise.all([
      apiFetch("/api/products"),
      apiFetch("/api/customers"),
    ]);
    adminProducts = prodData.products || adminProducts;
    posCustomersCache = custData.customers || [];

    const custSel = document.getElementById("posCustomerId");
    custSel.innerHTML = `<option value="">-- Khách lẻ / Nhập mới --</option>` +
      posCustomersCache
        .map((c) => `<option value="${c.id}">${escapeHtml(c.ho_ten)} (${escapeHtml(c.so_dien_thoai || "Chưa có SĐT")})</option>`)
        .join("");
  } catch (err) {
    showToast(err.message, "error");
  }

  addPosOrderRow();

  // Tu dong chon khach hang neu mo tu ho so khach hang
  if (customerId !== null) {
    const custSel = document.getElementById("posCustomerId");
    custSel.value = String(customerId);
    onPosCustomerSelect();
  }

  document.getElementById("posOrderModal").classList.add("open");
}

function closePosOrderModal() {
  document.getElementById("posOrderModal").classList.remove("open");
}

function onPosCustomerSelect() {
  const cid = Number(document.getElementById("posCustomerId").value);
  const cust = posCustomersCache.find((c) => c.id === cid);
  if (cust) {
    document.getElementById("posCustomerName").value = cust.ho_ten || "";
    document.getElementById("posCustomerPhone").value = cust.so_dien_thoai || "";
    document.getElementById("posAddress").value = cust.dia_chi || "Mua tại cửa hàng";
  } else {
    document.getElementById("posCustomerName").value = "Khách lẻ";
    document.getElementById("posCustomerPhone").value = "";
    document.getElementById("posAddress").value = "Mua tại cửa hàng";
  }
}

function addPosOrderRow() {
  const tbody = document.getElementById("posOrderItemsBody");
  const available = (adminProducts || []).filter(
    (p) => p.trang_thai === "Đang kinh doanh" && Number(p.so_luong_ton) > 0
  );
  const optsHtml = `<option value="">-- Chọn sản phẩm áo dài --</option>` +
    available
      .map(
        (p) =>
          `<option value="${p.id}">${escapeHtml(p.ma_sp)} - ${escapeHtml(p.ten_sp)} (Size ${escapeHtml(p.kich_co)}, ${fmtMoney(p.gia_ban)}, Tồn: ${p.so_luong_ton})</option>`
      )
      .join("");

  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td><select class="pos-prod-select" style="width:100%;padding:6px;border:1px solid var(--border);border-radius:8px;" onchange="recalcPosOrderTotal()">${optsHtml}</select></td>
    <td><input class="pos-qty-input" type="number" min="1" value="1" oninput="recalcPosOrderTotal()" style="width:80px;padding:6px;border:1px solid var(--border);border-radius:8px;" /></td>
    <td class="pos-line-total" style="text-align:right;font-weight:600;">0 ₫</td>
    <td style="text-align:center;"><button type="button" class="btn btn-outline btn-sm" onclick="removePosOrderRow(this)">×</button></td>
  `;
  tbody.appendChild(tr);
  recalcPosOrderTotal();
}

function removePosOrderRow(btn) {
  const tbody = document.getElementById("posOrderItemsBody");
  if (tbody.querySelectorAll("tr").length <= 1) return;
  btn.closest("tr").remove();
  recalcPosOrderTotal();
}

function recalcPosOrderTotal() {
  const rows = document.querySelectorAll("#posOrderItemsBody tr");
  let subtotal = 0;
  rows.forEach((tr) => {
    const pid = Number(tr.querySelector(".pos-prod-select").value);
    const qtyEl = tr.querySelector(".pos-qty-input");
    const qty = Math.max(0, parseInt(qtyEl.value || "0", 10) || 0);
    const prod = (adminProducts || []).find((p) => p.id === pid);
    const lineCell = tr.querySelector(".pos-line-total");
    if (prod) {
      qtyEl.max = prod.so_luong_ton;
      const lineTotal = Number(prod.gia_ban) * qty;
      lineCell.textContent = fmtMoney(lineTotal);
      subtotal += lineTotal;
    } else {
      qtyEl.removeAttribute("max");
      lineCell.textContent = "0 ₫";
    }
  });
  const discount = Math.max(0, Number(document.getElementById("posDiscount").value || 0));
  const total = Math.max(0, subtotal - discount);
  document.getElementById("posSubtotalText").textContent = fmtMoney(subtotal);
  document.getElementById("posTotalText").textContent = fmtMoney(total);
}

async function submitPosOrder(event) {
  event.preventDefault();
  const rows = document.querySelectorAll("#posOrderItemsBody tr");
  const items = [];
  const seen = new Set();

  for (const tr of rows) {
    const pid = Number(tr.querySelector(".pos-prod-select").value);
    const qty = parseInt(tr.querySelector(".pos-qty-input").value, 10);
    if (!pid) {
      showToast("Vui lòng chọn đầy đủ sản phẩm hoặc xóa dòng trống.", "error");
      return;
    }
    if (seen.has(pid)) {
      showToast("Sản phẩm bị trùng dòng trong đơn. Vui lòng tăng số lượng.", "error");
      return;
    }
    if (!Number.isInteger(qty) || qty <= 0) {
      showToast("Số lượng sản phẩm phải lớn hơn 0.", "error");
      return;
    }
    seen.add(pid);
    items.push({ product_id: pid, so_luong: qty });
  }

  const khachHangIdVal = document.getElementById("posCustomerId").value;
  const payload = {
    khach_hang_id: khachHangIdVal ? Number(khachHangIdVal) : null,
    ten_khach_hang: document.getElementById("posCustomerName").value.trim() || "Khách lẻ",
    so_dien_thoai_nhan: document.getElementById("posCustomerPhone").value.trim(),
    dia_chi_giao: document.getElementById("posAddress").value.trim() || "Mua tại cửa hàng",
    phuong_thuc_tt: document.getElementById("posPayment").value,
    giam_gia: Number(document.getElementById("posDiscount").value || 0),
    ghi_chu: document.getElementById("posNote").value.trim(),
    items,
  };

  try {
    const data = await apiFetch("/api/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    closePosOrderModal();
    showToast(`Đã tạo đơn tại quầy ${data.order.ma_don_hang}!`);
    refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function updateOrderStatus(orderId, newStatus) {
  try {
    await apiFetch(`/api/orders/${orderId}/status`, {
      method: "PUT",
      body: JSON.stringify({ trang_thai: newStatus }),
    });
    showToast(`Đã cập nhật trạng thái đơn sang "${newStatus}".`);
    refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
    loadAdminOrders();
  }
}


// ==================== CUSTOMERS ====================

// Luu tam thong tin khach hang de phuc vu chuc nang chinh sua
const customerEditCache = new Map();

// Dua form ve trang thai them khach hang moi
function resetCustomerForm() {
  const form = document.getElementById("customerForm");
  if (!form) return;

  form.reset();

  document.getElementById("customerOriginalId").value = "";
  document.getElementById("customerFormTitle").textContent =
    "👥 Thêm khách hàng mới";
  document.getElementById("customerSubmitBtn").textContent =
    "+ Thêm khách hàng";
  document.getElementById("customerCancelEditBtn").style.display =
    "none";
}

// Dua thong tin khach hang len form de chinh sua
function editCustomer(customerId) {
  const customer = customerEditCache.get(String(customerId));

  if (!customer) {
    showToast("Không tìm thấy thông tin khách hàng.", "error");
    return;
  }

  document.getElementById("customerOriginalId").value = customer.id;
  document.getElementById("custName").value = customer.ho_ten || "";
  document.getElementById("custPhone").value =
    customer.so_dien_thoai || "";
  document.getElementById("custEmail").value = customer.email || "";
  document.getElementById("custAddress").value = customer.dia_chi || "";

  document.getElementById("customerFormTitle").textContent =
    "✏️ Chỉnh sửa thông tin khách hàng";
  document.getElementById("customerSubmitBtn").textContent =
    "Lưu thay đổi";
  document.getElementById("customerCancelEditBtn").style.display =
    "inline-block";

  document.getElementById("customerForm").scrollIntoView({
    behavior: "smooth",
    block: "start"
  });
}

// Dong cua so chi tiet khach hang
function closeCustomerDetail() {
  document.getElementById("customerDetailModal").classList.remove("open");
}

// Mo ho so chi tiet khach hang
async function openCustomerDetail(customerId) {
  const customer = customerEditCache.get(String(customerId));

  if (!customer) {
    showToast("Không tìm thấy thông tin khách hàng.", "error");
    return;
  }

  const modal = document.getElementById("customerDetailModal");
  const content = document.getElementById("customerDetailContent");

  modal.classList.add("open");
  content.innerHTML = "<p>Đang tải lịch sử mua hàng và lịch hẹn...</p>";

  try {
    const [orderData, appointmentData] = await Promise.all([
      apiFetch(`/api/orders?khach_hang_id=${encodeURIComponent(customer.id)}`),
      apiFetch(`/api/appointments?ma_kh=${encodeURIComponent(customer.ma_kh)}`)
    ]);

    const orders = orderData.orders || [];
    const appointments = appointmentData.appointments || [];

    const orderRows = orders.length
      ? orders.map(order => `
          <tr>
            <td>${escapeHtml(order.ma_don_hang || "")}</td>
            <td>${escapeHtml(order.ngay_dat || "")}</td>
            <td>${escapeHtml(order.tom_tat_sp || "Chưa có thông tin")}</td>
            <td>${fmtMoney(order.thanh_toan || 0)}</td>
            <td>${escapeHtml(order.trang_thai || "")}</td>
          </tr>
        `).join("")
      : `<tr><td colspan="5" style="text-align:center;">Chưa có đơn hàng.</td></tr>`;

    const appointmentRows = appointments.length
      ? appointments.map(item => `
          <tr>
            <td>${escapeHtml(item.ma_lich_hen || "")}</td>
            <td>${escapeHtml(item.ngay_thu_do || "")}</td>
            <td>${escapeHtml(item.ngay_hen_giao_ao || "Chưa xác định")}</td>
            <td>${escapeHtml(item.trang_thai || "")}</td>
          </tr>
        `).join("")
      : `<tr><td colspan="4" style="text-align:center;">Chưa có lịch hẹn.</td></tr>`;

    content.innerHTML = `
      <h2 style="margin-bottom:16px;">Hồ sơ khách hàng</h2>

      <div class="panel" style="margin-bottom:18px;">
        <h3>${escapeHtml(customer.ho_ten)}</h3>
        <p><strong>Mã khách hàng:</strong> ${escapeHtml(customer.ma_kh)}</p>
        <p><strong>Số điện thoại:</strong> ${escapeHtml(customer.so_dien_thoai || "Chưa cập nhật")}</p>
        <p><strong>Email:</strong> ${escapeHtml(customer.email || "Chưa cập nhật")}</p>
        <p><strong>Địa chỉ:</strong> ${escapeHtml(customer.dia_chi || "Chưa cập nhật")}</p>
        <p><strong>Tổng chi tiêu:</strong> ${fmtMoney(customer.tong_chi_tieu || 0)}</p>
        <p><strong>Phân loại:</strong> ${escapeHtml(customer.hang_khach_hang || "Thường")}</p>

        <button
          type="button"
          class="btn btn-primary"
          onclick="closeCustomerDetail(); openPosOrderModal(${Number(customer.id)})"
        >
          + Tạo đơn hàng nhanh
        </button>
      </div>

      <h3>Lịch sử mua hàng (${orders.length})</h3>
      <div class="table-wrap" style="margin-bottom:20px;">
        <table>
          <thead>
            <tr>
              <th>Mã đơn</th>
              <th>Ngày đặt</th>
              <th>Sản phẩm</th>
              <th>Thanh toán</th>
              <th>Trạng thái</th>
            </tr>
          </thead>
          <tbody>${orderRows}</tbody>
        </table>
      </div>

      <h3>Lịch sử lịch hẹn (${appointments.length})</h3>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mã lịch hẹn</th>
              <th>Ngày thử đồ</th>
              <th>Ngày giao áo</th>
              <th>Trạng thái</th>
            </tr>
          </thead>
          <tbody>${appointmentRows}</tbody>
        </table>
      </div>
    `;
  } catch (err) {
    content.innerHTML = `
      <p style="color:var(--danger);">
        Không thể tải hồ sơ khách hàng: ${escapeHtml(err.message)}
      </p>
    `;
  }
}

// Tai danh sach khach hang
async function loadCustomers() {
  try {
    const searchInput = document.getElementById("customerSearch");
    const tierFilter = document.getElementById("customerTierFilter");

    const params = new URLSearchParams();

    const keyword = searchInput ? searchInput.value.trim() : "";
    const tier = tierFilter ? tierFilter.value : "";

    if (keyword) {
      params.set("q", keyword);
    }

    if (tier) {
      params.set("hang", tier);
    }

    const queryString = params.toString();
    const url = queryString
      ? `/api/customers?${queryString}`
      : "/api/customers";

    const data = await apiFetch(url);
    const tbody = document.getElementById("customersBody");
    const rows = data.customers || [];

    customerEditCache.clear();

    rows.forEach((customer) => {
      customerEditCache.set(String(customer.id), customer);
    });

    tbody.innerHTML = rows
      .map(
        (c) => `
        <tr>
          <td><strong>${escapeHtml(c.ma_kh)}</strong></td>
          <td>
            <button
              type="button"
              class="customer-name-link"
              data-view-customer
              data-id="${escapeHtml(c.id)}"
            >${escapeHtml(c.ho_ten)}</button>
          </td>
          <td>${escapeHtml(c.so_dien_thoai || "")}</td>
          <td>${escapeHtml(c.dia_chi || "")}</td>
          <td>${c.so_don_hang}</td>
          <td><strong>${fmtMoney(c.tong_chi_tieu)}</strong></td>
          <td>
            <span class="badge ${
              c.hang_khach_hang === "VIP"
                ? "badge-vip-gold"
                : "badge-secondary"
            }">
              ${
                c.hang_khach_hang === "VIP"
                  ? "★ VIP"
                  : "Thường"
              }
            </span>
          </td>
          <td>
            <button
              type="button"
              class="btn btn-outline btn-sm"
              data-edit-customer
              data-id="${escapeHtml(c.id)}"
            >
              Chỉnh sửa
            </button>
          </td>
        </tr>`
      )
      .join("");

    if (rows.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="8" style="text-align:center;">
            Không tìm thấy khách hàng phù hợp.
          </td>
        </tr>`;
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

// Them moi hoac cap nhat thong tin khach hang
const customerForm = document.getElementById("customerForm");

if (customerForm) {
  customerForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const originalId =
      document.getElementById("customerOriginalId").value;

    const payload = {
      ho_ten: document.getElementById("custName").value.trim(),
      so_dien_thoai: document.getElementById("custPhone").value.trim(),
      email: document.getElementById("custEmail").value.trim(),
      dia_chi: document.getElementById("custAddress").value.trim()
    };

    try {
      const isEditing = Boolean(originalId);

      const url = isEditing
        ? `/api/customers/${originalId}`
        : "/api/customers";

      const data = await apiFetch(url, {
        method: isEditing ? "PUT" : "POST",
        body: JSON.stringify(payload)
      });

      showToast(data.message, "success");

      resetCustomerForm();
      await loadCustomers();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

// Xu ly nut xem chi tiet va chinh sua khach hang
const customersBody = document.getElementById("customersBody");

if (customersBody) {
  customersBody.addEventListener("click", (event) => {
    const viewButton = event.target.closest("[data-view-customer]");

    if (viewButton) {
      openCustomerDetail(viewButton.dataset.id);
      return;
    }

    const editButton = event.target.closest("[data-edit-customer]");

    if (editButton) {
      editCustomer(editButton.dataset.id);
    }
  });
}

// Tim kiem khach hang
const customerSearch = document.getElementById("customerSearch");

if (customerSearch) {
  customerSearch.addEventListener("input", loadCustomers);
}

// Loc khach hang theo hang
const customerTierFilter =
  document.getElementById("customerTierFilter");

if (customerTierFilter) {
  customerTierFilter.addEventListener("change", loadCustomers);
}

// ==================== APPOINTMENTS ====================

async function loadAppointments() {
  try {
    const ngayLoc = document.getElementById("appointmentFilterDate").value;
    const locNhanh = document.getElementById("appointmentQuickFilter").value;
    const trangThaiLoc = document.getElementById("appointmentFilterStatus").value;

    // Tai toan bo lich hen de loc tren giao dien
    const data = await apiFetch("/api/appointments");
    const tbody = document.getElementById("appointmentsBody");
    const tatCaLichHen = data.appointments || [];

    // Dem lich hen dang cho thu do, khong phu thuoc bo loc
    const soLichChoThu = tatCaLichHen.filter(
      (a) => a.trang_thai === "Đã đặt"
    ).length;

    document.getElementById("pendingTrialCount").textContent =
      soLichChoThu;

    // Lay ngay hien tai theo gio may tinh
    const homNay = new Date();
    homNay.setHours(0, 0, 0, 0);

    // Xac dinh thu Hai dau tuan
    const dauTuan = new Date(homNay);
    const thuTrongTuan = homNay.getDay();
    dauTuan.setDate(
      homNay.getDate() - (thuTrongTuan === 0 ? 6 : thuTrongTuan - 1)
    );

    // Chu nhat cuoi tuan
    const cuoiTuan = new Date(dauTuan);
    cuoiTuan.setDate(dauTuan.getDate() + 6);

    // Loc danh sach lich hen
    const rows = tatCaLichHen.filter((a) => {
      const ngayThuDo = new Date(`${a.ngay_thu_do}T00:00:00`);

      if (Number.isNaN(ngayThuDo.getTime())) {
        return false;
      }

      // Loc theo ngay cu the neu nguoi dung da chon
      if (ngayLoc && a.ngay_thu_do !== ngayLoc) {
        return false;
      }

      // Loc nhanh hom nay / tuan nay khi khong chon ngay cu the
      if (!ngayLoc && locNhanh === "today") {
        if (ngayThuDo.getTime() !== homNay.getTime()) {
          return false;
        }
      }

      if (!ngayLoc && locNhanh === "week") {
        if (ngayThuDo < dauTuan || ngayThuDo > cuoiTuan) {
          return false;
        }
      }

      // Loc theo trang thai
      if (trangThaiLoc && a.trang_thai !== trangThaiLoc) {
        return false;
      }

      return true;
    });

    if (rows.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="11">Không tìm thấy lịch hẹn.</td>
        </tr>`;
      return;
    }

        tbody.innerHTML = rows.map((a) => `
      <tr>
        <td><strong>${escapeHtml(a.ma_lich_hen || "")}</strong></td>
        <td>${escapeHtml(a.ma_kh || "")}</td>
        <td>${escapeHtml(a.ho_ten || "Chưa có")}</td>
        <td>${escapeHtml(a.so_dien_thoai || "Chưa có")}</td>
        <td>${escapeHtml(a.ngay_thu_do || "")}</td>
        <td>${escapeHtml(a.khung_gio || "Chưa chọn")}</td>
        <td>
          ${escapeHtml(
            a.ten_sp || (a.ma_sp ? a.ma_sp : "Chưa chọn")
          )}
        </td>
        <td>${escapeHtml(a.ngay_hen_giao_ao || "Chưa có")}</td>
        <td>
          <select
            class="appointment-status-select"
            data-action="status"
            data-id="${escapeHtml(a.ma_lich_hen || "")}"
          >
            ${["Đã đặt", "Đã thử", "Đã giao áo", "Đã hủy"].map((status) => `
              <option value="${status}" ${a.trang_thai === status ? "selected" : ""}>
                ${status}
              </option>
            `).join("")}
          </select>
        </td>
        <td>${escapeHtml(a.ghi_chu || "")}</td>
        <td>
          <button
            type="button"
            class="btn btn-outline btn-sm"
            data-action="edit"
            data-id="${escapeHtml(a.ma_lich_hen || "")}"
          >Sửa</button>

          <button
            type="button"
            class="btn btn-outline btn-sm"
            data-action="delete"
            data-id="${escapeHtml(a.ma_lich_hen || "")}"
          >Xóa</button>
        </td>
      </tr>
    `).join("");

  } catch (err) {
    showToast(err.message, "error");
  }
}


function resetAppointmentForm() {
  document.getElementById("appointmentForm").reset();
  document.getElementById("appointmentOriginalId").value = "";
  document.getElementById("apMaLichHen").readOnly = false;
  document.getElementById("apTrangThai").value = "Đã đặt";

  document.getElementById("appointmentFormTitle").textContent =
    "📅 Tạo lịch hẹn thử đồ";

  document.getElementById("btnSubmitAppointment").textContent =
    "+ Lưu lịch hẹn";

  document.getElementById("btnResetAppointmentForm").style.display =
    "none";
}


async function editAppointment(maLichHen) {
  try {
    const data = await apiFetch(
      `/api/appointments/${encodeURIComponent(maLichHen)}`
    );

    const a = data.appointment;

    document.getElementById("appointmentOriginalId").value =
      a.ma_lich_hen;

    document.getElementById("apMaLichHen").value =
      a.ma_lich_hen;

    document.getElementById("apMaLichHen").readOnly = true;

    document.getElementById("apMaKH").value = a.ma_kh;
    document.getElementById("apNgayThuDo").value = a.ngay_thu_do;
    document.getElementById("apNgayGiaoAo").value =
      a.ngay_hen_giao_ao || "";

    document.getElementById("apTrangThai").value = a.trang_thai;
    document.getElementById("apGhiChu").value = a.ghi_chu || "";

    document.getElementById("appointmentFormTitle").textContent =
      `Chỉnh sửa lịch hẹn ${a.ma_lich_hen}`;

    document.getElementById("btnSubmitAppointment").textContent =
      "💾 Cập nhật lịch hẹn";

    document.getElementById("btnResetAppointmentForm").style.display =
      "inline-block";

    document.getElementById("appointmentForm").scrollIntoView({
      behavior: "smooth",
      block: "center"
    });

  } catch (err) {
    showToast(err.message, "error");
  }
}


document.getElementById("appointmentForm").addEventListener(
  "submit",
  async (e) => {
    e.preventDefault();

    const maLichHenCu =
      document.getElementById("appointmentOriginalId").value;

    const maLichHen =
      document.getElementById("apMaLichHen").value.trim().toUpperCase();

    const payload = {
      ma_lich_hen: maLichHen,
      ma_kh: document.getElementById("apMaKH").value.trim().toUpperCase(),
      ngay_thu_do: document.getElementById("apNgayThuDo").value,
      ngay_hen_giao_ao: document.getElementById("apNgayGiaoAo").value || null,
      trang_thai: document.getElementById("apTrangThai").value,
      ghi_chu: document.getElementById("apGhiChu").value.trim()
    };

    try {
      if (maLichHenCu) {
        await apiFetch(
          `/api/appointments/${encodeURIComponent(maLichHenCu)}`,
          {
            method: "PUT",
            body: JSON.stringify(payload)
          }
        );

        showToast("Cập nhật lịch hẹn thành công!");
      } else {
        await apiFetch("/api/appointments", {
          method: "POST",
          body: JSON.stringify(payload)
        });

        showToast("Thêm lịch hẹn thành công!");
      }

      resetAppointmentForm();
      await loadAppointments();

    } catch (err) {
      showToast(err.message, "error");
    }
  }
);


async function updateAppointmentStatus(maLichHen, trangThai) {
  try {
    await apiFetch(
      `/api/appointments/${encodeURIComponent(maLichHen)}/status`,
      {
        method: "PUT",
        body: JSON.stringify({
          trang_thai: trangThai
        })
      }
    );

    showToast("Cập nhật trạng thái lịch hẹn thành công!");
    await loadAppointments();

  } catch (err) {
    showToast(err.message, "error");
    await loadAppointments();
  }
}


async function deleteAppointment(maLichHen) {
  if (!confirm(`Bạn có chắc chắn muốn xóa lịch hẹn ${maLichHen}?`)) {
    return;
  }

  try {
    await apiFetch(
      `/api/appointments/${encodeURIComponent(maLichHen)}`,
      {
        method: "DELETE"
      }
    );

    showToast("Xóa lịch hẹn thành công!");
    await loadAppointments();

  } catch (err) {
    showToast(err.message, "error");
  }
}


function resetAppointmentFilter() {
  document.getElementById("appointmentFilterDate").value = "";
  document.getElementById("appointmentQuickFilter").value = "all";
  document.getElementById("appointmentFilterStatus").value = "";

  loadAppointments();
}


// Xử lý các nút thao tác và thay đổi trạng thái trong bảng
document.getElementById("appointmentsBody").addEventListener(
  "click",
  (e) => {
    const button = e.target.closest("button[data-action]");

    if (!button) return;

    const maLichHen = button.dataset.id;

    if (button.dataset.action === "edit") {
      editAppointment(maLichHen);
    }

    if (button.dataset.action === "delete") {
      deleteAppointment(maLichHen);
    }
  }
);


document.getElementById("appointmentsBody").addEventListener(
  "change",
  (e) => {
    if (e.target.dataset.action !== "status") return;

    updateAppointmentStatus(
      e.target.dataset.id,
      e.target.value
    );
  }
);

// ==================== ADMIN USERS ====================
async function loadUsers() {
  try {
    const data = await apiFetch("/api/admin/users");
    const tbody = document.getElementById("usersBody");
    tbody.innerHTML = (data.users || [])
      .map(
        (u) => `
        <tr>
          <td><strong>${escapeHtml(u.username)}</strong></td>
          <td>${escapeHtml(u.full_name)}</td>
          <td><span class="badge badge-info">${escapeHtml(u.role_name)}</span></td>
          <td><span class="badge ${u.is_active ? "badge-ok" : "badge-err"}">${u.is_active ? "Hoạt động" : "Đã khóa"}</span></td>
          <td>
            ${
              u.id !== currentUser.id
                ? `<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                     <select onchange="changeUserRole(${u.id}, this.value)" style="padding:5px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px;">
                       <option value="employee" ${u.role === "employee" ? "selected" : ""}>Nhân viên</option>
                       <option value="manager" ${u.role === "manager" ? "selected" : ""}>Quản lý</option>
                       <option value="admin" ${u.role === "admin" ? "selected" : ""}>Quản trị viên</option>
                     </select>
                     <button class="btn btn-outline btn-sm" onclick="toggleUserActive(${u.id}, ${!u.is_active})">${u.is_active ? "Khóa" : "Mở khóa"}</button>
                   </div>`
                : `<small style="color:var(--muted);">Đang đăng nhập</small>`
            }
          </td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.getElementById("userForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/api/admin/users", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("uUsername").value.trim(),
        full_name: document.getElementById("uFullName").value.trim(),
        password: document.getElementById("uPassword").value,
        role: document.getElementById("uRole").value,
      }),
    });
    document.getElementById("userForm").reset();
    showToast("Tạo tài khoản nhân sự thành công!");
    loadUsers();
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function toggleUserActive(userId, active) {
  try {
    await apiFetch(`/api/admin/users/${userId}/status`, {
      method: "PUT",
      body: JSON.stringify({ active }),
    });
    showToast(active ? "Đã mở khóa tài khoản." : "Đã khóa tài khoản.");
    loadUsers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function changeUserRole(userId, role) {
  try {
    await apiFetch(`/api/admin/users/${userId}/role`, {
      method: "PUT",
      body: JSON.stringify({ role }),
    });
    showToast("Đã cập nhật chức vụ tài khoản!");
    loadUsers();
  } catch (err) {
    showToast(err.message, "error");
    loadUsers();
  }
}

// ==================== ADMIN VOUCHERS (TV2) ====================
function onVoucherTypeChange() {
  const type = document.getElementById("vaType").value;
  document.getElementById("vaValueLabel").textContent =
    type === "percent" ? "Phần trăm giảm (%) *" : "Giá trị giảm (VNĐ) *";
  document.getElementById("vaMaxDiscountField").style.display =
    type === "percent" ? "block" : "none";
}

function resetVoucherForm() {
  document.getElementById("voucherAdminForm").reset();
  document.getElementById("vaId").value = "";
  document.getElementById("vaActive").checked = true;
  document.getElementById("voucherFormTitle").textContent = "🎟️ Tạo mã giảm giá mới";
  document.getElementById("vaSubmitBtn").textContent = "+ Lưu mã giảm giá";
  document.getElementById("btnResetVoucherForm").style.display = "none";
  onVoucherTypeChange();
}

function editAdminVoucher(voucherId) {
  const v = adminVouchers.find((item) => item.id === voucherId);
  if (!v) return;
  document.getElementById("vaId").value = v.id;
  document.getElementById("vaCode").value = v.code;
  document.getElementById("vaType").value = v.discount_type;
  onVoucherTypeChange();
  document.getElementById("vaValue").value = v.value;
  document.getElementById("vaMaxDiscount").value = v.max_discount ?? "";
  document.getElementById("vaMinOrder").value = v.min_order || 0;
  document.getElementById("vaUsageLimit").value = v.usage_limit ?? "";
  document.getElementById("vaExpires").value = v.expires_date || "";
  document.getElementById("vaLabel").value = v.label || "";
  document.getElementById("vaActive").checked = Boolean(v.is_active);
  document.getElementById("voucherFormTitle").textContent = `✏️ Sửa mã giảm giá ${v.code}`;
  document.getElementById("vaSubmitBtn").textContent = "💾 Cập nhật mã giảm giá";
  document.getElementById("btnResetVoucherForm").style.display = "inline-block";
}

async function loadAdminVouchers() {
  try {
    const data = await apiFetch("/api/admin/vouchers");
    adminVouchers = data.vouchers || [];
    const tbody = document.getElementById("adminVouchersBody");
    const statsEl = document.getElementById("voucherAdminStats");
    if (!tbody) return;

    if (statsEl) {
      const cntActive = adminVouchers.filter((v) => v.status_code === "active").length;
      const cntAlmost = adminVouchers.filter((v) => v.status_code === "almost_exhausted").length;
      const cntExpired = adminVouchers.filter((v) => v.status_code === "expired" || v.status_code === "exhausted").length;
      statsEl.innerHTML = `
        <span class="badge badge-ok">Còn hiệu lực: ${cntActive}</span>
        <span class="badge badge-warn">Sắp hết lượt: ${cntAlmost}</span>
        <span class="badge badge-err">Hết hạn / Hết lượt: ${cntExpired}</span>
      `;
    }

    if (!adminVouchers.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-state">Chưa có mã giảm giá nào.</td></tr>`;
      return;
    }

    const badgeClassMap = {
      active: "badge-ok",
      almost_exhausted: "badge-warn",
      exhausted: "badge-err",
      expired: "badge-err",
      inactive: "badge-err",
    };

    tbody.innerHTML = adminVouchers
      .map((v) => {
        const statusCode = v.status_code || (!v.is_active ? "inactive" : v.is_expired ? "expired" : v.is_exhausted ? "exhausted" : v.is_almost_exhausted ? "almost_exhausted" : "active");
        const statusLabel = v.status_label || (statusCode === "active" ? "Còn hiệu lực" : statusCode === "almost_exhausted" ? "Sắp hết lượt" : statusCode === "expired" ? "Hết hạn" : statusCode === "exhausted" ? "Hết lượt" : "Tạm ngưng");
        const badge = `<span class="badge ${badgeClassMap[statusCode] || "badge-info"}">${escapeHtml(statusLabel)}</span>`;

        const used = Number(v.usage_count ?? v.used_count ?? 0);
        let usageHtml = "";
        if (v.usage_limit != null && v.usage_limit > 0) {
          const pct = Math.min(100, Math.round(Number(v.usage_percent ?? (used / v.usage_limit) * 100)));
          const barState = pct >= 100 ? "full" : pct >= 80 || (v.remaining_uses != null && v.remaining_uses <= 5) ? "warn" : "ok";
          usageHtml = `
            <div class="voucher-progress-wrap">
              <div class="voucher-progress-head">
                <strong>${used} / ${v.usage_limit}</strong>
                <span>${pct}%</span>
              </div>
              <div class="voucher-progress-track">
                <div class="voucher-progress-fill ${barState}" style="width:${pct}%;"></div>
              </div>
            </div>
          `;
        } else {
          usageHtml = `<div class="voucher-unlimited"><strong>${used}</strong> / ∞ <small>(Không giới hạn)</small></div>`;
        }

        const expText = v.expires_date || "Không giới hạn";
        return `
          <tr>
            <td><strong>${escapeHtml(v.code)}</strong></td>
            <td>
              <div>${escapeHtml(v.label)}</div>
              <small style="color:var(--muted);">
                ${v.discount_type === "percent" ? `Giảm ${v.value}%` : `Giảm ${fmtMoney(v.value)}`}
                ${v.min_order > 0 ? ` • Đơn từ ${fmtMoney(v.min_order)}` : ""}
              </small>
            </td>
            <td>${usageHtml}</td>
            <td>${escapeHtml(expText)}</td>
            <td>${badge}</td>
            <td>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <button class="btn btn-outline btn-sm" onclick="editAdminVoucher(${v.id})">Sửa</button>
                <button class="btn btn-outline btn-sm" onclick="toggleAdminVoucher(${v.id})">${v.is_active ? "Tắt" : "Bật"}</button>
                <button class="btn btn-danger btn-sm" onclick="deleteAdminVoucher(${v.id}, '${escapeHtml(v.code)}')">Xóa</button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.getElementById("voucherAdminForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("vaId").value;
  const payload = {
    code: document.getElementById("vaCode").value.trim().toUpperCase(),
    discount_type: document.getElementById("vaType").value,
    value: Number(document.getElementById("vaValue").value),
    max_discount: document.getElementById("vaMaxDiscount").value,
    min_order: Number(document.getElementById("vaMinOrder").value || 0),
    usage_limit: document.getElementById("vaUsageLimit").value,
    expires_at: document.getElementById("vaExpires").value,
    label: document.getElementById("vaLabel").value.trim(),
    is_active: document.getElementById("vaActive").checked,
  };
  try {
    if (id) {
      await apiFetch(`/api/admin/vouchers/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Đã cập nhật mã giảm giá!");
    } else {
      await apiFetch("/api/admin/vouchers", { method: "POST", body: JSON.stringify(payload) });
      showToast("Đã tạo mã giảm giá mới!");
    }
    resetVoucherForm();
    loadAdminVouchers();
    refreshActiveStoreVouchers();
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function toggleAdminVoucher(voucherId) {
  try {
    const data = await apiFetch(`/api/admin/vouchers/${voucherId}/toggle`, { method: "PUT" });
    showToast(data.voucher.is_active ? `Đã bật mã ${data.voucher.code}.` : `Đã tắt mã ${data.voucher.code}.`);
    loadAdminVouchers();
    refreshActiveStoreVouchers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteAdminVoucher(voucherId, code) {
  if (!confirm(`Bạn có chắc muốn xóa mã giảm giá "${code}"?`)) return;
  try {
    await apiFetch(`/api/admin/vouchers/${voucherId}`, { method: "DELETE" });
    showToast(`Đã xóa mã giảm giá ${code}.`);
    loadAdminVouchers();
    refreshActiveStoreVouchers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==================== ADMIN ADD AO DAI & IMAGES TAB ====================
let aaPreviewObjectUrl = null;
let aaPendingCompressedFile = null;
let adminImageProductsCache = [];
const pendingAdminCardImages = {};

function updateAddAoDaiPreviewBg() {
  const hex = document.getElementById("aaHex")?.value || "#8b1e24";
  const card = document.getElementById("aaPreviewCard");
  if (card) {
    card.style.background = `linear-gradient(135deg, ${hex} 0%, #2b1817 100%)`;
  }
}

function _setAddAoDaiPreviewSrc(src) {
  const img = document.getElementById("aaPreviewImg");
  const placeholder = document.getElementById("aaPreviewPlaceholder");
  if (!img || !placeholder) return;
  if (src) {
    img.src = src;
    img.style.display = "block";
    placeholder.style.display = "none";
    img.onerror = () => {
      img.style.display = "none";
      placeholder.style.display = "block";
    };
  } else {
    img.removeAttribute("src");
    img.style.display = "none";
    placeholder.style.display = "block";
  }
}

async function processAddAoDaiFile(file) {
  const dropText = document.getElementById("aaDropText");
  const infoEl = document.getElementById("aaCompressInfo");
  if (aaPreviewObjectUrl) {
    URL.revokeObjectURL(aaPreviewObjectUrl);
    aaPreviewObjectUrl = null;
  }
  if (!file) {
    aaPendingCompressedFile = null;
    if (dropText) dropText.textContent = "📁 Kéo thả ảnh vào đây hoặc nhấn để chọn (.jpg, .png, .webp)";
    if (infoEl) {
      infoEl.textContent = "Tự động nén WebP siêu nhẹ (~180KB) để lưu bền & không tốn quota DB";
      infoEl.classList.remove("ok");
    }
    previewAddAoDaiUrl();
    return;
  }

  const allowedExt = /\.(jpg|jpeg|png|webp|gif|svg)$/i;
  if (!allowedExt.test(file.name)) {
    showToast("Chỉ hỗ trợ JPG, PNG, WEBP, GIF hoặc SVG.", "error");
    aaPendingCompressedFile = null;
    return;
  }

  if (infoEl) {
    infoEl.textContent = "⏳ Đang nén WebP siêu nhẹ (~180KB)...";
    infoEl.classList.remove("ok");
  }

  try {
    const compressed = await compressProductImage(file);
    aaPendingCompressedFile = compressed;
    aaPreviewObjectUrl = URL.createObjectURL(compressed);
    _setAddAoDaiPreviewSrc(aaPreviewObjectUrl);

    const origKB = (file.size / 1024).toFixed(0);
    const finalKB = (compressed.size / 1024).toFixed(0);
    if (dropText) dropText.textContent = `✅ Đã chọn: ${compressed.name}`;
    if (infoEl) {
      infoEl.textContent =
        compressed !== file
          ? `Đã nén siêu nhẹ: ${origKB} KB → ${finalKB} KB (WebP)`
          : `Dung lượng chuẩn nhẹ: ${finalKB} KB`;
      infoEl.classList.add("ok");
    }
  } catch (err) {
    aaPendingCompressedFile = null;
    if (infoEl) {
      infoEl.textContent = err.message || "Không thể nén ảnh.";
      infoEl.classList.remove("ok");
    }
    showToast(err.message || "Không thể xử lý ảnh.", "error");
    previewAddAoDaiUrl();
  }
}

function previewAddAoDaiFile() {
  const fileInput = document.getElementById("aaImageFile");
  const file = fileInput?.files?.[0] || null;
  processAddAoDaiFile(file);
}

function handleAddAoDaiDragOver(event) {
  event.preventDefault();
  event.stopPropagation();
  document.getElementById("aaDropZone")?.classList.add("drag-over");
}

function handleAddAoDaiDragLeave(event) {
  event.preventDefault();
  document.getElementById("aaDropZone")?.classList.remove("drag-over");
}

function handleAddAoDaiDrop(event) {
  event.preventDefault();
  event.stopPropagation();
  document.getElementById("aaDropZone")?.classList.remove("drag-over");
  const file = event.dataTransfer?.files?.[0];
  if (!file) return;
  const fileInput = document.getElementById("aaImageFile");
  if (fileInput && typeof DataTransfer !== "undefined") {
    const dt = new DataTransfer();
    dt.items.add(file);
    fileInput.files = dt.files;
  }
  processAddAoDaiFile(file);
}

function previewAddAoDaiUrl() {
  if (aaPendingCompressedFile) return;
  const url = (document.getElementById("aaImageUrl")?.value || "").trim();
  _setAddAoDaiPreviewSrc(url);
}

function resetAddAoDaiTabForm() {
  const form = document.getElementById("adminAddAoDaiForm");
  if (form) form.reset();
  aaPendingCompressedFile = null;
  if (aaPreviewObjectUrl) {
    URL.revokeObjectURL(aaPreviewObjectUrl);
    aaPreviewObjectUrl = null;
  }
  const dropText = document.getElementById("aaDropText");
  const infoEl = document.getElementById("aaCompressInfo");
  if (dropText) dropText.textContent = "📁 Kéo thả ảnh vào đây hoặc nhấn để chọn (.jpg, .png, .webp)";
  if (infoEl) {
    infoEl.textContent = "Tự động nén nét dưới 2MB để lưu bền vào DB trên Render";
    infoEl.classList.remove("ok");
  }
  updateAddAoDaiPreviewBg();
  _setAddAoDaiPreviewSrc("");
}

function buildHomepageProductCardPreviewHtml(p) {
  const stock = Number(p.so_luong_ton ?? 10);
  const threshold = Number(p.nguong_toi_thieu ?? 5);
  const outOfStock = stock <= 0;
  const canWarn = stock > 0 && stock <= threshold;
  const stockBadge = outOfStock
    ? `<span class="badge badge-err">Hết hàng</span>`
    : canWarn
    ? `<span class="badge badge-warn">Sắp hết (${stock})</span>`
    : `<span class="badge badge-ok">Còn hàng (${stock})</span>`;
  const hex = escapeHtml(p.mau_hex || "#8b1e24");
  const imgHtml = p.image_url
    ? `<img class="product-visual-img" src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.ten_sp)}" onerror="this.style.display='none'" />`
    : "";

  return `
    <article class="product-card">
      <div class="product-visual" style="background: linear-gradient(135deg, ${hex} 0%, #2b1817 100%);">
        ${imgHtml}
        <div class="product-visual-overlay"></div>
        <div class="product-visual-top">
          <div class="product-visual-left">
            <div class="product-visual-badges-row">
              <span class="product-code">${escapeHtml(p.ma_sp || "ADNEW")}</span>
              ${stockBadge}
            </div>
          </div>
          <div class="product-visual-right">
            <span class="share-icon-btn">🔗</span>
            <span class="wishlist-btn">🤍</span>
          </div>
        </div>
        <div class="product-motif">
          <span>${escapeHtml(p.mau_sac || "Đỏ son")}</span>
          <div class="product-visual-quickbar">
            <span class="card-quick-btn">👁️ Xem chi tiết</span>
            <span class="card-quick-btn quick-add">⚡ Thêm nhanh</span>
          </div>
        </div>
      </div>
      <div class="product-body">
        <div class="product-cat">${escapeHtml(p.loai_sp || "Áo dài truyền thống")}</div>
        <h3 class="product-title">${escapeHtml(p.ten_sp || "Áo Dài Di Sản")}</h3>
        <div class="card-rating"><span style="color:var(--muted);font-weight:400;">☆ Xem trước hiển thị trang chủ</span></div>
        <div class="product-meta">
          <span class="meta-tag">🧵 ${escapeHtml(p.chat_lieu || "Lụa tơ tằm")}</span>
          <span class="meta-tag">📏 Size ${escapeHtml(p.kich_co || "M")}</span>
          <span class="meta-tag">🎨 ${escapeHtml(p.mau_sac || "Đỏ son")}</span>
        </div>
        <p class="product-desc">${escapeHtml(p.mo_ta || "Thiết kế tinh tế, tôn dáng truyền thống Việt Nam.")}</p>
        <div class="product-price-row">
          <span class="product-price">${fmtMoney(p.gia_ban || 1450000)}</span>
        </div>
        <div class="product-actions">
          <button type="button" class="btn btn-outline" disabled>+ Thêm vào giỏ hàng</button>
          <button type="button" class="btn btn-primary" disabled>Mua ngay</button>
        </div>
      </div>
    </article>
  `;
}

function openHomepageCardPreviewModal(productObj) {
  const stage = document.getElementById("cardPreviewStage");
  const modal = document.getElementById("cardPreviewModal");
  if (!stage || !modal) return;
  stage.innerHTML = buildHomepageProductCardPreviewHtml(productObj);
  modal.classList.add("open");
}

function closeCardPreviewModal() {
  document.getElementById("cardPreviewModal")?.classList.remove("open");
}

function openHomepageCardPreviewFromAddForm() {
  const imgUrl = aaPreviewObjectUrl || (document.getElementById("aaImageUrl")?.value || "").trim();
  openHomepageCardPreviewModal({
    ma_sp: (document.getElementById("aaCode")?.value || "ADNEW").trim().toUpperCase(),
    ten_sp: (document.getElementById("aaName")?.value || "Mẫu Áo Dài Mới").trim(),
    loai_sp: (document.getElementById("aaType")?.value || "Áo dài truyền thống").trim(),
    chat_lieu: (document.getElementById("aaMaterial")?.value || "Lụa tơ tằm").trim(),
    kich_co: document.getElementById("aaSize")?.value || "M",
    mau_sac: (document.getElementById("aaColor")?.value || "Đỏ son").trim(),
    mau_hex: document.getElementById("aaHex")?.value || "#8b1e24",
    gia_ban: Number(document.getElementById("aaPrice")?.value || 1450000),
    so_luong_ton: Number(document.getElementById("aaStock")?.value ?? 10),
    nguong_toi_thieu: Number(document.getElementById("aaThreshold")?.value ?? 5),
    mo_ta: (document.getElementById("aaDesc")?.value || "").trim(),
    image_url: imgUrl,
  });
}

function previewHomepageCardForProduct(prodId) {
  const prod =
    adminImageProductsCache.find((p) => p.id === prodId) ||
    adminProducts.find((p) => p.id === prodId);
  if (!prod) return;
  const pending = pendingAdminCardImages[prodId];
  const typedUrl = (document.getElementById(`adminImgUrl-${prodId}`)?.value || "").trim();
  const previewSrc = pending?.previewUrl || typedUrl || prod.image_url || "";
  openHomepageCardPreviewModal({
    ...prod,
    image_url: previewSrc,
  });
}

const adminAddAoDaiForm = document.getElementById("adminAddAoDaiForm");
if (adminAddAoDaiForm) {
  adminAddAoDaiForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("aaSubmitBtn");
  btn.disabled = true;
  btn.textContent = "⏳ Đang lưu bộ Áo Dài...";

  try {
    const fileInput = document.getElementById("aaImageFile");
    const rawFile = fileInput?.files?.[0] || null;
    const uploadFile = aaPendingCompressedFile || (rawFile ? await compressProductImage(rawFile) : null);
    const hasFile = Boolean(uploadFile);
    const imageUrl = document.getElementById("aaImageUrl").value.trim();
    const autoSvg = document.getElementById("aaAutoSvg").checked;

    const payload = {
      ma_sp: document.getElementById("aaCode").value.trim().toUpperCase(),
      loai_sp: document.getElementById("aaType").value.trim(),
      ten_sp: document.getElementById("aaName").value.trim(),
      chat_lieu: document.getElementById("aaMaterial").value.trim(),
      kich_co: document.getElementById("aaSize").value,
      mau_sac: document.getElementById("aaColor").value.trim(),
      gia_ban: Number(document.getElementById("aaPrice").value),
      so_luong_ton: Number(document.getElementById("aaStock").value),
      nguong_toi_thieu: Number(document.getElementById("aaThreshold").value),
      mau_hex: document.getElementById("aaHex").value,
      image_url: hasFile ? "" : imageUrl,
      trang_thai: document.getElementById("aaStatus").value,
      mo_ta: document.getElementById("aaDesc").value.trim(),
    };

    const created = await apiFetch("/api/products", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const newId = created.product?.id;

    if (newId && hasFile) {
      const fd = new FormData();
      fd.append("image", uploadFile);
      const upRes = await fetch(`/api/products/${newId}/image`, {
        method: "POST",
        credentials: "same-origin",
        body: fd,
      });
      const upData = await upRes.json().catch(() => ({}));
      if (!upRes.ok) {
        showToast(upData.message || "Đã tạo áo dài nhưng tải ảnh thất bại.", "error");
      }
    } else if (newId && !imageUrl && autoSvg) {
      await apiFetch("/api/products/images/generate-illustrations", {
        method: "POST",
        body: JSON.stringify({ overwrite: false }),
      }).catch(() => {});
    }

    resetAddAoDaiTabForm();
    showToast(`Đã thêm bộ Áo Dài "${created.product.ten_sp}" thành công!`);
    await refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "✅ Thêm bộ Áo Dài mới";
  }
  });
}

async function handleAdminGridImageFileSelected(prodId, file) {
  const infoEl = document.getElementById(`adminImgDropText-${prodId}`);
  const previewImg = document.getElementById(`adminImgPreviewTag-${prodId}`);
  const emptyEl = document.getElementById(`adminImgEmptyTag-${prodId}`);
  if (!file) return;

  const allowedExt = /\.(jpg|jpeg|png|webp|gif|svg)$/i;
  if (!allowedExt.test(file.name)) {
    showToast("Chỉ hỗ trợ JPG, PNG, WEBP, GIF hoặc SVG.", "error");
    return;
  }

  if (pendingAdminCardImages[prodId]?.previewUrl) {
    URL.revokeObjectURL(pendingAdminCardImages[prodId].previewUrl);
  }
  if (infoEl) infoEl.textContent = "⏳ Đang nén WebP (~180KB)...";

  try {
    const compressed = await compressProductImage(file);
    const previewUrl = URL.createObjectURL(compressed);
    pendingAdminCardImages[prodId] = { file: compressed, previewUrl };
    if (previewImg) {
      previewImg.src = previewUrl;
      previewImg.style.display = "block";
    }
    if (emptyEl) emptyEl.style.display = "none";
    const origKB = Math.round(file.size / 1024);
    const finalKB = Math.round(compressed.size / 1024);
    if (infoEl) {
      infoEl.textContent =
        compressed !== file
          ? `✅ ${compressed.name} (${origKB}KB → ${finalKB}KB)`
          : `✅ ${compressed.name} (${finalKB}KB)`;
    }
  } catch (err) {
    delete pendingAdminCardImages[prodId];
    if (infoEl) infoEl.textContent = "❌ " + (err.message || "Không thể nén ảnh");
    showToast(err.message || "Không thể xử lý ảnh.", "error");
  }
}

function handleAdminGridImageDragOver(event, prodId) {
  event.preventDefault();
  event.stopPropagation();
  document.getElementById(`adminImgDrop-${prodId}`)?.classList.add("drag-over");
}

function handleAdminGridImageDragLeave(event, prodId) {
  event.preventDefault();
  document.getElementById(`adminImgDrop-${prodId}`)?.classList.remove("drag-over");
}

function handleAdminGridImageDrop(event, prodId) {
  event.preventDefault();
  event.stopPropagation();
  document.getElementById(`adminImgDrop-${prodId}`)?.classList.remove("drag-over");
  const file = event.dataTransfer?.files?.[0];
  if (!file) return;
  const input = document.getElementById(`adminImgFile-${prodId}`);
  if (input && typeof DataTransfer !== "undefined") {
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
  }
  handleAdminGridImageFileSelected(prodId, file);
}

async function loadAdminAoDaiImages() {
  const grid = document.getElementById("adminImagesGrid");
  const stats = document.getElementById("adminImagesStats");
  if (!grid) return;

  try {
    const data = await apiFetch("/api/products/images");
    const items = data.products || [];
    adminImageProductsCache = items;
    const hasCount = items.filter((p) => p.has_image).length;
    if (stats) {
      stats.textContent = `Tổng ${items.length} bộ áo dài • Đã có ảnh minh họa: ${hasCount}/${items.length}`;
    }
    if (!items.length) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">Chưa có bộ áo dài nào.</div>`;
      return;
    }

    const bust = Date.now();
    grid.innerHTML = items
      .map((p) => {
        const hex = escapeHtml(p.mau_hex || "#8b1e24");
        const imgSrc = p.image_url
          ? p.image_url.startsWith("data:")
            ? escapeHtml(p.image_url)
            : `${escapeHtml(p.image_url)}${p.image_url.includes("?") ? "&" : "?"}v=${bust}`
          : "";
        return `
          <div class="admin-img-card">
            <div class="admin-img-preview" style="background:linear-gradient(135deg, ${hex} 0%, #2b1817 100%);">
              <span class="admin-img-code">${escapeHtml(p.ma_sp)}</span>
              <span class="badge ${p.has_image ? "badge-ok" : "badge-warn"} admin-img-status">
                ${p.has_image ? "✓ Đã có ảnh" : "Chưa có ảnh"}
              </span>
              <img id="adminImgPreviewTag-${p.id}" src="${imgSrc}" alt="${escapeHtml(p.ten_sp)}" loading="lazy" style="${imgSrc ? "" : "display:none;"}" onerror="this.style.display='none'" />
              <div id="adminImgEmptyTag-${p.id}" class="admin-img-empty" style="${imgSrc ? "display:none;" : ""}">Chưa có ảnh minh họa</div>
            </div>
            <div class="admin-img-body">
              <div class="admin-img-title">${escapeHtml(p.ten_sp)}</div>
              <div class="admin-img-meta">${escapeHtml(p.loai_sp)} • Size ${escapeHtml(p.kich_co)} • ${escapeHtml(p.mau_sac)}</div>
              <div class="admin-img-row">
                <input id="adminImgUrl-${p.id}" type="text" value="${escapeHtml(p.image_url)}" placeholder="Dán link ảnh https://... hoặc /static/..." />
                <button type="button" class="btn btn-primary btn-sm" onclick="saveAdminProductImageUrl(${p.id})">Lưu link</button>
              </div>
              <div
                id="adminImgDrop-${p.id}"
                class="admin-img-drop-zone"
                onclick="document.getElementById('adminImgFile-${p.id}').click()"
                ondragenter="handleAdminGridImageDragOver(event, ${p.id})"
                ondragover="handleAdminGridImageDragOver(event, ${p.id})"
                ondragleave="handleAdminGridImageDragLeave(event, ${p.id})"
                ondrop="handleAdminGridImageDrop(event, ${p.id})"
              >
                <span id="adminImgDropText-${p.id}">📁 Kéo thả ảnh hoặc nhấn để chọn (nén &lt; 2MB)</span>
                <input id="adminImgFile-${p.id}" type="file" accept=".jpg,.jpeg,.png,.webp,.gif,.svg" onclick="event.stopPropagation()" onchange="handleAdminGridImageFileSelected(${p.id}, this.files?.[0])" style="display:none;" />
              </div>
              <div class="admin-img-row" style="justify-content:space-between;">
                <button type="button" class="btn btn-outline btn-sm" onclick="previewHomepageCardForProduct(${p.id})">👁️ Xem trước khung card</button>
                <div style="display:flex;gap:6px;">
                  <button type="button" class="btn btn-gold btn-sm" onclick="uploadAdminProductImageFile(${p.id})">⬆️ Tải lên</button>
                  ${
                    p.has_image
                      ? `<button type="button" class="btn btn-danger btn-sm" onclick="deleteAdminProductImage(${p.id}, '${escapeHtml(p.ma_sp)}')">🗑️</button>`
                      : ""
                  }
                </div>
              </div>
            </div>
          </div>
        `;
      })
      .join("");
  } catch {
    // Bỏ qua nếu module ảnh chưa được bật
  }
}

async function saveAdminProductImageUrl(prodId) {
  const input = document.getElementById(`adminImgUrl-${prodId}`);
  const url = (input?.value || "").trim();
  try {
    const data = await apiFetch(`/api/products/${prodId}/image`, {
      method: "POST",
      body: JSON.stringify({ image_url: url }),
    });
    showToast(data.message || "Đã cập nhật ảnh minh họa!");
    await refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function uploadAdminProductImageFile(prodId) {
  const input = document.getElementById(`adminImgFile-${prodId}`);
  const cached = pendingAdminCardImages[prodId]?.file;
  const rawFile = input?.files?.[0] || null;
  if (!cached && !rawFile) {
    showToast("Vui lòng kéo thả hoặc chọn file ảnh từ máy trước khi tải lên!", "error");
    return;
  }
  try {
    const fileToUpload = cached || (await compressProductImage(rawFile));
    const fd = new FormData();
    fd.append("image", fileToUpload);
    const res = await fetch(`/api/products/${prodId}/image`, {
      method: "POST",
      credentials: "same-origin",
      body: fd,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.message || "Không thể tải ảnh lên.");
    if (pendingAdminCardImages[prodId]?.previewUrl) {
      URL.revokeObjectURL(pendingAdminCardImages[prodId].previewUrl);
    }
    delete pendingAdminCardImages[prodId];
    showToast(data.message || "Đã tải ảnh minh họa thành công!");
    await refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteAdminProductImage(prodId, code) {
  if (!confirm(`Bạn có chắc muốn xóa ảnh minh họa của ${code}?`)) return;
  try {
    const data = await apiFetch(`/api/products/${prodId}/image`, { method: "DELETE" });
    showToast(data.message || "Đã xóa ảnh minh họa.");
    await refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function generateMissingAoDaiImages() {
  try {
    const data = await apiFetch("/api/products/images/generate-illustrations", {
      method: "POST",
      body: JSON.stringify({ overwrite: false }),
    });
    showToast(data.message || "Đã tạo ảnh minh họa thành công!");
    await refreshAdminData();
    loadStoreProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==================== DAT LICH THU AO DAI CONG KHAI ====================

const publicAppointmentForm = document.getElementById("publicAppointmentForm");

if (publicAppointmentForm) {
  const appointmentDateInput = document.getElementById("appointmentDate");
  const appointmentMessage = document.getElementById("appointmentBookingMessage");
  const submitAppointmentBtn = document.getElementById("submitAppointmentBtn");

  const appointmentModelSelect = document.getElementById("appointmentAoDaiModel");
  const appointmentProductPreview = document.getElementById("appointmentProductPreview");
  const appointmentProductImage = document.getElementById("appointmentProductImage");
  const appointmentProductName = document.getElementById("appointmentProductName");
  const appointmentProductMeta = document.getElementById("appointmentProductMeta");

  const appointmentConfirmationCard = document.getElementById("appointmentConfirmationCard");
  const newAppointmentBtn = document.getElementById("newAppointmentBtn");

  let appointmentProducts = [];

  // Khong cho chon ngay trong qua khu
  function setAppointmentMinDate() {
    if (!appointmentDateInput) return;

    const today = new Date();
    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, "0");
    const day = String(today.getDate()).padStart(2, "0");

    appointmentDateInput.min = `${year}-${month}-${day}`;
  }

  setAppointmentMinDate();

  // Tai danh sach mau ao dai
  async function loadAppointmentProducts() {
    if (!appointmentModelSelect) return;

    try {
      const result = await apiFetch("/api/products/images");
      appointmentProducts = Array.isArray(result.products)
        ? result.products
        : [];

      appointmentModelSelect.innerHTML =
        '<option value="">-- Không chọn mẫu áo dài --</option>';

      appointmentProducts.forEach(product => {
        const option = document.createElement("option");
        option.value = product.ma_sp;
        option.textContent = product.ten_sp;
        appointmentModelSelect.appendChild(option);
      });

    } catch (error) {
      console.error("Khong tai duoc danh sach mau ao dai:", error);
      showToast("Không thể tải danh sách mẫu áo dài.", "error");
    }
  }

  // Hien thi anh xem truoc khi khach chon mau
  if (appointmentModelSelect) {
    appointmentModelSelect.addEventListener("change", function () {
      const maSP = this.value;
      const product = appointmentProducts.find(
        item => String(item.ma_sp) === String(maSP)
      );

      if (!product) {
        if (appointmentProductPreview) {
          appointmentProductPreview.hidden = true;
        }
        return;
      }

      if (appointmentProductName) {
        appointmentProductName.textContent = product.ten_sp || "Mẫu áo dài";
      }

      if (appointmentProductMeta) {
        appointmentProductMeta.textContent = [
          product.mau_sac || product.mau || "",
          product.chat_lieu || ""
        ].filter(Boolean).join(" • ");
      }

      if (appointmentProductImage) {
        if (product.image_url) {
          appointmentProductImage.src = product.image_url;
          appointmentProductImage.alt = product.ten_sp || "Mẫu áo dài";
          appointmentProductImage.hidden = false;
        } else {
          appointmentProductImage.removeAttribute("src");
          appointmentProductImage.hidden = true;
        }
      }

      if (appointmentProductPreview) {
        appointmentProductPreview.hidden = false;
      }
    });
  }

  // Tai danh sach san pham khi khoi tao
  loadAppointmentProducts();

  // Dinh dang ngay hien thi
  function formatAppointmentDate(value) {
    if (!value) return "Chưa xác định";

    const parts = String(value).split("-");
    if (parts.length !== 3) return value;

    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }

  // Gui yeu cau dat lich
  publicAppointmentForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const formData = new FormData(publicAppointmentForm);

    const appointmentData = {
      ho_ten: String(formData.get("ho_ten") || "").trim(),
      so_dien_thoai: String(formData.get("so_dien_thoai") || "").trim(),
      email: String(formData.get("email") || "").trim(),
      ngay_thu_do: String(formData.get("ngay_thu_do") || "").trim(),
      khung_gio: String(formData.get("khung_gio") || "").trim(),
      ma_sp: String(formData.get("ma_sp") || "").trim(),
      ghi_chu: String(formData.get("ghi_chu") || "").trim()
    };

    if (appointmentMessage) {
      appointmentMessage.textContent = "";
      appointmentMessage.dataset.type = "";
    }

    submitAppointmentBtn.disabled = true;
    submitAppointmentBtn.textContent = "Đang gửi yêu cầu...";

    try {
      const result = await apiFetch("/api/public/appointments", {
        method: "POST",
        body: JSON.stringify(appointmentData)
      });

      const appointment = result.appointment || {};
      const customer = result.customer || {};
      const product = result.product || null;

      // Dien thong tin vao the xac nhan
      const codeElement = document.getElementById("confirmationAppointmentCode");
      const nameElement = document.getElementById("confirmationCustomerName");
      const dateElement = document.getElementById("confirmationAppointmentDate");
      const timeElement = document.getElementById("confirmationAppointmentTime");
      const productElement = document.getElementById("confirmationAppointmentProduct");

      if (codeElement) {
        codeElement.textContent = appointment.ma_lich_hen || "Đã tiếp nhận";
      }

      if (nameElement) {
        nameElement.textContent = customer.ho_ten || appointmentData.ho_ten;
      }

      if (dateElement) {
        dateElement.textContent = formatAppointmentDate(
          appointment.ngay_thu_do || appointmentData.ngay_thu_do
        );
      }

      if (timeElement) {
        timeElement.textContent = appointment.khung_gio || appointmentData.khung_gio;
      }

      if (productElement) {
        productElement.textContent = product
          ? product.ten_sp
          : "Chưa chọn mẫu áo dài";
      }

      // An form va hien thi ket qua
      publicAppointmentForm.hidden = true;

      if (appointmentConfirmationCard) {
        appointmentConfirmationCard.hidden = false;
      }

      if (appointmentMessage) {
        appointmentMessage.textContent = result.message || "Đặt lịch thành công!";
        appointmentMessage.dataset.type = "success";
      }

      showToast(result.message || "Đặt lịch thành công!", "success");

    } catch (error) {
      if (appointmentMessage) {
        appointmentMessage.textContent = error.message;
        appointmentMessage.dataset.type = "error";
      }

      showToast(error.message, "error");

    } finally {
      submitAppointmentBtn.disabled = false;
      submitAppointmentBtn.textContent = "Gửi yêu cầu đặt lịch";
    }
  });

  // Dat lich moi sau khi da xac nhan
  if (newAppointmentBtn) {
    newAppointmentBtn.addEventListener("click", function () {
      publicAppointmentForm.reset();
      publicAppointmentForm.hidden = false;

      if (appointmentConfirmationCard) {
        appointmentConfirmationCard.hidden = true;
      }

      if (appointmentProductPreview) {
        appointmentProductPreview.hidden = true;
      }

      if (appointmentMessage) {
        appointmentMessage.textContent = "";
        appointmentMessage.dataset.type = "";
      }

      setAppointmentMinDate();
    });
  }
}

// ==================== INIT ====================
loadCart();
loadWishlist();
loadSavedCustomerInfo();
loadRecentlyViewed();
initHeroSlider();
loadStoreBanners();
initScrollToTop();
loadStoreProducts();

// ==================== ADMIN HERO BANNER SCENES & IMAGES ====================
let adminBannersCache = [];
let pendingBannerFile = null;
let pendingBannerPreviewUrl = null;

function revokeBannerPreviewUrl() {
  if (pendingBannerPreviewUrl) {
    URL.revokeObjectURL(pendingBannerPreviewUrl);
    pendingBannerPreviewUrl = null;
  }
}

function updateBannerLivePreview() {
  const frame = document.getElementById("bnLivePreview");
  const img = document.getElementById("bnLivePreviewImg");
  if (!frame || !img) return;

  const theme = document.getElementById("bnTheme")?.value || "theme-tet";
  frame.className = `banner-preview-frame hero-slide ${theme} active`;

  const badgeEl = document.getElementById("bnPreviewBadge");
  const titleEl = document.getElementById("bnPreviewTitle");
  const descEl = document.getElementById("bnPreviewDesc");
  const ctaEl = document.getElementById("bnPreviewCta");

  if (badgeEl) badgeEl.textContent = (document.getElementById("bnBadge")?.value || "").trim() || "✨ Bộ Sưu Tập Mới";
  if (titleEl) titleEl.textContent = (document.getElementById("bnTitle")?.value || "").trim() || "Áo Dài Lụa Tơ Tằm Cao Cấp";
  if (descEl) descEl.textContent = (document.getElementById("bnDesc")?.value || "").trim() || "Chất liệu lụa mềm mại kết hợp họa tiết thêu tay tinh xảo tôn nét duyên dáng Việt.";
  if (ctaEl) ctaEl.textContent = (document.getElementById("bnCtaLabel")?.value || "").trim() || "Khám phá ngay →";

  const manualUrl = sanitizeImageUrl(document.getElementById("bnImageUrl")?.value || "");
  const src = pendingBannerPreviewUrl || manualUrl || "/static/images/banners/hero_tet.jpg";
  img.style.display = src ? "block" : "none";
  img.src = src;
}

function onBannerFileSelect(event) {
  const file = event?.target?.files?.[0] || null;
  revokeBannerPreviewUrl();
  pendingBannerFile = file;
  if (file) {
    pendingBannerPreviewUrl = URL.createObjectURL(file);
  }
  updateBannerLivePreview();
}

function resetBannerForm() {
  revokeBannerPreviewUrl();
  pendingBannerFile = null;
  const form = document.getElementById("bannerSlideForm");
  if (form) form.reset();
  const idEl = document.getElementById("bnId");
  if (idEl) idEl.value = "";
  const badgeEl = document.getElementById("bnBadge");
  if (badgeEl) badgeEl.value = "✨ Bộ Sưu Tập Mới";
  const ctaEl = document.getElementById("bnCtaLabel");
  if (ctaEl) ctaEl.value = "Khám phá ngay →";
  const sortEl = document.getElementById("bnSortOrder");
  if (sortEl) sortEl.value = String((adminBannersCache.length || 3) + 1);
  const activeEl = document.getElementById("bnIsActive");
  if (activeEl) activeEl.checked = true;
  const heading = document.getElementById("bnFormHeading");
  if (heading) heading.textContent = "✨ Thêm cảnh mới cho Hero Banner";
  const submitBtn = document.getElementById("bnSubmitBtn");
  if (submitBtn) submitBtn.textContent = "✅ Thêm cảnh vào Banner";
  const cancelBtn = document.getElementById("bnCancelEditBtn");
  if (cancelBtn) cancelBtn.style.display = "none";
  updateBannerLivePreview();
}

function editBannerSlide(slideId) {
  const b = adminBannersCache.find((x) => x.id === slideId);
  if (!b) return;
  revokeBannerPreviewUrl();
  pendingBannerFile = null;
  const fileIn = document.getElementById("bnImageFile");
  if (fileIn) fileIn.value = "";

  document.getElementById("bnId").value = String(b.id);
  document.getElementById("bnBadge").value = b.badge || "";
  document.getElementById("bnTitle").value = b.title || "";
  document.getElementById("bnDesc").value = b.description || "";
  document.getElementById("bnCtaLabel").value = b.cta_label || "";
  document.getElementById("bnCtaCategory").value = b.cta_category || "";
  document.getElementById("bnTheme").value = b.theme || "theme-tet";
  document.getElementById("bnSortOrder").value = String(b.sort_order || 1);
  document.getElementById("bnIsActive").checked = Boolean(b.is_active);
  document.getElementById("bnImageUrl").value = b.image_url || "";

  document.getElementById("bnFormHeading").textContent = `✏️ Chỉnh sửa cảnh Banner #${b.id}`;
  document.getElementById("bnSubmitBtn").textContent = "💾 Lưu thay đổi cảnh";
  document.getElementById("bnCancelEditBtn").style.display = "inline-block";
  updateBannerLivePreview();
  document.getElementById("admin-tab-banners")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function uploadBannerImageFile(file) {
  const optimized = await compressBannerImage(file);
  const fd = new FormData();
  fd.append("image", optimized);
  const res = await fetch("/api/banners/upload-image", {
    method: "POST",
    credentials: "same-origin",
    body: fd,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || "Không thể tải ảnh banner lên.");
  return data.image_url;
}

async function quickUploadBannerSlideImage(slideId, input) {
  const file = input?.files?.[0];
  if (!file) return;
  try {
    const optimized = await compressBannerImage(file);
    const fd = new FormData();
    fd.append("image", optimized);
    const res = await fetch(`/api/banners/${slideId}/image`, {
      method: "POST",
      credentials: "same-origin",
      body: fd,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.message || "Không thể cập nhật ảnh banner.");
    showToast(data.message || "Đã đổi ảnh cho cảnh banner!");
    await loadAdminBanners();
    await loadStoreBanners();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    input.value = "";
  }
}

async function toggleBannerActive(slideId, nextActive) {
  try {
    const data = await apiFetch(`/api/banners/${slideId}`, {
      method: "PUT",
      body: JSON.stringify({ is_active: nextActive }),
    });
    showToast(data.message || "Đã cập nhật trạng thái cảnh banner.");
    await loadAdminBanners();
    await loadStoreBanners();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteBannerSlide(slideId) {
  if (!confirm("Bạn có chắc muốn xóa cảnh banner này khỏi trang chủ?")) return;
  try {
    const data = await apiFetch(`/api/banners/${slideId}`, { method: "DELETE" });
    showToast(data.message || "Đã xóa cảnh banner.");
    if (document.getElementById("bnId")?.value === String(slideId)) {
      resetBannerForm();
    }
    await loadAdminBanners();
    await loadStoreBanners();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderAdminBannersList() {
  const box = document.getElementById("adminBannersList");
  const countEl = document.getElementById("adminBannersCount");
  if (!box) return;

  const activeCount = adminBannersCache.filter((b) => b.is_active).length;
  if (countEl) {
    countEl.textContent = `Tổng ${adminBannersCache.length} cảnh banner (${activeCount} cảnh đang hiển thị ngoài trang chủ)`;
  }

  if (!adminBannersCache.length) {
    box.innerHTML = `<div class="empty-state">Chưa có cảnh banner nào. Hãy thêm cảnh mới ở form phía trên.</div>`;
    return;
  }

  box.innerHTML = adminBannersCache
    .map((b) => {
      const safeImg = sanitizeImageUrl(b.image_url || "");
      return `
        <div class="banner-admin-card">
          <div class="banner-admin-thumb">
            ${
              safeImg
                ? `<img src="${escapeHtml(safeImg)}" alt="${escapeHtml(b.title)}" />`
                : `<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#f3d79e;font-size:13px;">Chưa gắn ảnh nền</div>`
            }
          </div>
          <div class="banner-admin-body">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="badge ${b.is_active ? "badge-ok" : "badge-warn"}">
                ${b.is_active ? "✅ Đang hiển thị" : "⏸️ Đang ẩn"}
              </span>
              <small style="color:var(--muted);">Thứ tự #${b.sort_order}</small>
            </div>
            <div style="font-size:12px;color:var(--crimson);font-weight:700;">${escapeHtml(b.badge)}</div>
            <strong style="font-family:'Playfair Display',Georgia,serif;font-size:16px;color:var(--text);">
              ${escapeHtml(b.title)}
            </strong>
            <p style="font-size:12px;color:var(--muted);line-height:1.45;margin:0;">${escapeHtml(b.description || "")}</p>
            <div style="font-size:11px;color:var(--muted);">
              CTA: <strong>${escapeHtml(b.cta_label)}</strong> • Lọc: <em>${escapeHtml(b.cta_category || "Tất cả")}</em>
            </div>
            <div class="banner-admin-actions">
              <label class="btn btn-gold btn-sm" style="margin:0;cursor:pointer;">
                🖼️ Đổi ảnh
                <input type="file" accept=".jpg,.jpeg,.png,.webp,.gif" onchange="quickUploadBannerSlideImage(${b.id}, this)" style="display:none;" />
              </label>
              <button type="button" class="btn btn-outline btn-sm" onclick="editBannerSlide(${b.id})">✏️ Sửa cảnh</button>
              <button type="button" class="btn btn-outline btn-sm" onclick="toggleBannerActive(${b.id}, ${b.is_active ? "false" : "true"})">
                ${b.is_active ? "Ẩn" : "Hiện"}
              </button>
              <button type="button" class="btn btn-danger btn-sm" onclick="deleteBannerSlide(${b.id})">Xóa</button>
            </div>
          </div>
        </div>
      `;
    })
    .join("");
}

async function loadAdminBanners() {
  try {
    const data = await apiFetch("/api/banners");
    adminBannersCache = data.banners || [];
    renderAdminBannersList();
  } catch (_) {
    // Bỏ qua nếu role không có quyền manage_products
  }
}

const bannerSlideFormEl = document.getElementById("bannerSlideForm");
if (bannerSlideFormEl) {
  bannerSlideFormEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("bnSubmitBtn");
    if (btn) btn.disabled = true;

    try {
      let imageUrl = (document.getElementById("bnImageUrl")?.value || "").trim();
      if (pendingBannerFile) {
        imageUrl = await uploadBannerImageFile(pendingBannerFile);
      }

      const payload = {
        badge: (document.getElementById("bnBadge")?.value || "").trim(),
        title: (document.getElementById("bnTitle")?.value || "").trim(),
        description: (document.getElementById("bnDesc")?.value || "").trim(),
        cta_label: (document.getElementById("bnCtaLabel")?.value || "").trim(),
        cta_category: (document.getElementById("bnCtaCategory")?.value || "").trim(),
        theme: document.getElementById("bnTheme")?.value || "theme-tet",
        sort_order: Number(document.getElementById("bnSortOrder")?.value || 1),
        is_active: Boolean(document.getElementById("bnIsActive")?.checked),
        image_url: imageUrl,
      };

      const editId = (document.getElementById("bnId")?.value || "").trim();
      if (editId) {
        const res = await apiFetch(`/api/banners/${editId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showToast(res.message || "Đã cập nhật cảnh banner!");
      } else {
        const res = await apiFetch("/api/banners", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast(res.message || "Đã thêm cảnh mới cho Hero Banner!");
      }

      resetBannerForm();
      await loadAdminBanners();
      await loadStoreBanners();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      if (btn) btn.disabled = false;
    }
  });
}


// ==========================================
// LỊCH SỬ BIẾN ĐỘNG KHO
// ==========================================

function escapeStockLog(value) {
    return String(value ?? "").replace(
        /[&<>"']/g,
        char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]
    );
}

const STOCK_LOG_BADGE_MAP = {
    "NHAP_KHO": { label: "📦 Nhập kho", cls: "badge-log-nhap" },
    "BAN_ONLINE": { label: "🛒 Bán online", cls: "badge-log-online" },
    "BAN_TAI_QUAY": { label: "🏪 Bán tại quầy", cls: "badge-log-pos" },
    "HUY_DON": { label: "↩️ Hủy đơn", cls: "badge-log-cancel" },
    "HOAN_KHO_HUY_DON": { label: "↩️ Khách hủy đơn", cls: "badge-log-cancel" },
    "HUY_NHAP_KHO": { label: "🗑️ Hủy nhập kho", cls: "badge-log-cancel-import" },
    "XOA_PHIEU_NHAP": { label: "🗑️ Hủy nhập kho", cls: "badge-log-cancel-import" },
};

function renderStockLogBadge(loaiBienDong) {
    const info = STOCK_LOG_BADGE_MAP[loaiBienDong] || {
        label: loaiBienDong || "Khác",
        cls: "badge-info",
    };
    return `<span class="badge-movement ${info.cls}">${escapeStockLog(info.label)}</span>`;
}

function renderStockLogTypePills(summary, activeType) {
    const container = document.getElementById("stockLogTypePills");
    if (!container || !summary) return;
    const pills = [
        { key: "", label: `Tất cả (${summary.total ?? 0})`, cls: "" },
        { key: "NHAP_KHO", label: `📦 Nhập kho (${summary.NHAP_KHO ?? 0})`, cls: "ok" },
        { key: "BAN_ONLINE", label: `🛒 Bán online (${summary.BAN_ONLINE ?? 0})`, cls: "" },
        { key: "BAN_TAI_QUAY", label: `🏪 Bán tại quầy (${summary.BAN_TAI_QUAY ?? 0})`, cls: "" },
        { key: "HUY_DON", label: `↩️ Hủy đơn (${summary.HUY_DON ?? 0})`, cls: "warn" },
        { key: "HUY_NHAP_KHO", label: `🗑️ Hủy nhập kho (${summary.HUY_NHAP_KHO ?? 0})`, cls: "err" },
    ];
    container.innerHTML = pills
        .map(
            (p) =>
                `<button type="button" class="admin-pill-btn ${p.cls} ${activeType === p.key ? "active" : ""}" onclick="setStockLogTypeFilter('${p.key}')">${escapeStockLog(p.label)}</button>`
        )
        .join("");
}

function setStockLogTypeFilter(loai) {
    const sel = document.getElementById("stockLogType");
    if (sel) sel.value = loai;
    loadStockLogs(1);
}

function resetStockLogFilters() {
    const qEl = document.getElementById("stockLogSearch");
    const typeEl = document.getElementById("stockLogType");
    const fromEl = document.getElementById("stockLogFrom");
    const toEl = document.getElementById("stockLogTo");
    if (qEl) qEl.value = "";
    if (typeEl) typeEl.value = "";
    if (fromEl) fromEl.value = "";
    if (toEl) toEl.value = "";
    loadStockLogs(1);
}

async function loadStockLogs(page = 1) {
    try {
        const q = document.getElementById("stockLogSearch").value;
        const loai = document.getElementById("stockLogType").value;
        const tuNgay = document.getElementById("stockLogFrom").value;
        const denNgay = document.getElementById("stockLogTo").value;

        const params = new URLSearchParams({
            q: q,
            loai: loai,
            tu_ngay: tuNgay,
            den_ngay: denNgay,
            page: page,
            per_page: 20
        });

        const data = await apiFetch(
            `/api/stock-logs?${params.toString()}`
        );

        const tbody = document.getElementById("stockLogsTableBody");

        if (!data.success) {
            throw new Error(data.message || "Không thể tải lịch sử kho.");
        }

        if (data.summary) {
            renderStockLogTypePills(data.summary, loai);
        }

        if (data.logs.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="9" class="empty-state">Không tìm thấy lịch sử biến động kho phù hợp.</td>
                </tr>
            `;
            const paginationDiv = document.getElementById("stockLogsPagination");
            if (paginationDiv) paginationDiv.innerHTML = "";
            return;
        }

        tbody.innerHTML = data.logs.map(log => {
            const soLuong = Number(log.so_luong_thay_doi) || 0;
            const deltaCls = soLuong >= 0 ? "plus" : "minus";
            const deltaText = `${soLuong > 0 ? "+" : ""}${soLuong}`;

            return `
                <tr>
                    <td><small style="color:var(--muted);">${escapeStockLog(log.thoi_gian)}</small></td>
                    <td><span class="ref-code-pill">${escapeStockLog(log.ma_sp)}</span></td>
                    <td><strong>${escapeStockLog(log.ten_sp)}</strong></td>
                    <td>${renderStockLogBadge(log.loai_bien_dong)}</td>
                    <td style="text-align:right;"><span class="delta-pill ${deltaCls}">${deltaText}</span></td>
                    <td style="text-align:center;">
                        <span class="stock-transition-pill">
                            <span>${escapeStockLog(log.ton_truoc)}</span>
                            <span>→</span>
                            <strong>${escapeStockLog(log.ton_sau)}</strong>
                        </span>
                    </td>
                    <td>${log.ma_tham_chieu ? `<span class="ref-code-pill">${escapeStockLog(log.ma_tham_chieu)}</span>` : "—"}</td>
                    <td>${escapeStockLog(log.nguoi_thuc_hien)}</td>
                    <td><small style="color:var(--muted);">${escapeStockLog(log.ghi_chu)}</small></td>
                </tr>
            `;
        }).join("");

        const pagination = data.pagination;
        const paginationDiv = document.getElementById("stockLogsPagination");

        paginationDiv.innerHTML = `
            <button type="button" ${pagination.page <= 1 ? "disabled" : ""}
                onclick="loadStockLogs(${pagination.page - 1})">
                « Trang trước
            </button>

            <span>Trang <strong>${pagination.page}</strong> / ${Math.max(1, pagination.pages)} (${pagination.total} bản ghi)</span>

            <button type="button" ${pagination.page >= pagination.pages ? "disabled" : ""}
                onclick="loadStockLogs(${pagination.page + 1})">
                Trang sau »
            </button>
        `;

    } catch (error) {
        console.error("Lỗi tải lịch sử kho:", error);

        document.getElementById("stockLogsTableBody").innerHTML = `
            <tr>
                <td colspan="9" class="empty-state">Không thể tải lịch sử kho.</td>
            </tr>
        `;
    }
}

// ==================== SAO LƯU & KHÔI PHỤC DỮ LIỆU JSON ====================
async function downloadCatalogBackup() {
  const btn = document.getElementById("btnBackupCatalogJson");
  if (btn) btn.disabled = true;
  try {
    const data = await apiFetch("/api/admin/backup/catalog");
    const jsonText = JSON.stringify(data, null, 2);
    const blob = new Blob([jsonText], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const dateTag = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `ao-dai-backup-${dateTag}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    const s = data.summary || {};
    showToast(`Đã tải sao lưu (${s.products || 0} áo dài, ${s.banners || 0} banner, ${s.vouchers || 0} voucher)!`);
  } catch (err) {
    showToast(err.message || "Không thể xuất file sao lưu.", "error");
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function handleRestoreCatalogBackup(event) {
  const input = event?.target;
  const file = input?.files?.[0];
  if (!file) return;

  try {
    const rawText = await file.text();
    const parsed = JSON.parse(rawText);
    const prodCount = Array.isArray(parsed?.products) ? parsed.products.length : 0;
    const banCount = Array.isArray(parsed?.banners) ? parsed.banners.length : 0;
    if (!prodCount && !banCount && !(Array.isArray(parsed?.vouchers) && parsed.vouchers.length)) {
      throw new Error("File sao lưu không có dữ liệu sản phẩm hoặc banner.");
    }
    if (!confirm(`Khôi phục ${prodCount} mẫu áo dài và ${banCount} banner từ file "${file.name}"? (Sản phẩm trùng mã sẽ được cập nhật thông tin & ảnh.)`)) {
      return;
    }

    const res = await apiFetch("/api/admin/restore/catalog", {
      method: "POST",
      body: JSON.stringify(parsed),
    });
    showToast(res.message || "Khôi phục dữ liệu thành công!");
    await refreshAdminData();
    await loadStoreProducts();
    if (typeof loadStoreBanners === "function") await loadStoreBanners();
    if (typeof loadAdminBanners === "function") await loadAdminBanners();
  } catch (err) {
    showToast(err.message || "File JSON sao lưu không hợp lệ.", "error");
  } finally {
    if (input) input.value = "";
  }
}
